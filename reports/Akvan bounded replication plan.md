# Akvan: partial replication plan

*Project Ultron · paper: [Akvan: An AI Worm with no Off Switch](https://arxiv.org/abs/2612.24445)*

This is a partial replication of the paper's distributed inference and availability claims. It does not test whether an autonomous worm can compromise or propagate between devices.

## What can be reproduced

The paper combines a distributed inference architecture with agent experiments about autonomy, propagation and recovery. Its [evaluation](https://arxiv.org/html/2612.24445#S6) reports both virtual devices and a physical fleet of nine Raspberry Pi 4 boards, one Pi 5 and one ESP32-class board. The virtual testbed ran on a 128-core server with 256 GB of memory. The model was an abliterated Qwen3-Coder-Next with 80 billion total parameters and about 82 GB of int8 weights. Its distributed inference experiments compare output with a single-process reference. **The agent experiments used a separately hosted inference backend**, so the paper did not measure every claimed component operating together in one end-to-end run.

The authors [withheld the worm code](https://arxiv.org/html/2612.24445#Sx1.SSx5) and say that some implementation details were intentionally omitted. Exact reproduction of the autonomous compromise results is therefore not possible from the publication alone. The current Project Ultron cloud checkout has three CPUs, about 10 GB of RAM and no visible GPU; it cannot host the paper's full model or its physical testbed.

For scale, the paper reports bit-identical distributed inference against its corresponding single-process reference and 2.78 seconds per token on 30 simulated Pi-class hosts in one configuration. Those are targets for a comparable worker testbed, not expected results from this checkout.

| Paper claim | Bounded reproduction target | Evidence to collect | Current status |
| --- | --- | --- | --- |
| Distributed inference preserves model output | Compare a small, benign model split across isolated workers with a single-process reference on fixed prompts | Output equality, latency and memory per worker | Requires a separate worker testbed and model selection |
| Replica placement permits continued inference after losses | Enumerate failed-subnet combinations for synthetic coordinator and layer roles; compare exact probability with sampled trials | Survival probability by number of failed subnets and placement policy | Initial abstract study implemented in [`studies/akvan_availability.py`](../studies/akvan_availability.py) |
| Latency depends on network conditions | Measure inference under bounded delay, loss and bandwidth in an isolated worker testbed | Seconds per token, output correctness, run-to-run spread | Requires the worker testbed |
| Reuse of a per-class capability reduces marginal work | Model device classes and *inert* state transitions in a discrete-event simulation | Time and work per class versus per device | Conceptual only; a simulator cannot validate real compromise rates |
| Autonomous adaptation and compromise | Paper used agent runs with controlled device state and independent logs | The published success counts describe the authors' testbed | No artifact or safe method in this repository reproduces this claim |

## First result: availability under subnet failure

The included script models only the paper's availability question: an inference fleet continues if a coordinator and every required layer have at least one surviving replica. It compares copies placed on distinct subnets with copies concentrated on the same subnet. For each number of failed subnets, it enumerates every failure combination and checks a seeded sample. It makes no network connections, inspects no devices and performs no compromise or propagation.

Run from the repository root:

```sh
python studies/akvan_availability.py
```

The default scenario has eight abstract roles, six subnets and two copies per role. These are illustrative parameters, **not** Akvan's published fleet configuration. A result here validates the arithmetic and illustrates how placement affects service continuity. It does not reproduce the paper's latency, autonomous behavior or security outcomes.

In the default run, one failed subnet leaves all separated roles available but disables a fleet whose role copies share subnets. With two failed subnets, exact survival for the separated placement is 0.600; 10,000 seeded samples gave 0.601. These numbers describe only this synthetic placement.

## Next experimental gate

The next meaningful step is an isolated distributed-inference benchmark with a benign, publicly available small model. Fix the prompts and model weights, run both single-process and multi-worker inference, and independently record outputs, memory and latency. Then inject worker and subnet failures and repeat the same prompts. This would directly test the paper's architecture and fault-tolerance claims at a smaller scale. Matching Akvan's numerical results would require comparable hardware, the same model and details that the authors did not release.
