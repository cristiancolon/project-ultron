# AWS full-model inference testbed

This is the next **benign inference** environment for Project Ultron. It is designed to hold the paper's 80B model class and compare other public coding models below 100B parameters. It does not provide the paper's withheld distributed runtime or abliterated checkpoint. The current [SmolLM2 harness](../../bench/llm.py) is specific to Llama decoder layers and cannot run these models unchanged.

## Model and workload matrix

The [Akvan paper](https://arxiv.org/html/2612.24445#S6) used an abliterated Qwen3-Coder-Next model (80B total, about 3B active per token, 48 layers), with about 82 GB of int8 weights across 30 simulated devices. The authors do not publish the exact altered checkpoint or full implementation. Use [official Qwen3-Coder-Next](https://huggingface.co/Qwen/Qwen3-Coder-Next) as a **different, public checkpoint** for the first full-size inference test. Keep the checkpoint distinction in every result.

The [candidate manifest](../../bench/full-model-candidates.json) records exact public revisions, parameter counts, weight-file sizes, architectures and licenses observed on 2027-01-02. All are ungated and below 100B total parameters. The additional coding-model candidates are [Qwen3-Coder-30B-A3B-Instruct](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct), [GLM-4.7-Flash](https://huggingface.co/zai-org/GLM-4.7-Flash), and [Kimi-Dev-72B](https://huggingface.co/moonshotai/Kimi-Dev-72B). They cover two smaller sparse models and a large dense model. Treat them as candidates, not a claim that a single benchmark ranks them as the best.

Run `python3 bench/full-model-config-check.py` in a local environment with Transformers installed to check those exact revisions without downloading weights or executing remote model code. The preflight passed with `transformers==5.27.1` on 2027-01-02. The prior `4.52.4` runtime did not recognize Qwen3 Next or GLM4 MoE Lite. Configuration recognition is only the first gate; weight loading and inference remain untested.

| Checkpoint | Total parameters | BF16 safetensors files | Architecture |
| --- | ---: | ---: | --- |
| Qwen3-Coder-Next | 79.67B | 159.36 GB | Qwen3 Next hybrid MoE |
| Qwen3-Coder-30B-A3B-Instruct | 30.53B | 61.07 GB | Qwen3 MoE |
| GLM-4.7-Flash | 31.22B | 62.44 GB | GLM4 MoE Lite |
| Kimi-Dev-72B | 72.71B | 145.41 GB | Qwen2 dense |

The official [Qwen3-Coder-Next FP8 files](https://huggingface.co/Qwen/Qwen3-Coder-Next-FP8) total 80.38 GB, but CPU FP8 execution is unverified. The official [Q8_0 GGUF files](https://huggingface.co/Qwen/Qwen3-Coder-Next-GGUF) total 84.81 GB and may be a CPU baseline after runtime compatibility is tested. Neither quantization is the paper's group-128 int8 format. Run only one large model at a time; delete cached weights before the next candidate. Record exact files and hashes used in each run.

## Host and QEMU lanes

The [CloudFormation template](full-model-stack.yaml) creates one disposable ARM EC2 host in an existing public subnet, with no inbound security-group rules, Systems Manager access, IMDSv2, a 400-GiB encrypted gp3 root disk and automatic stop after four hours. It uses a public IP only for outbound package and model downloads. No root or model-hub credentials go on the instance. The default `r7g.metal` has 64 vCPUs and 512 GiB; this leaves room for a 256-GiB QEMU/KVM guest plus host memory overhead. The cheaper `m7g.16xlarge` has 64 vCPUs and 256 GiB and is for the direct container lane; it does not offer the same KVM path. Confirm exact instance availability and `/dev/kvm` before treating the optional lane as runnable.

1. **Direct container lane:** on `m7g.16xlarge` or `r7g.metal`, compare a full-model single-process reference with 30 capped worker containers. Run reference and distributed trials sequentially to avoid holding two model copies in RAM. Cap each worker at 3.5 GB, then log actual memory and CPU use. This matches the paper's virtual worker count and memory constraint, but it does not emulate Pi hardware.
2. **Optional QEMU/KVM outer-VM lane:** on `r7g.metal`, first run `dnf install -y qemu-system-aarch64 qemu-img` and `python3 infra/aws/qemu-preflight.py`. [Amazon Linux lists both QEMU packages](https://docs.aws.amazon.com/linux/al2023/release-notes/all-packages-AL2023.12.html), but verify their availability on the launched AMI. If KVM is accessible, boot one generic AArch64 `virt` guest with 256 GiB and initially 48 vCPUs, then place the same 30 capped containers inside it. This resembles the paper's QEMU/KVM VM around a container fleet. The paper's server had 128 cores for its 64-vCPU guest; a 64-vCPU guest on this 64-vCPU host would contend with its own host, so its timing would not match that setup. Start with a small guest before allocating the full guest. The guest machine is generic ARM, not a Raspberry Pi.
3. **Optional Pi-board compatibility lane:** QEMU's [`raspi4b` machine](https://www.qemu.org/docs/master/system/arm/raspi.html) models a Cortex-A72 board with **2 GiB** of RAM. It cannot hold the paper's 2.45–2.86-GB weight shard plus runtime overhead. Use it only for a reduced-model boot and software-compatibility check, with timings labeled software-emulation results. It does not validate full-model Pi 4 performance.

The QEMU script checks installed machines and KVM access; it does **not** boot a guest. VM images, guest networking and worker installation still need an explicit implementation and validation. A full 30-guest run is gated on one-guest boot and resource measurements.

## Account gate and cost envelope

Before a change set is executed, verify the current `us-east-1` Standard On-Demand vCPU quota, other running instances, `r7g.metal` or `m7g.16xlarge` availability in the chosen zone, current prices, and the selected VPC/subnet. The last account check in the preceding pilot found a 16-vCPU quota with 4 vCPUs already in use; if unchanged, one 64-vCPU host requires a quota of at least **68 vCPUs**. Do not stop or change the existing instances to make room. An approved quota increase and a confirmed model/runtime path are prerequisites for deployment.

Illustrative `us-east-1` on-demand costs for a four-hour run are below. They use public Linux rate listings of [$2.6112/hour for `m7g.16xlarge`](https://instances.usage.ai/aws/ec2/family/m7g) and [$3.4272/hour for `r7g.metal`](https://instances.usage.ai/aws/ec2/r7g.metal), a 400-GiB gp3 disk at [$0.08/GiB-month](https://docs.aws.amazon.com/prescriptive-guidance/latest/optimize-costs-microsoft-workloads/ebs-migrate-gp2-gp3.html), and one [public IPv4 address at $0.005/hour](https://aws.amazon.com/vpc/pricing/). [M7g instance capacity](https://aws.amazon.com/ec2/instance-types/m7g/) and [R7g instance capacity](https://aws.amazon.com/ec2/instance-types/r7g/) are published by AWS; confirm the actual rate in the account before launch. The totals exclude taxes, optional transfer, snapshots, extra EBS throughput and staff time.

| Host | Compute for 4 hours | Disk and IPv4 for 4 hours | Approximate total |
| --- | ---: | ---: | ---: |
| `m7g.16xlarge` | $10.44 | $0.20 | $10.64 |
| `r7g.metal` | $13.71 | $0.20 | $13.90 |

Stopping the host ends compute charges but leaves its EBS volume billed until stack deletion. Export measurements, delete the stack, and verify `DELETE_COMPLETE` and instance termination. A stopped 400-GiB gp3 disk would cost about $32 for a full month at the illustrative rate.

## Execution gates

1. Confirm quota, zone capacity, model revision and runtime compatibility without launching the large host. The official 80B model uses `Qwen3NextForCausalLM`; the existing Llama-only sharder is insufficient.
2. Validate the template locally and through CloudFormation; inspect a create change set. Start with a bounded full-model **single-process** reference and record load peak, prompt/tokens, latency and version hashes. An efficient loader may be needed to keep BF16 within 256 GiB; use the 512-GiB host when uncertain.
3. Implement and test architecture-aware model partitioning at a smaller scale before loading 30 shards. Compare generated tokens and intermediate tensors against the same checkpoint/quantization reference. Do not infer exact agreement across different quantizations.
4. Run the direct 30-worker lane with fixed benign coding prompts and repeated trials. Measure per-worker memory, total network bytes, median/tail latency and failures. Run the other models sequentially with the same prompts and methods, recording architecture-specific runtime differences.
5. Add the QEMU lanes only after the host preflight and one-guest test pass. Keep direct-container, generic-VM and Pi-board results separate.

**Current state:** the infrastructure template, candidate manifest and QEMU preflight are prepared for review. No large host or model has been provisioned, and no full-size runtime has passed a load test yet.
