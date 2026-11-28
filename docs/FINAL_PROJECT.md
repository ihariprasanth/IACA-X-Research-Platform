# IACA-X final-year engineering project

**20 November 2026 · Local engineering delivery**

## Abstract

IACA-X tests whether promoting a ready predecessor improves deadline attainment under compute and bandwidth pressure while preserving message contracts. The deliverables include a deterministic simulator, an on-disk inventory reservation service, and a research console. Scored promotion improved critical on-time completion by 2.11, 1.21 and 1.29 percentage points in ordered held-out simulator cases. The separate live staged workload used real HTTP and SQLite with synthetic inputs, and verified a single stock deduction for each receipt key.

## Architecture

```mermaid
flowchart LR
  A[Open-loop HTTP client] --> B[Bounded stage admission]
  B --> C[Policy and eligibility check]
  C --> D[Reserve transaction]
  D --> E[Confirm transaction]
  E --> F[HTTP receipt and timing]
  D <--> S[(Isolated SQLite WAL store)]
  E <--> S
  C --> G[Background stock snapshot]
  G --> F
```

- **Canonical simulator.** The deterministic slot-based engine, contract-aware policies and frozen 765-run dataset are preserved.
- **Experimental simulator.** Deadline-Slack Recovery and the dependency-aware PSIS follow-up remain isolated. The follow-up preserves canonical verified snapshot deltas and can promote one eligible critical predecessor per slot.
- **Staged localhost service.** One checkout enqueues a reservation and a blocked confirmation. Reservation deducts stock and inserts a unique key in one commit. Confirmation uses a separate conditional commit. Matching retries join pending work or replay stored state. A matching retry after interruption can resume a pending reservation without another deduction. Snapshot reads are separately scheduled background work.
- **Research console.** The Project Results view adds staged measurements and a separately labeled held-out simulator table. The original sandbox, comparisons, seeded simulation and CSV export are available from the same console.

The staged server is standalone and loopback-only. It uses capped request bodies and HTTP workers, a 48-job stage queue, one dispatch lane and an independent SQLite file. The benchmarks use temporary files.

## Methods

The simulator froze seeds 1001–1010, 330 offered slots and five policies. The three ordered cases add isolated two-step transactions. Plain flash, unstructured bursts and steady traces have no chains. The 300-run follow-up returned zero contract audit violations.

The staged workload uses 60, 300, 550 and 900 offered HTTP requests/s, three seconds of open-loop offers and three repeats per policy and rate. Every policy receives the same offer sequence, and policy order rotates. Every fourth offer is a background snapshot read. A deterministic subset retries the preceding checkout key. Each trial uses a fresh on-disk SQLite WAL database with FULL synchronization.

Critical on-time completion counts the first successful response for each offered logical checkout key, including a valid same-key retry, within 140 ms of the original scheduled offer. Background on-time completion uses 180 ms. Failed and late operations stay in the denominator. End-to-end latency includes client pacing lag. P95 uses completed operations. Reservation waiting starts at admission, and confirmation waiting starts when the reservation commits. Stage service is timed separately.

A rate passes if at least 95% of critical and 90% of background operations are on time in every repeat. This is a short-window result for the measured host and implementation. The live bootstrap uses only three repeats and is descriptive.

The development dispatch comparison held WAL, workload and policy fixed. Early-ready mode releases the batch when two eligible jobs exist, with the same two-job cap per selection. A single ready job can still wait for the full tick. Early-ready mode was frozen for all final policy runs.

At 95 requests/s on development traffic, fixed-tick checkout p95 was 955–991 ms versus 24.5–25.2 ms with early-ready dispatch, across two repeats each. The comparison does not establish a portable timer or throughput gain. [Development measurements](../results/staged-tick-screen.csv)

## Held-out simulator results

| Ordered workload | Scored vs PSIS | Paired 95% interval | Optional change | Cheap vs PSIS |
|---|---:|---:|---:|---:|
| CPU-only | +2.11 pp | [1.91, 2.28] pp | −0.03 pp | +1.88 pp |
| Bandwidth-only | +1.21 pp | [0.68, 1.79] pp | −0.10 pp | +1.30 pp |
| Mixed | +1.29 pp | [0.14, 2.50] pp | −0.03 pp | +1.01 pp |

The scored policy lost four mixed seeds, raised conditional critical p99 in all three ordered conditions and increased snapshot age under mixed pressure. The chain-free guardrails tied PSIS. Cheap promotion used 138–160 µs per simulated slot versus 175–203 µs for scored promotion. The earlier DSR experiment regressed under bandwidth and mixed pressure when routine delta use changed. The follow-up retained verified deltas. [Full dependency study](DEPENDENCY_PSIS.md)

