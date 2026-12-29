"""Small process-wide budget for the single-worker public classroom demo."""

from collections import deque
from time import monotonic


class DemoLimits:
    def __init__(self):
        self.requests = deque()

    def check(self, method, headers):
        # Called on the ASGI event loop without yielding between checks.
        now = monotonic()
        while self.requests and self.requests[0] <= now - 60:
            self.requests.popleft()
        if len(self.requests) >= 600:
            return 429
        self.requests.append(now)
        if method == "POST":
            # The demo client sends fixed-size JSON. Reject unbounded streams
            # before FastAPI reads the request body.
            size = headers.get("content-length", "")
            if "transfer-encoding" in headers or not size.isdecimal():
                return 411
            if len(size) > 5 or int(size) > 16384:
                return 413
        return None
