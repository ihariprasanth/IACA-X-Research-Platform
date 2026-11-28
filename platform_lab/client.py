"""Small Python SDK for the versioned simulator and staged loopback API."""
import http.client
import json
from time import sleep


class Client:
    def __init__(self, port=8770, *, token=None):
        self.conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        self.token = token

    def request(self, path, payload=None):
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        self.conn.request("GET" if payload is None else "POST", path,
                          json.dumps(payload) if payload is not None else None, headers)
        response = self.conn.getresponse()
        return response.status, json.loads(response.read())

    def checkout(self, key, quantity, attempts=2):
        if type(attempts) is not int or not 1 <= attempts <= 3:
            raise ValueError("attempts must be 1 to 3")
        for attempt in range(attempts):
            try:
                response = self.request("/v1/checkout", {"key": key, "quantity": quantity})
            except (OSError, http.client.HTTPException):
                self.close()
                response = (503, {"outcome": "transport_unknown_retry_same_key"})
            if response[0] != 503 or attempt+1 == attempts:
                return response
            sleep(.025 * 2**attempt)

    def simulate(self, **options):
        return self.request("/api/simulate", options)

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

