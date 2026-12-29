"""Counters in the Prometheus text format, served on a separate local port."""

import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 5.0)


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: defaultdict[str, float] = defaultdict(float)
        self._gauges: dict[str, Callable[[], float]] = {}

    def add(self, name: str, amount: float = 1, **labels: str) -> None:
        text = ",".join(f'{key}="{value}"' for key, value in labels.items())
        with self._lock:
            self._counters[f"{name}{{{text}}}" if text else name] += amount

    def gauge(self, name: str, read: Callable[[], float]) -> None:
        self._gauges[name] = read

    @contextmanager
    def time(self, name: str) -> Iterator[None]:
        started = time.perf_counter()
        yield
        elapsed = time.perf_counter() - started
        for bucket in BUCKETS:
            if elapsed <= bucket:
                self.add(f"{name}_bucket", le=str(bucket))
        self.add(f"{name}_bucket", le="+Inf")
        self.add(f"{name}_sum", elapsed)
        self.add(f"{name}_count")

    def text(self) -> str:
        with self._lock:
            lines = [f"breachgrid_{name} {value:g}" for name, value in sorted(self._counters.items())]
        lines += [f"breachgrid_{name} {read():g}" for name, read in self._gauges.items()]
        return "\n".join(lines) + "\n"


def serve_metrics(metrics: Metrics, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = metrics.text().encode() if self.path == "/metrics" else b""
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            """Requests for metrics are not worth a log line."""

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, name="metrics", daemon=True).start()
    return server
