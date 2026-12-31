# AWS setup: first ARM container bench

This is a reviewable CloudFormation starting point for the [benign inference smoke test](../../bench/README.md). **No AWS resources have been created by this repository change.** The stack creates one Amazon Linux 2023 ARM64 EC2 host, a 100-GiB encrypted gp3 root volume, an instance role for Systems Manager, and a security group with no inbound rules. It does not create a VPC, NAT gateway, or other network infrastructure.

## Prerequisites

- AWS account access to CloudFormation, EC2, IAM and Systems Manager; a region with `m7g.4xlarge` capacity. The example region is `us-east-1`.
- An existing VPC and **private subnet** with outbound access to Amazon Linux packages, Docker Hub, GitHub and Systems Manager, through NAT or suitable endpoints. The instance has no public IP and no inbound SSH rule.
- Docker Compose plugin on the host. The stack installs Docker Engine but leaves the Compose plugin as an explicit setup check; use [Docker's official Linux installation instructions](https://docs.docker.com/compose/install/linux/) if it is absent.
- A way to provide this repository to the host without embedding credentials in the template. If it is private, transfer a reviewed source archive through an approved channel instead of putting a token in user data.

## Review, then deploy

Replace the placeholder IDs with the VPC and subnet chosen for the benchmark. Creating the stack begins EC2 and EBS charges.

```sh
aws cloudformation deploy \
  --region us-east-1 \
  --stack-name project-ultron-bench \
  --template-file infra/aws/stack.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides VpcId=vpc-REPLACE SubnetId=subnet-REPLACE
```

Read the `InstanceId` stack output and connect with Systems Manager Session Manager. On the host, verify `uname -m` is `aarch64`, `docker version` succeeds and `docker compose version` succeeds. Install the Compose plugin if needed, then put the reviewed repository on the host. Run the commands in `bench/README.md` and inspect the JSON result. **Require `worker_limits_observed: true` before interpreting memory or CPU measurements.** The local Codex workspace did not pass this resource-limit check, despite passing the output comparison.

This first stack has one EC2 failure domain. Worker-container failures can be studied here; independent VM failures require a later multi-instance stack. It does not include the paper's model, QEMU, network impairments or a full benchmark campaign.

When finished, stop or delete the stack to control cost. Deleting it removes the instance and its root volume, so export any results you intend to retain first:

```sh
aws cloudformation delete-stack --region us-east-1 --stack-name project-ultron-bench
```

[AWS documents Docker installation on Amazon Linux 2023](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html). The [CloudFormation template](stack.yaml) is intentionally narrow so the first cloud run can validate architecture, output equality and resource enforcement before scaling.