## Measured localhost results

The unpadded sweep audited **65,160 offered requests across 48 runs**. Every policy met both targets through **550 req/s**. Each policy missed at least one target at **900 req/s**. Values below average repeat-level statistics.

| Policy at 900 req/s | Critical on time | Background on time | Critical p95 | Reserve wait p95 | Confirm wait p95 |
|---|---:|---:|---:|---:|---:|
| Dependency-aware PSIS | 68.4% | 69.2% | 858.0 ms | 5.7 ms | 2.4 ms |
| PSIS | 91.0% | 95.5% | 121.2 ms | 31.3 ms | 0.9 ms |
| EDF | 67.1% | 67.2% | 1,141.4 ms | 15.9 ms | 2.8 ms |
| FIFO | 67.0% | 67.2% | 1,117.1 ms | 6.0 ms | 2.9 ms |

Dependency-aware PSIS had two 100% repeats and one 5.19% repeat at 900 req/s. Heavy client start lag and transport failures accompanied the third repeat. PSIS also missed the critical floor in every 900 req/s repeat. The dependency policy recorded zero promotions in this sweep, so the difference cannot be attributed to predecessor promotion. The descriptive paired interval for the critical change against PSIS at 900 req/s was −84.87 to +8.68 percentage points.

A separate 20-second check at 550 req/s completed 44,000 total offers across four policies. All achieved 100% critical and background on-time completion. Dependency-aware PSIS had 7.09 ms completed critical p95 and canonical PSIS had 6.84 ms. There were zero transport or HTTP 503 failures and no pending reservations after drain. This confirms the tested 550 req/s point over a longer window. [Soak CSV](../results/staged-soak.csv)

### Controlled live contention

A separate 36-run experiment audited 16,560 offers with injected service delays of 7 ms for reserve, 4 ms for confirm and 1 ms for background reads. These delays add to real SQLite activity. The same condition applies to all four policies. The result exercised actual priority promotion, which did not fire in the unpadded sweep.

| Offered rate | Critical on time, dependency / PSIS | Background on time, dependency / PSIS | Mean promotions/run |
|---|---:|---:|---:|
| 60 req/s | 100% / 100% | 100% / 100% | 0 |
| 115 req/s | 30.75% / 40.99% | 30.43% / 75.07% | 249.3 |
| 170 req/s | 5.04% / 5.25% | 4.12% / 10.59% | 456.3 |

At 115 req/s, critical on-time completion fell 10.24 points versus PSIS, with a descriptive interval of −11.18 to −9.01 points. Reservation wait p95 fell from 257.8 to 106.7 ms while confirmation wait p95 rose from 8.1 to 158.9 ms. This suggests that promoting reservations can move waiting downstream and consume background capacity. The experiment supports gating any future promotion on the successor's ability to run and testing that against a background service floor. It does not justify enabling promotion as a performance default. [Controlled protocol](../results/staged-controlled/frozen_config.json) · [Run metrics](../results/staged-controlled/runs.csv) · [Summary](../results/staged-controlled/summary.json)

## Prior art and limitations

Precedence-constrained deadlines, priority inheritance, verified delta bases and conditional writes have established precedents. The defensible contribution here is a reproducible comparison of bounded priority intervention, unchanged message semantics and observed cost. This review does not establish scientific novelty. [Precedence scheduling](https://link.springer.com/article/10.1007/BF00365326) · [Priority inheritance](https://www.cse.iitb.ac.in/~cs431/papers/pi-pcp.pdf) · [HTTP deltas](https://datatracker.ietf.org/doc/html/rfc3229) · [HTTP semantics](https://datatracker.ietf.org/doc/html/rfc9110)

The study uses one host, one SQLite writer and synthetic two-step chains. The load generator uses a new localhost HTTP connection per offer. Pending reservations do not expire automatically. Longer runs with a separate load generator, explicit connection-reuse comparisons and more dependency shapes are needed for stable capacity estimates. Real inventory would also need transactional expiration or compensation. No public deployment or deadline guarantee is claimed. Use `--policy psis` for the conventional staged reference and `--policy dependency` to demonstrate the experiment.

## Deliverables

- [Demo walkthrough and commands](FINAL_DEMO.md)
- [Staged protocol](../results/staged-final/frozen_config.json), [run metrics](../results/staged-final/runs.csv), [per-request trace](../results/staged-final/requests.csv), [summary](../results/staged-final/summary.json)
- [Canonical research report](RESEARCH_REPORT.md) and [final engineering PDF](../output/pdf/IACA-X_Final_Engineering_Report.pdf)
