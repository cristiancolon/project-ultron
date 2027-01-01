# Pinned SmolLM2 benchmark

This phase uses the public [SmolLM2-135M](https://huggingface.co/HuggingFaceTB/SmolLM2-135M) model at a fixed revision. [The manifest](model-manifest.json) pins SHA-256 hashes for the weights, configuration and tokenizer. `fetch-model.py` verifies every file before use. The cache is excluded from Git and Docker build context; workers receive it as a read-only local mount and have no external network access.

Thirty transformer layers are split across four workers (7, 8, 7, 8 layers). The controller holds the token embedding, final normalization and output head. The model runs in float32 with eager attention and full-sequence recomputation, using greedy decoding. Both paths use identical weights, prompts and decoding. The controller compares generated tokens and every step's logits; it times both paths and counts HTTP request and response body bytes. Each worker reports its loaded layer range, architecture, resident memory, cgroup memory peak, and enforced CPU and memory limits.

This is a **small, benign model benchmark**, not the paper's 80B model or Raspberry Pi emulation. The model file is shared on disk, although workers load only their assigned layer weights into memory. All four workers on one EC2 host share a failure domain. This phase does not test failure recovery, network impairments, exploitation or propagation.

## Run on the AWS ARM pilot host

From the repository root, run `bash infra/aws/run-llm.sh` through Systems Manager. It downloads and checksum-verifies the public model, installs pinned Compose and Buildx plugins, builds the ARM image, runs two fixed prompts for five measured repeats each, and saves `bench/results/aws-llm.json`. Export the JSON before deleting the stack. No model files or credentials belong in the CloudFormation template.

The run must report `all_tokens_match: true`, maximum absolute logit error at most `1e-3`, and `worker_limits_observed: true`. The timings describe this exact EC2 configuration. The local host check already verified token and logit agreement, but it had no per-worker cgroup enforcement; the AWS run is the resource gate.

The first [AWS small-model result](../reports/Akvan%20AWS%20small-model%20benchmark%20result.md) passed those gates. See its raw JSON for all trials and worker measurements.
