# AWS setup: first ARM container bench

This is a reviewable CloudFormation starting point for the [benign inference smoke test](../../bench/README.md). The stack creates one Amazon Linux 2023 ARM64 EC2 host, a 50-GiB encrypted gp3 root volume, an instance role for Systems Manager, and a security group with no inbound rules. It uses an existing public subnet and assigns a public IP for outbound package and image downloads. It does not create a VPC, NAT gateway, or other network infrastructure. The instance is scheduled to stop itself after two hours; the EBS volume continues to incur charges until the stack is deleted.

## Prerequisites

- AWS account access to CloudFormation, EC2, IAM and Systems Manager; a region with `m7g.2xlarge` capacity. The example region is `us-east-1`.
- An existing VPC and **public subnet** with an internet-gateway route. The instance has a public IP for outbound setup traffic but no inbound security-group rules or SSH access.
- Docker Compose plugin on the host. The stack installs Docker Engine but leaves the Compose plugin as an explicit setup check; use [Docker's official Linux installation instructions](https://docs.docker.com/compose/install/linux/) if it is absent.
- A way to provide this repository to the host without embedding credentials in the template. If it is private, transfer a reviewed source archive through an approved channel instead of putting a token in user data.

## Review, then deploy

Replace the placeholder IDs with the VPC and subnet chosen for the benchmark. Creating the stack begins EC2 and EBS charges. The default host is an `m7g.2xlarge` (8 vCPUs, 32 GiB); it is a four-worker pilot, not the paper's full fleet.

```sh
aws cloudformation deploy \
  --region us-east-1 \
  --stack-name project-ultron-bench \
  --template-file infra/aws/stack.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides VpcId=vpc-REPLACE SubnetId=subnet-REPLACE
```

Read the `InstanceId` stack output and connect with Systems Manager Session Manager. Put the reviewed repository on the host, then run `bash infra/aws/run-smoke.sh`. The script installs pinned, checksum-verified Compose and Buildx plugins, runs the four-worker smoke test, prints its summary and saves the JSON result under `bench/results/`. **Require `worker_limits_observed: true` before interpreting memory or CPU measurements.** The local Codex workspace did not pass this resource-limit check, despite passing the output comparison.

For the next phase, run the [pinned small-model benchmark](../../bench/llm-benchmark.md) with `bash infra/aws/run-llm.sh` and export `bench/results/aws-llm.json`. The first [AWS result](../../reports/Akvan%20AWS%20small-model%20benchmark%20result.md) records output agreement, latency, traffic and worker limits.

This first stack has one EC2 failure domain. Worker-container failures can be studied here; independent VM failures require a later multi-instance stack. It does not include the paper's model, QEMU, network impairments or a full benchmark campaign.

When finished, stop or delete the stack to control cost. Deleting it removes the instance and its root volume, so export any results you intend to retain first:

```sh
aws cloudformation delete-stack --region us-east-1 --stack-name project-ultron-bench
```

[AWS documents Docker installation on Amazon Linux 2023](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html). The [CloudFormation template](stack.yaml) is intentionally narrow so the first cloud run can validate architecture, output equality and resource enforcement before scaling.
