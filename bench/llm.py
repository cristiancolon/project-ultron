#!/usr/bin/env python3
"""Benign four-shard SmolLM2 inference benchmark on a fixed prompt set."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

import torch
import transformers
from safetensors import safe_open
from transformers import AutoModelForCausalLM, AutoTokenizer, LlamaConfig
from transformers.models.llama.modeling_llama import LlamaDecoderLayer, LlamaRMSNorm, LlamaRotaryEmbedding


MODEL = Path(os.environ.get("MODEL_DIR", "/model"))
WORKERS = [f"http://worker{i}:8080" for i in range(4)]
PROMPTS = ["A careful experiment records", "The next number after one, two, three is"]
DIRECT_HTTP = build_opener(ProxyHandler({}))
MAX_REQUEST_BYTES = 4 * 1024 * 1024


def config() -> LlamaConfig:
    value = LlamaConfig.from_json_file(str(MODEL / "config.json"))
    value._attn_implementation = "eager"
    return value


def layer_bounds(shard: int, count: int) -> tuple[int, int]:
    if not 0 <= shard < 4:
        raise ValueError("invalid shard")
    return shard * count // 4, (shard + 1) * count // 4


def cgroup_value(name: str) -> str | None:
    try:
        return (Path("/sys/fs/cgroup") / name).read_text().strip()
    except OSError:
        return None


def rss_bytes() -> int:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    return 0


class Shard:
    def __init__(self, shard: int):
        self.config = config()
        self.shard = shard
        self.start, self.end = layer_bounds(shard, self.config.num_hidden_layers)
        self.rotary = LlamaRotaryEmbedding(self.config).eval()
        self.layers = []
        with safe_open(str(MODEL / "model.safetensors"), framework="pt", device="cpu") as weights:
            keys = list(weights.keys())
            for index in range(self.start, self.end):
                layer = LlamaDecoderLayer(self.config, index).eval()
                prefix = f"model.layers.{index}."
                state = {key[len(prefix):]: weights.get_tensor(key) for key in keys if key.startswith(prefix)}
                layer.load_state_dict(state, strict=True)
                self.layers.append(layer)

    @torch.inference_mode()
    def infer(self, values: list[list[float]]) -> list[list[float]]:
        if not 1 <= len(values) <= 128 or any(len(row) != self.config.hidden_size for row in values):
            raise ValueError("invalid hidden-state shape")
        hidden = torch.tensor(values, dtype=torch.float32).unsqueeze(0)
        length = hidden.shape[1]
        positions = torch.arange(length).unsqueeze(0)
        causal = torch.full((length, length), torch.finfo(hidden.dtype).min).triu_(1)[None, None]
        position_embeddings = self.rotary(hidden, positions)
        for layer in self.layers:
            hidden = layer(
                hidden,
                attention_mask=causal,
                position_ids=positions,
                cache_position=positions[0],
                position_embeddings=position_embeddings,
                use_cache=False,
            )[0]
        return hidden.squeeze(0).tolist()

    def metadata(self) -> dict[str, object]:
        return {
            "shard": self.shard,
            "layers": [self.start, self.end],
            "architecture": platform.machine(),
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "memory_max_bytes": cgroup_value("memory.max"),
            "memory_peak_bytes": cgroup_value("memory.peak"),
            "cpu_max": cgroup_value("cpu.max"),
            "rss_bytes": rss_bytes(),
        }


def handler_for(shard: Shard) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code: int, value: dict[str, object]) -> None:
            body = json.dumps(value, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/meta":
                self.reply(200, shard.metadata())
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path != "/infer":
                self.reply(404, {"error": "not found"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_REQUEST_BYTES:
                    raise ValueError("invalid request size")
                value = json.loads(self.rfile.read(size))
                if value["shard"] != shard.shard:
                    raise ValueError("wrong shard")
                self.reply(200, {"hidden": shard.infer(value["hidden"])})
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                self.reply(400, {"error": str(exc)})

        def log_message(self, format: str, *args: object) -> None:
            pass

    return Handler


def get_json(url: str) -> dict[str, object]:
    with DIRECT_HTTP.open(url, timeout=20) as response:
        return json.load(response)


def post_json(url: str, payload: dict[str, object]) -> tuple[dict[str, object], int]:
    data = json.dumps(payload, separators=(",", ":")).encode()
    request = Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with DIRECT_HTTP.open(request, timeout=60) as response:
        body = response.read()
    return json.loads(body), len(data) + len(body)


@torch.inference_mode()
def reference_generate(model, input_ids: list[int], new_tokens: int) -> tuple[list[int], list[torch.Tensor]]:
    sequence = list(input_ids)
    logits_by_step = []
    for _ in range(new_tokens):
        logits = model(torch.tensor([sequence]), use_cache=False, logits_to_keep=1).logits[0, -1].float()
        logits_by_step.append(logits)
        sequence.append(int(logits.argmax()))
    return sequence[len(input_ids):], logits_by_step


@torch.inference_mode()
def distributed_generate(
    model, input_ids: list[int], new_tokens: int, workers: list[str]
) -> tuple[list[int], list[torch.Tensor], int]:
    sequence = list(input_ids)
    logits_by_step = []
    transferred = 0
    for _ in range(new_tokens):
        hidden = model.model.embed_tokens(torch.tensor([sequence]))[0].float().tolist()
        for shard, url in enumerate(workers):
            reply, size = post_json(f"{url}/infer", {"shard": shard, "hidden": hidden})
            hidden = reply["hidden"]
            transferred += size
        normalized = model.model.norm(torch.tensor(hidden, dtype=torch.float32))
        logits = model.lm_head(normalized[-1]).float()
        logits_by_step.append(logits)
        sequence.append(int(logits.argmax()))
    return sequence[len(input_ids):], logits_by_step, transferred


def limits_observed(workers: list[dict[str, object]], memory: int, cpus: float) -> bool:
    for worker in workers:
        try:
            quota, period = str(worker["cpu_max"]).split()
            if int(worker["memory_max_bytes"]) > memory or quota == "max" or int(quota) / int(period) > cpus:
                return False
        except (ValueError, TypeError, KeyError):
            return False
    return True


def controller(runs: int, new_tokens: int, expected_memory: int, expected_cpus: float, workers: list[str]) -> dict[str, object]:
    if runs < 1 or not 1 <= new_tokens <= 16:
        raise ValueError("invalid run count or token count")
    for attempt in range(60):
        try:
            metadata = [get_json(f"{url}/meta") for url in workers]
            if [item["shard"] for item in metadata] == list(range(4)):
                break
        except OSError:
            pass
        if attempt == 59:
            raise RuntimeError("workers unavailable")
        time.sleep(1)
    cfg = config()
    expected_bounds = [list(layer_bounds(i, cfg.num_hidden_layers)) for i in range(4)]
    if [item["layers"] for item in metadata] != expected_bounds:
        raise ValueError("worker partition mismatch")
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        str(MODEL), local_files_only=True, use_safetensors=True, torch_dtype=torch.float32,
        attn_implementation="eager",
    ).eval()
    trials = []
    for prompt in PROMPTS:
        ids = tokenizer.encode(prompt, add_special_tokens=True)
        reference_generate(model, ids, 1)
        distributed_generate(model, ids, 1, workers)
        for repeat in range(runs):
            start = time.perf_counter()
            local_tokens, local_logits = reference_generate(model, ids, new_tokens)
            local_ms = (time.perf_counter() - start) * 1000
            start = time.perf_counter()
            remote_tokens, remote_logits, transferred = distributed_generate(model, ids, new_tokens, workers)
            remote_ms = (time.perf_counter() - start) * 1000
            error = max((a - b).abs().max().item() for a, b in zip(local_logits, remote_logits))
            trials.append({
                "prompt": prompt, "repeat": repeat, "input_tokens": len(ids),
                "reference_tokens": local_tokens, "distributed_tokens": remote_tokens,
                "tokens_match": local_tokens == remote_tokens,
                "max_absolute_logit_error": error,
                "reference_ms": local_ms, "distributed_ms": remote_ms,
                "http_body_bytes": transferred,
            })
    metadata = [get_json(f"{url}/meta") for url in workers]
    return {
        "schema": "project-ultron.smollm2-benchmark.v1",
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "model": "HuggingFaceTB/SmolLM2-135M",
        "revision": "93efa2f097d58c2a74874c7e644dbc9b0cee75a2",
        "model_sha256": "80521b40281d6ce74e35c9282c22539e75aa0ac8578892b2a59955ef78d55da1",
        "sharding": "30 transformer layers split 7/8/7/8; controller holds embedding, final norm and head",
        "precision": "float32; eager attention; full-sequence recomputation; greedy decoding",
        "controller_architecture": platform.machine(),
        "torch": torch.__version__, "transformers": transformers.__version__,
        "runs_per_prompt": runs, "new_tokens": new_tokens,
        "reference_median_ms": statistics.median(t["reference_ms"] for t in trials),
        "distributed_median_ms": statistics.median(t["distributed_ms"] for t in trials),
        "all_tokens_match": all(t["tokens_match"] for t in trials),
        "max_absolute_logit_error": max(t["max_absolute_logit_error"] for t in trials),
        "worker_limits_observed": limits_observed(metadata, expected_memory, expected_cpus),
        "workers": metadata, "trials": trials,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    worker = sub.add_parser("worker")
    worker.add_argument("--shard", type=int, required=True)
    worker.add_argument("--bind", default="127.0.0.1")
    worker.add_argument("--port", type=int, default=8080)
    run = sub.add_parser("controller")
    run.add_argument("--runs", type=int, default=5)
    run.add_argument("--new-tokens", type=int, default=4)
    run.add_argument("--workers", default=",".join(WORKERS))
    run.add_argument("--expected-memory-bytes", type=int, default=3670016000)
    run.add_argument("--expected-cpus", type=float, default=1.0)
    args = parser.parse_args()
    torch.set_num_threads(1)
    if args.mode == "worker":
        shard = Shard(args.shard)
        HTTPServer((args.bind, args.port), handler_for(shard)).serve_forever()
    else:
        workers = args.workers.split(",")
        if len(workers) != 4:
            raise ValueError("expected four worker URLs")
        report = controller(args.runs, args.new_tokens, args.expected_memory_bytes, args.expected_cpus, workers)
        print(json.dumps(report, indent=2), flush=True)
        if not report["all_tokens_match"] or report["max_absolute_logit_error"] > 1e-3 or not report["worker_limits_observed"]:
            raise SystemExit("benchmark gate failed")


if __name__ == "__main__":
    main()
