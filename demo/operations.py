"""Local principals, bounded request accounting, and monotonic rate limits."""
from collections import Counter
from hashlib import sha256
from hmac import compare_digest
import json
import re
from threading import Lock
from time import monotonic


def read_tokens(raw):
    def unique(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError("duplicate tenant")
        return data

    tokens = json.loads(raw, object_pairs_hook=unique)
    if (not isinstance(tokens, dict) or not 1 <= len(tokens) <= 8
            or any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", tenant)
                   or type(token) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token)
                   for tenant, token in tokens.items())
            or len(set(tokens.values())) != len(tokens)):
        raise ValueError("expected 1–8 distinct tenant IDs and URL-safe tokens of 32–128 characters")
    return tokens


class Operations:
    def __init__(self, states, tokens=None, burst=120, rate=60):
        if burst < 1 or rate <= 0:
            raise ValueError("invalid rate limit")
        self.states = states
        if tokens is not None and tokens.keys() != states.keys():
            raise ValueError("principal/state mapping mismatch")
        self.digests = {tenant: sha256(token.encode()).digest()
                        for tenant, token in (tokens or {}).items()}
        self.rate, self.burst = rate, burst
        self.lock = Lock()
        self.opened = monotonic()
        self.buckets = {tenant: (float(burst), self.opened) for tenant in states}
        self.responses = {tenant: Counter() for tenant in states}

    def principal(self, authorization):
        if not self.digests:
            return "local"
        scheme, _, value = authorization.partition(" ")
        if scheme != "Bearer" or not 32 <= len(value) <= 128:
            return None
        presented = sha256(value.encode()).digest()
        principal = None
        for tenant, digest in self.digests.items():
            if compare_digest(presented, digest):
                principal = tenant
        return principal

    def permit(self, tenant):
        with self.lock:
            now = monotonic()
            tokens, then = self.buckets[tenant]
            tokens = min(self.burst, tokens + (now-then)*self.rate)
            allowed = tokens >= 1
            self.buckets[tenant] = tokens - int(allowed), now
            return allowed

    def record(self, tenant, status):
        with self.lock:
            self.responses[tenant][status] += 1

    def status(self, tenant):
        with self.lock:
            return {"tenant": tenant, "uptime_s": round(monotonic()-self.opened, 3),
                    "responses": dict(self.responses[tenant]),
                    "rate_per_s": self.rate, "burst": self.burst}

