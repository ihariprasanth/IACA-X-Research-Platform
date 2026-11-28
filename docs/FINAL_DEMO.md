# IACA-X final-year demonstration

## Before the presentation

Use Python 3.11 or later. The runtime and benchmark use the Python standard library. The optional PDF generator uses ReportLab. Run from the project root.

```powershell
python -m unittest discover -s tests
python scripts/inspect_results.py results/research
```

In Bash use `python3` if Python 3 is installed under that name.

## A five-minute walkthrough

1. **Start with project results.** Open [Project results](http://127.0.0.1:8767/#evidence). If that dashboard is stopped, start it with `python -m demo.server --port 8767` in a terminal. Switch the chart between critical on-time completion, background on-time completion, and critical p95. Choose the unpadded or injected-delay workload, then inspect reserve and confirm waiting at 115 req/s in the injected-delay case.
2. **Explain the evidence boundary.** The localhost curve comes from real HTTP and SQLite with synthetic inventory. The adjacent simulator table uses virtual compute/wire budgets and paired seeds. Its positive ordered-workload result is not a live claim.
3. **Start the staged API.** Run `python -m staged.server --policy dependency --port 8769` in a second terminal. The process binds only to loopback. For a disposable state, specify `--db :memory:`. Use `--policy psis`, `edf` or `fifo` on separate runs for a live comparator.
4. **Prove the staged behavior.** Submit a checkout and repeat the same key. First execution returns timings for queue wait and service in both stages. The repeated key returns the stored confirmed result without consuming more stock. A different quantity with that key returns HTTP 409. A separate background read shows available and pending stock. Use a fresh key or fresh database for repeated presentations.
5. **Show the earlier research console flows.** The Benchmark and Simulation tabs compare published and freshly generated traces, respectively. The Sandbox tab is the original single-step demo and is separate from the staged server.
6. **Close with limitations.** State the highest tested load meeting both targets and the observed overload losses. Avoid a production capacity or novelty claim.

### Windows PowerShell commands for the staged action

```powershell
$api = 'http://127.0.0.1:8769'
$body = @{key = 'presentation-01'; quantity = 2} | ConvertTo-Json
Invoke-RestMethod "$api/api/staged/checkout" -Method Post -ContentType 'application/json' -Body $body
Invoke-RestMethod "$api/api/staged/checkout" -Method Post -ContentType 'application/json' -Body $body
Invoke-RestMethod "$api/api/staged/snapshot"
```

### Bash equivalent

```bash
curl -sS -H 'Content-Type: application/json' -d '{"key":"presentation-01","quantity":2}' http://127.0.0.1:8769/api/staged/checkout
curl -sS -H 'Content-Type: application/json' -d '{"key":"presentation-01","quantity":2}' http://127.0.0.1:8769/api/staged/checkout
curl -sS http://127.0.0.1:8769/api/staged/snapshot
```

## Reproduce measurements

Use a new output path for each run. Run timed experiments on an idle host. The published loopback sweep took a few minutes. Loopback measurements vary with host scheduling and storage.

```text
python -m staged.benchmark --out results/staged-replay
python -m staged.tick_screen --out results/staged-tick-replay.csv
python -m staged.soak --out results/staged-soak-replay.csv
python -m staged.controlled --out results/staged-controlled-replay
python -m experiments.dependency_trial --out results/dependency-demo-replay
python -m scripts.embed_final_evidence
python -m scripts.build_final_pdf
```

The embed command reads the delivered validated results by default. Use `--live` to embed a completed replay after reviewing its summary. The PDF generator reads the validated delivery artifacts by default. See [architecture and research findings](FINAL_PROJECT.md).
