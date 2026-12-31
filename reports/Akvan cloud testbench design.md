# Akvan: cloud testbench design

*Partial replication of the distributed-inference and resilience measurements in [Akvan, Section VI](https://arxiv.org/html/2612.24445#S6). This bench uses a benign model and authorized, isolated compute. It does not test compromise or propagation.*

## What the paper's virtual devices represent

Section VI-A describes one QEMU/KVM VM with 64 virtual CPUs and 256 GB of memory on a 128-core server. Each simulated device was a container with a memory constraint leaving 3.5 GB for the model. The paper also used a separate physical fleet (nine Pi 4s, one Pi 5, one ESP32-class board). It does not specify Pi 4 CPU or peripheral emulation for the containers. Reproducing the container setup would reproduce its memory-budget experiment, not establish Pi-equivalent runtime.

## Research questions and evidence

| Question | Measurement | Claim the result can support |
| --- | --- | --- |
| Does partitioning alter the model output? | Fixed prompts, weights, precision, decoding and reference outputs; compare tokens and intermediate tensors under a stated numerical tolerance | Correctness of the implemented distributed computation |
| Does each worker fit a Pi-class memory budget? | Peak resident memory and model allocation inside each 3.5-GB cap, plus OOM events | Per-worker memory feasibility for this model and software |
| How much does distributing work cost? | Median and tail seconds/token, bytes transferred/token, CPU and memory utilization, run-to-run spread | Performance of this specified cloud configuration |
| Does redundancy preserve inference? | Successful completions and recovery time after a worker or VM disappears, with replicas already provisioned | Tolerance to the tested failure modes and replica placement |
| How sensitive is inference to the network? | Correctness and latency at measured delay, loss and bandwidth settings | Sensitivity to the tested network impairments |

None of these measurements proves that the software would attain the same speed on physical Raspberry Pis. That claim needs calibration against physical Pi measurements of the same workload.

## Three complementary lanes

1. **Paper-comparable container lane.** On one sufficiently large AWS or GCP VM, run one isolated container per worker with a measured 3.5-GB model memory budget. Set explicit CPU quotas and affinity, but report them as *our* controls because the paper only specifies the simulated workers' memory constraint. This lane makes comparison with the paper's virtual testbed most direct. A host failure affects every worker, so process loss here is not a test of independent device failure.
2. **ARM guest compatibility lane.** Boot AArch64 Linux guests under QEMU and run the same benign inference worker. First verify whether the selected QEMU version actually supports the required Pi 4 board and devices. If it does not, label the guests "generic ARM VMs," not "emulated Raspberry Pis." On an x86 cloud host, ARM system emulation typically uses software translation, so its wall-clock timings are not Pi 4 performance estimates. Use this lane for architecture and software compatibility.
3. **Native ARM performance and failure lane.** Run separate workers on AWS Graviton or GCP Tau T2A ARM64 VMs in a private network. Limit each worker's model memory to 3.5 GB, document vCPU allocation, and place replicas on different VMs. Native ARM avoids cross-ISA emulation overhead but has different cores, cache, memory and storage from a Pi 4. Use VM termination to test independent worker loss, and report cloud performance as a proxy rather than Pi performance.

The first deployment can use four to eight workers and a small, publicly available model that fits the aggregate memory budget. Expand only after correctness and calibration pass. The reference run uses identical weights, precision and deterministic decoding on a single process with enough memory. Record its hardware separately; raw latency comparisons are meaningful only with the hardware difference stated.

On **AWS**, the container and QEMU lanes can use a suitably sized x86 EC2 host, while separate Graviton EC2 instances provide the native ARM lane. On **GCP**, the analogous choices are an x86 Compute Engine host and separate Tau T2A ARM instances. Keep workers on private networking and collect measurements on a separate controller. Size the container host for at least `worker count × 3.5 GB` of worker memory **plus** the guest OS, runtime, controller and measurement headroom; eight capped workers alone account for 28 GB. Reserve the single-process reference on a separate, documented host when it cannot fit alongside them. Instance family and region are experimental factors to record, not assumed Pi equivalents.

## Fidelity checks before model measurements

| Dimension | Set or observe | Validation and limitation |
| --- | --- | --- |
| ISA and OS | Record guest/host architecture, kernel, runtime and library versions | An AArch64 guest checks software compatibility; it does not reproduce Pi microarchitecture |
| CPU | Record visible cores, quotas, affinity, throttling and steal time | Benchmark the model's matrix operations; equal vCPU counts do not imply equal Pi throughput |
| Memory | Enforce and log the 3.5-GB model budget; capture peak RSS and OOM events | Check actual allocation, not only the configured limit; cloud memory bandwidth and cache differ |
| Storage | Fix image and model-load path; measure read throughput and startup time | Cloud disks do not reproduce a Pi's SD card unless separately calibrated |
| Network | Measure achieved latency, throughput and loss before and during each run | Private VPC links and injected impairments approximate only the specified network conditions |
| Failure domain | Record whether workers share a host, VM, zone or subnet | A container kill cannot stand in for physical device or subnet loss |

Published Pi benchmarks or the paper's physical-device timings can provide limited external anchors. If a matching reference measurement is unavailable, mark Pi runtime fidelity **unvalidated**. Do not tune an arbitrary CPU quota until a cloud result resembles a Pi number and call that equivalence.

## Experiment protocol

1. Freeze a manifest: cloud provider, VM types and regions, guest images, container image digests, model and tokenizer hashes, precision, worker count, role placement, memory/CPU limits, prompt set and decoding settings.
2. Run a single-process reference and the distributed configuration on the same fixed prompts. Preserve raw outputs and tensor comparisons. Explain any non-bit-identical result with the numerical tolerance and runtime difference used.
3. Warm up each configuration, then repeat measured runs at least ten times in randomized condition order. Report median, spread and confidence intervals; keep failed and timed-out runs in the denominator.
4. Apply one network impairment at a time, then selected combinations. Include a clean network and the paper's published delay/loss/bandwidth range as labeled comparison points, verifying the *achieved* conditions independently.
5. With replicas pre-positioned, remove one worker process, one worker VM, then a defined group of VMs. Record whether inference completes, output agreement, and recovery time. Reset to the same initial state between trials.
6. Save machine-readable results, logs and a cost summary. Halt the testbed when the planned run matrix finishes.

## Interpretation gate

Passing the first lane would support a reproduction of **container-constrained memory and distributed-inference behavior** for our benign model. Passing the ARM guest lane would add **software compatibility evidence**. Passing the native ARM lane would add **cloud ARM performance and independent-failure evidence**. Without matched physical Pi measurements, none is a validated full-Pi performance emulation. Different model weights and unavailable implementation details also prevent numerical replication of Akvan's 80B-model results.

The next implementation task is a minimal single-process and distributed inference harness with a fixed, benign model and results manifest. Build the container lane first, then add the ARM lanes after the measurement protocol is working.
