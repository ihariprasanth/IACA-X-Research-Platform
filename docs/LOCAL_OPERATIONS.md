# Local deployment and recovery

Use Python 3.11+ from the project root. The default demo listens only on IPv4 loopback and uses a single local store. To use bearer authentication and tenant-specific databases, start the same server with `--tenant-dir`. Populate `IACAX_TENANT_TOKENS` from a trusted local secret source. It is a JSON object mapping one to eight short tenant IDs to distinct, random URL-safe tokens of 32–128 characters. Do not include tokens in source files, URLs, or command-line arguments. Restrict filesystem access to the database directory and backups to the local operator.

```text
python -m demo.server --port 8765 --policy psis --tenant-dir results/tenant-db
```

Open http://127.0.0.1:8765/. The Tenant access panel appears when a protected request receives 401. Enter the appropriate bearer token to inspect that tenant. The page holds the token in memory until refreshed or replaced. API clients send an Authorization bearer header. The service derives tenant identity from the token and ignores tenant headers. Each tenant has a separate SQLite file, receipt ledger, in-process outcome history and metrics. The published benchmark and its figures are shared synthetic data. Any credential for a tenant can operate that tenant's checkout and stock endpoints.

- `/healthz` reports process liveness. `/readyz` checks the tenant DB connection and dispatcher thread.
- `/api/metrics` gives tenant HTTP outcomes, queue depth, and dispatch counters. Counters reset at restart. A timeout for running work can mean the commit result is unknown. Checkout retries use the original key.
- The service limits each authenticated tenant to a burst of 120 protected HTTP requests and refills at 60 per second. A 429 includes Retry-After. Also bounded are eight HTTP workers, 24 queued dispatch jobs, two jobs per dispatch tick, a single concurrent simulation, and 1,000 receipt keys per tenant. Connections unable to enter the HTTP worker pool may close without a response.
- Checkout, snapshot publication and live reads run under the startup-selected policy. Database operations execute in a single writer lane per process; the live benchmark does not model parallel SQLite write execution.

## Backup and restore

Make consistent SQLite snapshots even while the service is running. Prepare destination directories first. The utility refuses to overwrite existing files and checks SQLite integrity and the expected tables. The example backs up tenant alpha and prepares a separate restored directory.

```text
python -m scripts.db_snapshot results/tenant-db/alpha.sqlite3 results/backups/alpha.sqlite3
python -m scripts.db_snapshot results/backups/alpha.sqlite3 results/recovered/alpha.sqlite3
```

Verify a restore on a separate localhost port with a tenant map containing only the restored tenant. Check readiness, snapshot version and a known receipt replay. Use an isolated copy so recovery checks cannot change the current store. Copy backups of all configured tenants before switching a complete installation to the restored directory. Keep the old directory for rollback. Stop the server with Ctrl+C.

This is a loopback deployment with local bearer credentials. TLS, multi-host routing, encrypted backup storage, centralized monitoring, credential issuance, sustained capacity validation and physical storage fault testing remain deployment work. Same-host timing is suitable as a smoke measurement. The held-out research results remain synthetic.
