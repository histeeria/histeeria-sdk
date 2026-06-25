"""Histeeria Python SDK client.

Design principles (see README):
  * Zero latency      — every send is async, fire and forget.
  * Zero dependencies — standard library only.
  * Failure silent    — if the API is down, your agent keeps running.

The client owns a single background daemon thread that drains an in-memory
queue and POSTs decisions to the ingestion API. Calling ``observe`` never
blocks on the network and never raises on transport errors.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import queue
import threading
import urllib.error
import urllib.request
from typing import Any

from .version import __version__

logger = logging.getLogger("histeeria")

DEFAULT_BASE_URL = "https://api.histeeria.com"
_SENTINEL = object()


class Trace:
    """Context manager for multi-step agents.

    Collects per-step input/output and emits a single decision on completion.
    """

    def __init__(
        self,
        client: Histeeria,
        *,
        agent_id: str | None = None,
        session_id: str | None = None,
        domain: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._client = client
        self.agent_id = agent_id
        self.session_id = session_id
        self.domain = domain
        self.metadata = dict(metadata or {})
        self._steps: list[dict[str, Any]] = []
        self._completed = False

    def step(self, name: str, *, input: Any = None, output: Any = None) -> Trace:
        self._steps.append({"name": name, "input": input, "output": output})
        return self

    def complete(
        self,
        *,
        final_output: Any = None,
        resolved: bool | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if self._completed:
            return
        self._completed = True

        meta = dict(self.metadata)
        if metadata:
            meta.update(metadata)
        if resolved is not None:
            meta["resolved"] = resolved
        meta["steps"] = self._steps

        if final_output is None and self._steps:
            final_output = self._steps[-1].get("output")

        self._client.observe(
            input={"steps": self._steps},
            output=final_output if final_output is not None else "",
            agent_id=self.agent_id,
            session_id=self.session_id,
            domain=self.domain,
            metadata=meta,
        )

    def __enter__(self) -> Trace:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        # On a clean exit, auto-complete if the caller didn't.
        if exc_type is None and not self._completed:
            self.complete()
        return False


class Histeeria:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout: float = 5.0,
        max_queue_size: int = 10_000,
        enabled: bool = True,
        debug: bool = False,
    ) -> None:
        self.api_key = api_key or os.environ.get("HISTEERIA_API_KEY", "")
        resolved_base = base_url or os.environ.get("HISTEERIA_BASE_URL") or DEFAULT_BASE_URL
        self.base_url = resolved_base.rstrip("/")
        self.timeout = timeout
        self.debug = debug
        self.enabled = enabled and bool(self.api_key)

        if not self.api_key and enabled:
            logger.warning(
                "Histeeria: no API key provided; observations will be dropped. "
                "Set HISTEERIA_API_KEY or pass api_key=..."
            )

        self._queue: queue.Queue = queue.Queue(maxsize=max_queue_size)
        self._dropped = 0
        self._worker: threading.Thread | None = None
        self._lock = threading.Lock()
        self._closed = False

        if self.enabled:
            self._start_worker()
            atexit.register(self.close)

    # -- public API -------------------------------------------------------

    def observe(
        self,
        *,
        input: Any,
        output: Any,
        agent_id: str | None = None,
        session_id: str | None = None,
        domain: str | None = None,
        metadata: dict[str, Any] | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        """Record one agent decision. Returns immediately (fire and forget)."""
        if not self.enabled or self._closed:
            return

        payload = {
            "agent_id": agent_id,
            "session_id": session_id,
            "domain": domain,
            "input": input,
            "output": output if isinstance(output, str) else json.dumps(output, default=str),
            "metadata": metadata,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "sdk_version": __version__,
        }

        try:
            self._queue.put_nowait(payload)
        except queue.Full:
            self._dropped += 1
            if self.debug:
                logger.warning("Histeeria: queue full, dropped decision (total=%d)", self._dropped)

    def trace(
        self,
        *,
        agent_id: str | None = None,
        session_id: str | None = None,
        domain: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Trace:
        return Trace(
            self,
            agent_id=agent_id,
            session_id=session_id,
            domain=domain,
            metadata=metadata,
        )

    def flush(self, timeout: float | None = None) -> None:
        """Block until queued decisions are sent (best effort)."""
        if not self.enabled:
            return
        if timeout is None:
            self._queue.join()
            return

        # Bounded wait: poll the unfinished-task count.
        import time

        deadline = time.monotonic() + timeout
        while not self._queue.unfinished_tasks == 0 and time.monotonic() < deadline:
            time.sleep(0.02)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if not self.enabled:
            return
        try:
            self._queue.put_nowait(_SENTINEL)
        except queue.Full:
            pass
        if self._worker is not None:
            self._worker.join(timeout=self.timeout + 1)

    def __enter__(self) -> Histeeria:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.close()
        return False

    # -- internals --------------------------------------------------------

    def _start_worker(self) -> None:
        with self._lock:
            if self._worker is not None:
                return
            self._worker = threading.Thread(target=self._run, name="histeeria-sender", daemon=True)
            self._worker.start()

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is _SENTINEL:
                    return
                self._send(item)
            finally:
                self._queue.task_done()

    def _send(self, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, default=str).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/v1/ingest",
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": f"histeeria-python/{__version__}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                if self.debug:
                    logger.info("Histeeria: ingest %s", resp.status)
        except urllib.error.HTTPError as exc:  # noqa: PERF203
            if self.debug:
                body = exc.read().decode("utf-8", "replace") if exc.fp else ""
                logger.warning("Histeeria: ingest failed %s %s", exc.code, body)
        except Exception as exc:  # noqa: BLE001 - never raise from the sender
            if self.debug:
                logger.warning("Histeeria: ingest error %s", exc)
