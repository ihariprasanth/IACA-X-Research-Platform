# Verified platform follow-up

## Implementation checklist

| Item | Implementation |
|---|---|
| Successor-ready scheduling | `gated` considers an urgent reservation only when there is room for a reserve/confirm pair in the next batch. It does not promote past a ready confirmation. An aged background request gets a dispatch opportunity before promotion, at most once every 40 ms. The heuristic has no strict background deadline guarantee. |
| Benchmark attribution | Fixed open-loop offers, separate server processes, fresh SQLite per run, HTTP keep-alive, a separate connection-close control, and per-offer client pacing, HTTP, handler and stage timestamps. The soak is a separate run. |
| Durable recovery | Each reserved row has a persisted expiry. Expired unconfirmed rows are compensated and tombstoned in one SQLite transaction. Reconciliation runs on startup and activity in batches of 64. Same-key retries resume pending work or return a stable conflict for compensated work. The client retries transport/503 outcomes up to three times with the same key. This single-host SQLite queue is the chosen equivalent for this prototype. |
| Tracing | The versioned API returns a trace ID and bounded request-phase timing history. The console shows a real sampled stage trace from each measured case. Chrome trace and OpenTelemetry SDK exports write local files. Export timestamps are explicitly relative because the request CSV stores elapsed durations. |
| Simulator validation | Sanitized CSV replay compares FIFO, EDF and PSIS. An independent compute-only oracle and optional SimPy cross-check cover FIFO conformance without changing the canonical engine. Existing seeded experiments supply precedence, link, slow subscriber and multi-tenant stress evidence. |
| Research console | Save or restore up to 20 synthetic runs in browser storage, compare A/B settings and critical KPIs, inspect measured policy comparisons with paired intervals, and view a representative trace. |
| Client integration | Versioned loopback routes, Python SDK, `shadow` observation mode, `psis` default/fallback, reusable bounded demand generator, and separate optional k6 example. |

## Reproduce

Use a new output directory or file each time. Commands run from the project root. Use Python 3.11+.

```text
python -m unittest discover -s tests
python -m platform_lab.benchmark --seconds 2 --out results/platform-replay-matched
python -m platform_lab.benchmark --seconds 8 --soak --out results/platform-replay-soak
python -m platform_lab.replay examples/sanitized_replay.csv --out results/platform-replay-new.csv
python -m scripts.embed_platform
python -m platform_lab.server --port 8770 --policy psis
python -m demo.server --port 8767
```

Install the pinned optional research dependencies into an isolated environment to run `python -m scripts.simpy_crosscheck` and `python -m scripts.export_otel TRACE_ID --out trace-otel.json`. The core simulator and service use the standard library. `scripts.trace_waterfall` exports relative Chrome trace JSON without dependencies. The k6 example uses the versioned service at 8770 and should run against a fresh local test database.

## Integrate safely

Use `platform_lab.client.Client` for `/v1/checkout`, `/v1/snapshot`, `/v1/traces/{id}`, and `/v1/metrics`. Maintain the caller-generated checkout key across ambiguous timeouts. In local shadow mode the PSIS rank remains in effect and metrics count the paired opportunities that the heuristic would take. Compare against PSIS and EDF on the same workload before enabling the gated mode. The original authenticated demo and its database are independent. The new service binds to loopback and is a local lab, with a bounded in-memory trace history. No public endpoint was deployed.

For external integration, put an authenticated application adapter between users and the queue. Align application deadlines, keep credential handling and tenant routing at that boundary, and configure deployment-specific rate limits. SQLite compensation is local and does not make external payments or work exactly once. Replacement of this single-node ledger with a broker is deployment work for multi-host recovery.

## Measurement semantics

Critical on-time is the fraction of offered logical checkout keys reaching HTTP success within 140 ms of the original scheduled offer. Background uses 180 ms. Conditional p95 only includes completed critical operations. Keep-alive results and new-connection controls use matched rates and separate fresh stores. Client start lag includes delay from pacing and the bounded client executor. `client_http_ms` includes local transport plus server work. `handler_ms` is the server handler measurement, and individual stage timings come from the SQLite dispatch path. Paired intervals resample three repeated runs and are descriptive. These figures do not measure webpage rendering, public network behavior, or production capacity.

## Verified results

The matched sweep completed 51 runs and 26,220 offered HTTP requests. The separate soak offered 27,200 requests across eight runs. Every completed stage passed the stock and duplicate checks. The published canonical archive still verifies.

| Comparison | PSIS reference | Tested change | Observed result |
|---|---:|---:|---|
| Unpadded 550 req/s, checkout p95 | 34.21 ms with new connections | 10.10 ms with reuse | −24.11 ms |
| Injected delay at 115 req/s, critical on time | 30.83% | 36.46% gated | +5.62 pp [3.13, 8.75] |
| Injected delay at 115 req/s, background on time | 54.02% | 63.79% gated | +9.77 pp [−1.72, 25.86] |
| Injected delay at 115 req/s, confirmation wait p95 | 8.98 ms | 6.96 ms gated | −2.02 ms |
| Injected delay at 170 req/s, critical on time | 6.58% | 6.58% gated | Tie |
| Unpadded 8-second windows, 300 and 550 req/s | 100% critical and background on time | 100% gated | Equal across both repeats |

The guarded mode did not satisfy the original absolute deadline targets in either injected-delay case. The 115 req/s effect describes this workload and host. PSIS stays the API default. The browser comparison and trace panels show measured cases and exact run settings.

Verification included 48 tests, five independent SimPy compute-only FIFO cross-checks, and generation of local OpenTelemetry and Chrome trace exports. The k6 example was supplied for portability. It was not executed because k6 was unavailable. The tested load generator is the separate-process Python harness.

[Matched run CSV](../results/platform-verified/runs.csv) · [Paired estimates](../results/platform-verified/paired.csv) · [Soak](../results/platform-soak/runs.csv) · [SimPy check](../results/platform-simpy.json) · [OpenTelemetry export](../results/platform-otel.json)
