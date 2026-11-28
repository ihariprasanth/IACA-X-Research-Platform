"""Baselines and a greedy, shielded predictive heuristic."""
from collections import Counter, deque
from statistics import mean, quantiles
from math import isfinite


BASELINES = ("fifo", "priority", "fair", "edf", "reactive", "adaptive", "predictive", "max_min")
ABLATIONS = ("no_prediction", "no_uncertainty", "no_fairness", "no_freshness", "no_representation")


class Policy:
    def __init__(self, name, alpha=.35, threshold=.75, horizon=3, freshness_weight=2,
                 forecasting="ewma"):
        if name not in (*BASELINES, "psis", *ABLATIONS):
            raise ValueError(name)
        self.name = name
        self.alpha = alpha
        self.threshold = threshold
        self.horizon = horizon
        self.freshness_weight = freshness_weight
        self.forecasting = forecasting
        self.represent = name in ("reactive", "adaptive", "predictive", "psis",
                                  "no_prediction", "no_uncertainty", "no_fairness", "no_freshness")
        self.psis = name in ("psis", *ABLATIONS)
        self.overloaded = False
        self.until = 0
        self.time = -1
        self.level = None
        self.errors = deque(maxlen=32)
        self.history = deque(maxlen=40)

    def observe(self, work, capacity, depth, limit, backlog_cost):
        self.time += 1
        actual = sum(work)
        try:
            predicted = {"ewma": lambda: self.level,
                         "mean": lambda: mean(self.history),
                         "seasonal": lambda: self.history[-10]}[self.forecasting]()
            if predicted is not None and (not isfinite(predicted) or predicted < 0):
                predicted = None
        except (IndexError, KeyError, ValueError, TypeError):
            predicted = None
        margin = (quantiles(self.errors, n=10, method="inclusive")[-1]
                  if len(self.errors) >= 5 else 0)
        if predicted is not None:
            self.errors.append(abs(actual - predicted))
        self.history.append(actual)
        if self.level is None or not isfinite(self.level):
            self.level = actual
        else:
            self.level = self.alpha * actual + (1 - self.alpha) * self.level
        pressure = depth / limit
        predict = self.name in ("predictive", "psis", *ABLATIONS) and self.name != "no_prediction"
        if self.name == "adaptive":
            pressure = max(pressure, self.level / max(capacity, 1))
        if predict and predicted is not None:
            upper = predicted + (margin if self.psis and self.name != "no_uncertainty" else 0)
            pressure = max(pressure, (upper * self.horizon + backlog_cost) /
                           max(1, capacity * self.horizon))
        if pressure >= self.threshold:
            self.overloaded = True
            self.until = self.time + 2
        elif self.time >= self.until and pressure < self.threshold - .15:
            self.overloaded = False
        return (predicted, margin) if predict else (None, 0)

    def shed(self, r, fraction):
        return ((self.represent or self.psis) and r.intent.category == 2
                and fraction >= (self.threshold - .15 if self.overloaded else self.threshold))

    def defer(self, r, t, cpu, debt):
        return (self.psis and self.overloaded and r.intent.category == 2
                and t - r.arrival < self.horizon and debt < 4
                and t + self.horizon < min(r.deadline, r.expiry or r.deadline)
                and cpu <= (self.level or 0))

    def prepare(self, queue, capacity):
        if self.name != "max_min":
            return
        demand = Counter()
        for r in queue:
            demand[r.tenant] += r.cost
        remaining = capacity
        active = len(demand)
        for requested in sorted(demand.values()):
            fair_share = remaining / max(1, active)
            if requested >= fair_share:
                break
            remaining -= requested
            active -= 1
        share = remaining / max(1, active)
        issued = Counter()
        self.rounds = {}
        for r in sorted(queue, key=lambda r: (r.arrival, r.request_id)):
            issued[r.tenant] += r.cost
            allocation = min(demand[r.tenant], share)
            used = issued[r.tenant]
            self.rounds[r.request_id] = (used > allocation, used)

    def rank(self, r, t, service, debt):
        age = t - r.arrival
        k = r.intent.category
        if self.name == "fifo":
            score = r.arrival
        elif self.name == "fair":
            score = (service[r.tenant] + r.cost) / r.intent.weight
        elif self.name == "max_min":
            score = self.rounds[r.request_id]
        elif self.name == "edf":
            score = r.deadline
        elif self.psis:
            urgency = 0
            if r.intent.semantics == "latest_snapshot" and self.name != "no_freshness":
                urgency = self.freshness_weight * max(0, t - r.produced + 1 - r.intent.max_age)
            fairness = 0 if self.name == "no_fairness" else min(12, debt[r.tenant])
            score = min(r.deadline - t, 20) + (6 if self.overloaded else 3) * k - urgency - fairness
        else:
            score = -1 if age >= 20 else k
        return score, r.arrival, r.request_id




