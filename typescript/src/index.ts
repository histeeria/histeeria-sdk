/**
 * Histeeria — TypeScript/Node SDK.
 *
 * Observe and score your AI agent's judgement.
 *   - Zero latency:      observe() never blocks; sends happen in the background.
 *   - Zero dependencies: uses the platform fetch (Node 18+, browsers, edge).
 *   - Failure silent:    transport errors are swallowed; your agent keeps running.
 */

export const VERSION = "0.1.0";

const DEFAULT_BASE_URL = "https://api.histeeria.com";

export interface HisteeriaOptions {
  apiKey?: string;
  baseUrl?: string;
  /** Per-request timeout in milliseconds. Default 5000. */
  timeoutMs?: number;
  /** Set false to make the SDK a no-op (useful in tests/local). */
  enabled?: boolean;
  /** Log transport errors to console. Default false. */
  debug?: boolean;
}

export interface ObserveParams {
  input: unknown;
  output: unknown;
  agentId?: string;
  sessionId?: string;
  domain?: string;
  metadata?: Record<string, unknown>;
  inputTokens?: number;
  outputTokens?: number;
}

interface IngestPayload {
  agent_id: string | null;
  session_id: string | null;
  domain: string | null;
  input: unknown;
  output: string;
  metadata: Record<string, unknown> | null;
  input_tokens: number | null;
  output_tokens: number | null;
  sdk_version: string;
}

interface TraceStep {
  name: string;
  input?: unknown;
  output?: unknown;
}

export interface TraceOptions {
  agentId?: string;
  sessionId?: string;
  domain?: string;
  metadata?: Record<string, unknown>;
}

function resolveEnv(key: string): string | undefined {
  if (typeof process !== "undefined" && process.env) {
    return process.env[key];
  }
  return undefined;
}

function asString(value: unknown): string {
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export class Trace {
  private steps: TraceStep[] = [];
  private completed = false;

  constructor(
    private readonly client: Histeeria,
    private readonly options: TraceOptions,
  ) {}

  step(name: string, io: { input?: unknown; output?: unknown } = {}): this {
    this.steps.push({ name, input: io.input, output: io.output });
    return this;
  }

  complete(opts: { finalOutput?: unknown; resolved?: boolean; metadata?: Record<string, unknown> } = {}): void {
    if (this.completed) return;
    this.completed = true;

    const metadata: Record<string, unknown> = {
      ...(this.options.metadata ?? {}),
      ...(opts.metadata ?? {}),
      steps: this.steps,
    };
    if (opts.resolved !== undefined) metadata.resolved = opts.resolved;

    const finalOutput =
      opts.finalOutput !== undefined
        ? opts.finalOutput
        : this.steps.length
          ? this.steps[this.steps.length - 1].output
          : "";

    this.client.observe({
      input: { steps: this.steps },
      output: finalOutput ?? "",
      agentId: this.options.agentId,
      sessionId: this.options.sessionId,
      domain: this.options.domain,
      metadata,
    });
  }
}

export class Histeeria {
  readonly apiKey: string;
  readonly baseUrl: string;
  readonly timeoutMs: number;
  readonly enabled: boolean;
  private readonly debug: boolean;
  private readonly pending = new Set<Promise<void>>();

  constructor(options: HisteeriaOptions = {}) {
    this.apiKey = options.apiKey ?? resolveEnv("HISTEERIA_API_KEY") ?? "";
    this.baseUrl = (options.baseUrl ?? resolveEnv("HISTEERIA_BASE_URL") ?? DEFAULT_BASE_URL).replace(
      /\/+$/,
      "",
    );
    this.timeoutMs = options.timeoutMs ?? 5000;
    this.debug = options.debug ?? false;
    this.enabled = (options.enabled ?? true) && Boolean(this.apiKey);

    if (!this.apiKey && (options.enabled ?? true) && this.debug) {
      console.warn("[histeeria] no API key provided; observations will be dropped.");
    }
  }

  /** Record one agent decision. Returns immediately (fire and forget). */
  observe(params: ObserveParams): void {
    if (!this.enabled) return;

    const payload: IngestPayload = {
      agent_id: params.agentId ?? null,
      session_id: params.sessionId ?? null,
      domain: params.domain ?? null,
      input: params.input,
      output: asString(params.output),
      metadata: params.metadata ?? null,
      input_tokens: params.inputTokens ?? null,
      output_tokens: params.outputTokens ?? null,
      sdk_version: VERSION,
    };

    const task = this.send(payload).catch((err) => {
      if (this.debug) console.warn("[histeeria] ingest error:", err);
    });
    this.pending.add(task);
    void task.finally(() => this.pending.delete(task));
  }

  trace(options: TraceOptions = {}): Trace {
    return new Trace(this, options);
  }

  /** Await all in-flight sends. Call before a short-lived process exits. */
  async flush(): Promise<void> {
    await Promise.allSettled(Array.from(this.pending));
  }

  private async send(payload: IngestPayload): Promise<void> {
    if (typeof fetch !== "function") {
      if (this.debug) console.warn("[histeeria] global fetch unavailable; skipping send.");
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    try {
      const res = await fetch(`${this.baseUrl}/v1/ingest`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${this.apiKey}`,
          "User-Agent": `histeeria-js/${VERSION}`,
        },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      if (!res.ok && this.debug) {
        const body = await res.text().catch(() => "");
        console.warn(`[histeeria] ingest failed ${res.status}: ${body}`);
      }
    } finally {
      clearTimeout(timer);
    }
  }
}

export default Histeeria;
