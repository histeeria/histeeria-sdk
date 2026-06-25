"""Histeeria — the SDK for machine judgement.

Wrap any LLM call, observe the decision, and Histeeria scores your agent's
judgement. Zero latency, zero dependencies, silent on failure.

    from histeeria import Histeeria

    h = Histeeria(api_key="hst_live_xxxx")
    h.observe(
        input=messages,
        output=response,
        agent_id="agent_001",
        session_id="sess_abc",
        domain="customer_support",
    )
"""

from .client import Histeeria, Trace
from .version import __version__

__all__ = ["Histeeria", "Trace", "__version__"]
