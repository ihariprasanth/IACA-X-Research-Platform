"""Version 1 intent contracts. All times are integer simulation slots."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    semantics: str
    reliability: str
    latency: int
    max_age: int = 0
    may_drop: bool = False
    may_coalesce: bool = False
    may_delta: bool = False
    drop_percent: int = 0
    retries: int = 2
    mode: str = "bounded_delay"
    may_batch: bool = False
    may_cache: bool = False
    weight: int = 1
    sensitivity: str = "synthetic"
    policy_version: int = 1

    def __post_init__(self):
        if self.semantics not in ("transactional", "event", "latest_snapshot", "optional"):
            raise ValueError("unknown semantics")
        if self.reliability not in ("must_record", "must_ack", "best_effort"):
            raise ValueError("unknown reliability")
        if any(type(x) is not int for x in (self.latency, self.max_age, self.drop_percent,
                                            self.retries, self.weight, self.policy_version)):
            raise ValueError("contract bounds must be integers")
        if any(type(flag) is not bool for flag in (self.may_drop, self.may_coalesce,
                                                   self.may_delta, self.may_batch, self.may_cache)):
            raise ValueError("permissions must be booleans")
        if (self.latency < 1 or self.max_age < 0 or self.retries < 0
                or not 0 <= self.drop_percent <= 100 or self.weight < 1
                or self.policy_version != 1 or self.sensitivity != "synthetic"
                or self.mode not in ("immediate", "bounded_delay", "opportunistic")):
            raise ValueError("invalid contract bounds or metadata")
        if self.semantics == "transactional" and self.reliability != "must_record":
            raise ValueError("transactions require a record")
        if (self.may_coalesce or self.may_delta) and self.semantics != "latest_snapshot":
            raise ValueError("representation changes require snapshot semantics")
        if self.semantics == "latest_snapshot" and self.max_age < 1:
            raise ValueError("snapshots require a freshness limit")
        if self.lossy and (self.reliability != "best_effort" or self.semantics not in
                           ("latest_snapshot", "optional")):
            raise ValueError("loss requires eligible best effort semantics")
        if self.drop_percent and not self.lossy:
            raise ValueError("loss budget needs a permission")

    @property
    def lossy(self):
        return self.may_drop or self.may_coalesce

    @property
    def category(self):
        if self.reliability != "best_effort" or self.semantics == "transactional":
            return 0
        return 2 if self.semantics == "optional" else 1


@dataclass(frozen=True)
class Request:
    request_id: str
    tenant: str
    client: str
    stream: str
    intent: Intent
    produced: int
    arrival: int
    size: int
    cost: int
    version: int = 0
    predecessor: int = 0
    key: str = ""
    expiry: int | None = None
    operation: str = "deliver"
    event_type: str = "message"

    def __post_init__(self):
        numbers = (self.produced, self.arrival, self.size, self.cost, self.version, self.predecessor)
        if any(type(x) is not int for x in numbers) or (
            self.expiry is not None and type(self.expiry) is not int
        ):
            raise ValueError("invalid numeric field")
        identities = (self.request_id, self.tenant, self.client, self.stream,
                      self.operation, self.event_type)
        if not isinstance(self.intent, Intent) or not all(
            type(x) is str and 0 < len(x) <= 256 for x in identities
        ) or type(self.key) is not str or len(self.key) > 256:
            raise ValueError("invalid identity or contract")
        if not 0 <= self.produced <= self.arrival or min(self.size, self.cost) < 1:
            raise ValueError("invalid time or demand")
        if self.expiry is not None and self.expiry <= self.produced:
            raise ValueError("expiry precedes or equals creation")
        if self.intent.semantics == "transactional" and not self.key:
            raise ValueError("transaction requires idempotency key")
        if not 0 <= self.predecessor <= self.version or (
            self.version and self.predecessor != self.version - 1
        ) or (self.intent.semantics in ("event", "latest_snapshot") and not self.version):
            raise ValueError("invalid version dependency")

    @property
    def deadline(self):
        return self.arrival + self.intent.latency

    @property
    def channel(self):
        return self.tenant, self.client, self.stream

    @property
    def budget_group(self):
        return self.channel, self.intent

    @property
    def identity(self):
        return self.tenant, self.client, self.stream, self.key

    @property
    def fingerprint(self):
        return self.operation, self.event_type, self.version, self.predecessor, self.size, self.cost

