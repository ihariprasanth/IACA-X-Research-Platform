# Local research console

Run from the project root with Python 3.11+ and open http://127.0.0.1:8765/.

```text
python -m demo.server --port 8765
python -m unittest discover -s tests
python -m scripts.local_load --out results/demo-load-replay.json
```

Bash can use `python3` with the same arguments. The server runs in the foreground. Stop it with Ctrl+C. Use `--db :memory:` for disposable state, or choose a fresh file with `--db`. The normal SQLite database is `results/local-demo.sqlite3`.

The dashboard reads the published paired benchmark CSV and serves two existing figures. Choose a scenario and baseline. The live sandbox runs a real localhost HTTP flow over synthetic stock. Submit twice with the same key for one commit and a replay, change the quantity with the same key to see a conflict, or submit a stale expected snapshot version to see a version conflict. Use Refresh state to see writes from another tab.

| Endpoint | Behavior |
|---|---|
| GET /api/benchmarks | Published synthetic comparisons |
| GET /api/snapshot | Current quantity and version |
| POST /api/checkout | JSON key and quantity. Atomically checks stock and stores the receipt. Same input replays its original status and body. A reused key with different input returns 409. |
| POST /api/publish | JSON expected_version and quantity. Advances the version only when the current version matches. |
| GET /api/outcomes | Most recent 100 application-level mutation results from this process. |

SQLite persists stock and the receipt ledger when a file is used. A replay can report a historical version. Refresh the current snapshot independently. Insufficient-stock results are also stored for replay. The ledger stops accepting new keys at 1,000 entries rather than evicting old keys. Eight workers, a 16-connection listen backlog, two-second socket idle timeout and 1 KiB JSON limit keep the demo bounded. Excess concurrent connections may close without an HTTP response. The demo binds IPv4 loopback and checks Host and Origin. Live checkout, publication, and reads pass through PSIS by default. Start with --policy fifo or --policy edf to compare dispatch choices. The bounded simulation panel compares two virtual policies independently of the live API policy. See the [local operations runbook](LOCAL_OPERATIONS.md) for opt-in tenant authentication, rate limits, health and backup.

Verification included concurrent replays, a restart, competing stock writes using two SQLite connections, stale-version rejection, and browser-observed commit, replay and publication. The [bounded load result](../results/local-demo-load-final.json) measured 120 requests at four workers in about 156 ms, with 6.8 ms p95, one commit and 39 replays. This is a small same-host smoke check using an in-memory database.

