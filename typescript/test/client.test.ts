import assert from "node:assert/strict";
import { createServer, type Server } from "node:http";
import { after, before, test } from "node:test";

import { Histeeria } from "../src/index.js";

interface Captured {
  path: string;
  auth: string | undefined;
  body: Record<string, unknown>;
}

const received: Captured[] = [];
let server: Server;
let baseUrl = "";

before(async () => {
  server = createServer((req, res) => {
    let raw = "";
    req.on("data", (chunk) => (raw += chunk));
    req.on("end", () => {
      received.push({
        path: req.url ?? "",
        auth: req.headers["authorization"] as string | undefined,
        body: JSON.parse(raw || "{}"),
      });
      res.writeHead(202, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ decision_id: "x", queued: true }));
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const addr = server.address();
  if (addr && typeof addr === "object") baseUrl = `http://127.0.0.1:${addr.port}`;
});

after(() => server.close());

test("observe sends a decision", async () => {
  received.length = 0;
  const h = new Histeeria({ apiKey: "hst_live_test", baseUrl });
  h.observe({
    input: [{ role: "user", content: "hi" }],
    output: "hello",
    agentId: "agent_001",
    sessionId: "sess_abc",
    domain: "customer_support",
    inputTokens: 3,
    outputTokens: 1,
  });
  await h.flush();

  assert.equal(received.length, 1);
  assert.equal(received[0].path, "/v1/ingest");
  assert.equal(received[0].auth, "Bearer hst_live_test");
  assert.equal(received[0].body.agent_id, "agent_001");
  assert.equal(received[0].body.output, "hello");
});

test("trace emits a single decision with steps", async () => {
  received.length = 0;
  const h = new Histeeria({ apiKey: "hst_live_test", baseUrl });
  const trace = h.trace({ agentId: "a1", sessionId: "s1", domain: "general" });
  trace.step("research", { input: { q: "x" }, output: "found" });
  trace.step("answer", { input: "found", output: "final" });
  trace.complete({ finalOutput: "final", resolved: true });
  await h.flush();

  assert.equal(received.length, 1);
  const meta = received[0].body.metadata as Record<string, unknown>;
  assert.equal(received[0].body.output, "final");
  assert.equal(meta.resolved, true);
  assert.equal((meta.steps as unknown[]).length, 2);
});

test("disabled without api key is a no-op", async () => {
  received.length = 0;
  const h = new Histeeria({ apiKey: "", baseUrl });
  h.observe({ input: [], output: "x" });
  await h.flush();
  assert.equal(received.length, 0);
});

test("never throws on bad host", async () => {
  const h = new Histeeria({ apiKey: "hst_live_test", baseUrl: "http://127.0.0.1:1", timeoutMs: 200 });
  h.observe({ input: [], output: "x" });
  await h.flush();
});
