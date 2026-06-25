# Histeeria SDK

Official client libraries for [Histeeria](https://histeeria.com) — the
infrastructure for machine judgement. Wrap any LLM call, observe the decision,
and Histeeria scores your agent's reasoning and output.

Every SDK follows the same principles:

- **Zero latency** — sends are async, fire and forget. No impact on your agent.
- **Zero dependencies** — standard library / platform primitives only.
- **Failure silent** — if the API is unreachable, your agent keeps running.

## Packages

| Language          | Package                              | Install                |
| ----------------- | ------------------------------------ | ---------------------- |
| Python            | [`python/`](./python)                | `pip install histeeria` |
| TypeScript / Node | [`typescript/`](./typescript)        | `npm install histeeria` |

## At a glance

```python
from histeeria import Histeeria

h = Histeeria(api_key="hst_live_xxxx")
h.observe(input=messages, output=response, agent_id="agent_001", domain="customer_support")
```

```typescript
import { Histeeria } from "histeeria";

const h = new Histeeria({ apiKey: "hst_live_xxxx" });
h.observe({ input: messages, output: response, agentId: "agent_001", domain: "customer_support" });
```

Get your API key by signing in at [app.histeeria.com](https://app.histeeria.com)
and completing onboarding.

## Releases

Published on every semver tag (`v*.*.*`). See [RELEASING.md](./RELEASING.md) for maintainer setup.

```bash
pip install histeeria      # Python 3.8+
npm install histeeria      # Node 18+
```

## License

Apache-2.0
