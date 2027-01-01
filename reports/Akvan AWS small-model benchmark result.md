# Akvan testbench: AWS small-model benchmark

On 2027-01-01, the benign [SmolLM2-135M benchmark](../bench/llm-benchmark.md) ran on one `m7g.2xlarge` EC2 host in `us-east-1a`. Four AArch64 containers each ran one layer shard under a 3,500-MiB memory limit and one-CPU quota. A controller on the same host ran the complete reference model and distributed path. The exact model revision, runtime versions, prompts and all ten trial records are in the [raw JSON result](data/aws-llm-2027-01-01.json).

| Measurement | Result |
| --- | --- |
| Workload | Two fixed prompts, five repeats each, four greedy new tokens per trial; one warmup per path and prompt |
| Correctness | Generated tokens matched in all ten trials; maximum absolute logit error `0.0` |
| Reference median | 365.6 ms per four-token trial |
| Distributed median | 559.9 ms per four-token trial, 1.53× the reference median |
| HTTP body traffic | Median 2,903,748 bytes per distributed four-token trial, counting requests plus responses |
| Worker limits | All four reported `memory.max = 3670016000` bytes and `cpu.max = 100000 100000`; resource gate passed |
| Worker resident memory | 467–482 MB at the final metadata check |

These timings apply to float32, eager attention and full-sequence recomputation on this specific Graviton host. They are not tokens-per-second estimates for an optimized serving stack. The traffic figure counts JSON HTTP bodies, excluding headers and lower network layers. The workers share the model file on disk; each loads only its assigned layer tensors into memory. Cgroup `memory.peak` values were 335–349 MB, below process RSS because shared file-backed pages can be charged to a different cgroup. Neither number alone establishes a physical Raspberry Pi memory profile.

The four containers share one EC2 host and subnet, so this run does not measure recovery from an independent device or network failure. It does not emulate Pi hardware or reproduce Akvan's 80B-model results. The next experimental gate is repeated failure and network-impairment trials on a separately provisioned testbed, with measured achieved conditions and reset between trials.

After exporting the result, the temporary CloudFormation stack reached `DELETE_COMPLETE` and its EC2 instance was terminated.
