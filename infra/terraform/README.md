# Terraform (static site)

The cloud definition for the static report on S3 and CloudFront and the GitHub OIDC role ([ADR-0008](../../docs/adr/0008-aws-static-publication-and-local-emulator.md)). Today this is a shell with no resources; phase 08 adds them. No `terraform apply` runs until the owner sets a spending ceiling and a budget alert.

## Layout

| Path                                           | Role                                                       |
| ---------------------------------------------- | ---------------------------------------------------------- |
| [`terraform.tf`](terraform.tf)                 | Exact Terraform and AWS provider pins                      |
| [`providers.tf`](providers.tf)                 | AWS provider; region from `aws_region`, no profile or keys |
| [`backend.tf`](backend.tf)                     | Local state at `terraform.tfstate` (phase 08 replaces it)  |
| [`main.tf`](main.tf)                           | Calls `modules/static_site` with `name = "mercury-report"` |
| [`modules/static_site/`](modules/static_site/) | Module contract only; no resource yet                      |
| [`.terraform.lock.hcl`](.terraform.lock.hcl)   | Provider hashes for `darwin_arm64` and `linux_amd64`       |

The binary version is [`.terraform-version`](../../.terraform-version) at the repository root. `aws_region` has no default.

## Commands

From the repository root:

```bash
make tf-validate
```

That is `fmt -check`, then `init -backend=false -input=false -lockfile=readonly`, then `validate`. It needs no AWS credentials and writes no state.

To bump the AWS provider, edit the version in `terraform.tf`, then from this directory run `terraform init -upgrade -backend=false`, then `terraform providers lock -platform=darwin_arm64 -platform=linux_amd64`, and commit the lock file.

## Security and operations

- Published resources wait on the spending ceiling; do not apply against a real account before that.
- State files and `.tfvars` are never committed.
- Validate does not need `AWS_*` variables.
