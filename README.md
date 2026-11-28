# IACA-X Research Platform

**Status: Ongoing research prototype**

IACA-X studies how application services can keep time-sensitive work responsive when incoming demand exceeds the available compute or network capacity. The reference workload is a two-stage checkout flow: reserve inventory, then confirm the order. Checkout requests share service capacity with background work.

## What problem does it solve?

During a traffic spike, treating all work alike can put urgent checkout requests behind less time-sensitive background tasks. Prioritizing the reservation stage on its own can have a different failure mode: the confirmation queue grows, and checkouts still miss their end-to-end deadlines. Retries and reservation expiry also need consistent handling so that an interrupted checkout does not leave inventory reserved indefinitely or decrement stock twice.

IACA-X investigates when the scheduler should prioritize an urgent checkout, when it should give background work a turn, and whether speeding up one stage improves the outcome the customer actually sees.

## How the platform works

- **Deterministic Python simulator.** Reruns seeded synthetic workloads with explicit CPU, network, and queue constraints. It compares policies on the same traffic and records latency, completion, and freshness.
- **Application intent contracts.** The simulator distinguishes deadline-sensitive requests from work that can tolerate deferral or an equivalent snapshot. Policy decisions respect the declared contract for each request type.
- **Staged checkout sandbox.** A local HTTP API models inventory reservation and order confirmation. A SQLite-backed ledger stores expiry and compensation state. Retries reuse an idempotency key to resume or retrieve the same logical checkout.
- **Research console.** The dashboard saves and compares experiment runs, shows settings and outcome differences, and displays representative request traces. A versioned Python client and trace export support local integration and analysis.

## How it is optimized

1. **Prioritize work using more than arrival order.** The experimental PSIS policy weighs queue pressure, expected demand, tenant service debt, deadlines, and data freshness. FIFO and earliest-deadline-first provide comparison points.
2. **Check downstream capacity before promotion.** The guarded policy advances an urgent reservation only when the next dispatch batch can also accommodate confirmation. Aged background requests get dispatch opportunities. PSIS remains the default because the guarded policy's benefit depends on the workload.
3. **Separate transport overhead from scheduling effects.** The load harness uses fixed-rate offers, matched runs, and independent server processes. It measures client pacing, HTTP time, and stage wait separately. HTTP connection reuse reduces avoidable setup overhead.
4. **Measure the full request.** A checkout counts as on time only when the complete reservation-to-confirmation flow succeeds within its deadline. The experiments also track background completion and p95 stage wait.

## Selected measurements

The following results are from a **local HTTP sandbox with synthetic traffic**. They describe the tested host and workload.

| Scenario | Comparison | Observed result |
| --- | --- | --- |
| 550 requests/s, checkout p95 | New connections vs. HTTP connection reuse | **34.21 ms to 10.10 ms** |
| 115 requests/s with injected stage delay, on-time checkout | PSIS vs. guarded policy | **30.83% to 36.46%** |
| Same 115 requests/s case, confirmation wait p95 | PSIS vs. guarded policy | **8.98 ms to 6.96 ms** |
| 170 requests/s with injected stage delay, on-time checkout | PSIS vs. guarded policy | **6.58% for both** |

The guarded policy missed the absolute checkout deadline target in both injected-delay cases. The verified follow-up included 51 matched runs, eight separate soak runs, 48 passing tests, and five independent SimPy checks for compute-only FIFO behavior. The project also maintains a separate 765-run simulator archive.

## Current scope and next work

This repository documents the research prototype. The simulator, service, and experiments are maintained in a separate development workspace. Production validation is pending. Planned work includes replaying sanitized workload traces, testing longer and more varied traffic patterns, improving background-service guarantees, and evaluating persistence and recovery across multiple hosts.
