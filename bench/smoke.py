#!/usr/bin/env python3
"""Benign distributed-inference plumbing check; not an LLM benchmark."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import random
import statistics
import time
from datetime import datetime, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


WIDTH = 16
LAYERS = 4
DEFAULT_WORKERS = ",".join(f"http://worker{i}:8080" for i in range(LAYERS))
DIRECT_HTTP = build_opener(ProxyHandler({}))


@lru_cache(maxsize=LAYERS)
def parameters(layer: int) -> tuple[list[list[float]], list[float]]:
    if not 0 <= layer < LAYERS:
        raise ValueError("invalid layer")
    rng = random.Random(1701 + layer)
    matrix = [[rng.uniform(-0.18, 0.18) for _ in range(WIDTH)] for _ in range(WIDTH)]
    bias = [rng.uniform(-0.05, 0.05) for _ in range(WIDTH)]
    return matrix, bias


def apply_layer(layer: int, vector: list[float]) -> list[float]:
    if len(vector) != WIDTH or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in vector):
        raise ValueError(f"expected {WIDTH} finite numbers")
    matrix, bias = parameters(layer)
    return [math.tanh(math.fsum(w * x for w, x in zip(row, vector)) + b) for row, b in zip(matrix, bias)]


def reference(vector: list[float]) -> list[float]:
    for layer in range(LAYERS):
        vector = apply_layer(layer, vector)
    return vector


def cgroup_value(path: str) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def worker_metadata(layer: int) -> dict[str, object]:
    return {
        "layer": layer,
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "memory_max_bytes": cgroup_value("/sys/fs/cgroup/memory.max"),
        "cpu_max": cgroup_value("/sys/fs/cgroup/cpu.max"),
        "memory_peak_bytes": cgroup_value("/sys/fs/cgroup/memory.peak"),
    }


def make_handler(layer: int) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status: int, payload: dict[str, object]) -> None:
            encoded = json.dumps(payload, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:
            if self.path == "/meta":
                self.reply(200, worker_metadata(layer))
            elif self.path == "/health":
                self.reply(200, {"ready": True, "layer": layer})
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path != "/infer":
                self.reply(404, {"error": "not found"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    raise ValueError("invalid request size")
                data = json.loads(self.rfile.read(size))
                if data.get("layer") != layer:
                    raise ValueError("wrong layer")
                self.reply(200, {"vector": apply_layer(layer, data["vector"])})
            except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
                self.reply(400, {"error": str(exc)})

        def log_message(self, format: str, *args: object) -> None:
            pass

    return Handler


def get_json(url: str) -> dict[str, object]:
    with DIRECT_HTTP.open(url, timeout=5) as response:
        return json.load(response)


def post_json(url: str, payload: dict[str, object]) -> dict[str, object]:
    request = Request(
        url,
        data=json.dumps(payload, separators=(",", ":")).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with DIRECT_HTTP.open(request, timeout=10) as response:
        return json.load(response)


def wait_for_workers(workers: list[str]) -> list[dict[str, object]]:
    for attempt in range(30):
        try:
            metadata = [get_json(f"{url}/meta") for url in workers]
            if [item["layer"] for item in metadata] != list(range(LAYERS)):
                raise ValueError("worker order does not match layer order")
            return metadata
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 29:
                raise
            time.sleep(0.25)
    raise RuntimeError("workers unavailable")


def distributed(vector: list[float], workers: list[str]) -> list[float]:
    for layer, url in enumerate(workers):
        vector = post_json(f"{url}/infer", {"layer": layer, "vector": vector})["vector"]
    return vector


def digest(vector: list[float]) -> str:
    return hashlib.sha256(json.dumps(vector, separators=(",", ":")).encode()).hexdigest()


def parse_memory_limit(value: str) -> int:
    suffix = value[-1].lower()
    if suffix in "kmgt":
        return int(value[:-1]) * 1024 ** ("kmgt".index(suffix) + 1)
    return int(value)


def observed_limits(metadata: list[dict[str, object]], memory_limit: int, cpus: float) -> bool:
    for worker in metadata:
        try:
            memory = int(worker["memory_max_bytes"])
            quota, period = str(worker["cpu_max"]).split()
            if memory > memory_limit or quota == "max" or int(quota) / int(period) > cpus + 1e-6:
                return False
        except (ValueError, TypeError, KeyError):
            return False
    return True


def run_controller(workers: list[str], runs: int, memory_limit: int, cpus: float) -> dict[str, object]:
    if len(workers) != LAYERS or runs < 1:
        raise ValueError(f"expected {LAYERS} workers and at least one run")
    metadata = wait_for_workers(workers)
    vector = [math.sin(i + 1) / 3 for i in range(WIDTH)]
    expected = reference(vector)
    distributed(vector, workers)  # Warmup.
    local_ms: list[float] = []
    remote_ms: list[float] = []
    errors: list[float] = []
    observed: list[float] = []
    for _ in range(runs):
        start = time.perf_counter()
        reference(vector)
        local_ms.append((time.perf_counter() - start) * 1000)
        start = time.perf_counter()
        observed = distributed(vector, workers)
        remote_ms.append((time.perf_counter() - start) * 1000)
        errors.append(max(abs(a - b) for a, b in zip(expected, observed)))
    error = max(errors)
    return {
        "schema": "project-ultron.pipeline-smoke.v1",
        "purpose": "benign four-layer plumbing check; not LLM or Pi performance evidence",
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "model": "deterministic-mlp-4x16",
        "runs": runs,
        "reference_sha256": digest(expected),
        "distributed_sha256": digest(observed),
        "max_absolute_error": error,
        "match_within_1e-12": error < 1e-12,
        "reference_median_ms": statistics.median(local_ms),
        "distributed_median_ms": statistics.median(remote_ms),
        "reference_runs_ms": local_ms,
        "distributed_runs_ms": remote_ms,
        "controller_architecture": platform.machine(),
        "requested_worker_memory_max_bytes": memory_limit,
        "requested_worker_cpus": cpus,
        "worker_limits_observed": observed_limits(metadata, memory_limit, cpus),
        "workers": metadata,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    worker = sub.add_parser("worker")
    worker.add_argument("--layer", type=int, required=True)
    worker.add_argument("--bind", default="127.0.0.1")
    worker.add_argument("--port", type=int, default=8080)
    controller = sub.add_parser("controller")
    controller.add_argument("--workers", default=DEFAULT_WORKERS)
    controller.add_argument("--runs", type=int, default=5)
    controller.add_argument("--output", type=Path)
    controller.add_argument("--expected-memory-limit", default="3500m")
    controller.add_argument("--expected-cpus", type=float, default=1.0)
    args = parser.parse_args()
    if args.mode == "worker":
        parameters(args.layer)
        HTTPServer((args.bind, args.port), make_handler(args.layer)).serve_forever()
    else:
        report = run_controller(
            args.workers.split(","), args.runs, parse_memory_limit(args.expected_memory_limit), args.expected_cpus
        )
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
        if not report["match_within_1e-12"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
