# Akvan testbench: AWS ARM smoke result

On 2026-12-31, the first benign pipeline smoke test ran on one `m7g.2xlarge` Graviton EC2 host in `us-east-1a`. The four Docker workers ran on AArch64 with a requested limit of one CPU and 3,500 MiB per worker. The controller ran the same fixed, randomly initialized four-layer MLP in one process and across the workers, with five measured runs each. The raw result is [saved as JSON](data/aws-smoke-2026-12-31.json).

| Check | Result |
| --- | --- |
| Output comparison | Identical SHA-256 hashes; maximum absolute error `0.0` |
| Worker limits | All four reported `memory.max = 3670016000` bytes and `cpu.max = 100000 100000`; `worker_limits_observed = true` |
| Median single-process time | 0.134 ms |
| Median distributed time | 2.866 ms |
| Worker memory peak | 19.7–20.2 MB across the four workers |

This validates output comparison, measurement wiring, ARM container execution and cgroup enforcement for the test harness. The timing difference is dominated by plumbing for this tiny model and is not an LLM performance estimate. The low memory peaks do not test whether a 3.5-GB model fits. All workers shared one EC2 host, so this run gives no evidence of independent device-failure resilience. It does not emulate Raspberry Pi hardware or reproduce the paper's model or worm results.

The temporary CloudFormation stack was deleted after exporting the result. The next measurement gate is a pinned, benign public small model with fixed inputs and repeat runs, followed by measured resource use and failure tests. No production device or network was involved.
