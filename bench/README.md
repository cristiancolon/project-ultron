# Benign inference pipeline setup

This is a **plumbing smoke test**, not an LLM benchmark or Raspberry Pi emulation. A fixed, randomly initialized 4-layer network runs once in a single Python process and once across four isolated containers. The controller compares outputs and records each worker's observed cgroup limits. No model weights are downloaded and no device discovery or propagation is performed.

Prerequisite: Docker with Compose, Python 3.10 or newer, and enough memory for four small containers. From the repository root:

```sh
docker compose up -d --build
docker compose build controller
mkdir -p bench/results
docker compose run --rm --no-deps controller > bench/results/local-smoke.json
docker compose down
```

The containers expose no host ports and share an internal Docker network. The pilot configuration requests a `3500m` container limit (3,500 MiB total) and one CPU per worker. The smoke model uses far less memory. This total container limit is only an approximation to the paper's reported 3.5 GB available to its model; it is not an exact model-allocation measurement. A reported limit is **not** evidence that the model fills that limit or that the CPU behaves like a Raspberry Pi.

Review `match_within_1e-12`, `max_absolute_error`, `worker_limits_observed`, and the workers' cgroup values in the JSON result. The latency fields verify that measurement is wired up; their tiny-model values are not useful as LLM performance estimates. Some nested Docker environments accept limits in Compose but expose only an outer cgroup to the container; in that case `worker_limits_observed` is false and resource fidelity has **not** passed. The cloud run must pass this check before its memory or CPU results are interpreted.

The next gate is to replace the smoke network with a fixed, benign, public small model, pin its weights and runtime, and repeat the same reference-versus-worker comparison. Cloud provisioning and QEMU remain separate steps in the [testbench design](../reports/Akvan%20cloud%20testbench%20design.md).

In the Codex workspace smoke run on 2026-12-31, the four-worker output matched the single-process reference exactly. The requested `3500m`/one-CPU limits did **not** appear in the workers' cgroup files: they reported an 8-GiB outer memory limit and two CPUs. This local run validates pipeline wiring only; the AWS host must pass the resource-limit check anew.

The [AWS ARM smoke run](../reports/Akvan%20AWS%20smoke%20result.md) passed the resource-limit and output checks on a Graviton EC2 host. It remains a tiny-model plumbing test.
