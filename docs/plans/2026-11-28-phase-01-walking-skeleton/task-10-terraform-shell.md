# Task 10: Terraform shell

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `build(infra): add the terraform shell` (squashed into pull request #3)

## Files

create `infra/terraform/terraform.tf`, `providers.tf`, `variables.tf`, `backend.tf`, `main.tf`, `modules/static_site/{main,variables,outputs}.tf`, `.terraform.lock.hcl`, and the root `.terraform-version`; modify `Makefile`, `ci.yml`, and `infra/terraform/README.md` (one line on how to bump the provider, see the last item). `.gitignore` already ignores `.terraform/`, `*.tfstate`* and `*.tfvars`; the lock file must not be ignored.

**What each file holds.** The shell has no resource, so `validate` has nothing to type-check except the wiring below. That wiring is what the task delivers.

- `terraform.tf`: the `terraform` block with `required_version = "1.17.2"` and `required_providers` for `hashicorp/aws` at `version = "6.74.0"`, both exact, like every other pin in this phase. The lock file holds the hashes.
- `providers.tf`: `provider "aws" { region = var.aws_region }` and nothing else: no profile, no keys, no `assume_role`.
- `variables.tf`: `variable "aws_region"` with `type = string`, a `description`, and **no default**. [ADR-0008](../../adr/0008-aws-static-publication-and-local-emulator.md) does not choose a region; phase 08 does. `validate` does not need a value.
- `backend.tf`: `backend "local" { path = "terraform.tfstate" }`. Phase 08 replaces it with a remote backend. No state exists before an apply, and `validate` runs with `-backend=false`.
- `modules/static_site/`: `variables.tf` with one input `name` (`string`, with `description`); `outputs.tf` with one output `name` returning `var.name`; `main.tf` holding only a `required_providers` entry for `hashicorp/aws` with `source` and no version (a module does not pin; the root does). The module has no resource. It is not completely empty on purpose: the input and the output are what make the call in `main.tf` something `validate` can check.
- `main.tf`: `module "static_site" { source = "./modules/static_site", name = "mercury-report" }`.
- Every variable and output has a `description`, and every variable a `type`, as HashiCorp's style guide asks.

## Steps

- [x] The files above. `terraform fmt -recursive` leaves them unchanged.
- [x] **One source for the Terraform version:** `.terraform-version`**.** It is the repository's convention (`.python-version`, `.node-version`), and task 11 names it in `CONTRIBUTING.md`. `required_version` repeats it, and `terraform validate` fails when the two disagree with the installed binary, so a drift cannot go unnoticed. CI reads the file: check the `setup-terraform` README; if the action has no version-file input, add a step before it that writes `cat .terraform-version` to `$GITHUB_OUTPUT` and pass that to `terraform_version`. Set `terraform_wrapper: false` so that command output stays plain.
- [x] **The lock file, for the two platforms that run this code.** `terraform init -backend=false`, then `terraform providers lock -platform=darwin_arm64 -platform=linux_amd64` (the laptop and the runner). Commit `.terraform.lock.hcl`. Add another platform only when a documented setup uses it.
- [x] `tf-validate`, with a `## comment`, from the repository root: `terraform -chdir=infra/terraform fmt -check -recursive`, then `terraform -chdir=infra/terraform init -backend=false -input=false -lockfile=readonly`, then `terraform -chdir=infra/terraform validate`. `-lockfile=readonly` is what makes "CI rejects the lock file" true. Without it, `init` on the runner quietly adds a missing platform hash and passes, and the committed lock file is never checked.
- [x] CI job `terraform`: checkout, `setup-terraform` as above, `make tf-validate`. No cloud credentials, no `id-token` permission, `contents: read` only.
- [x] `infra/terraform/README.md` _gains one line on bumping the provider: edit the version in_ `terraform.tf`_, run_ `terraform init -upgrade -backend=false`_, then_ `terraform providers lock` _for both platforms, and commit the lock file. The rest of that README is task 11._

## Verify

- `env -i PATH="$PATH" HOME="$HOME" make tf-validate` passes, with no `AWS_*` variable in the environment. R: PASSED
- After the run, `git status --short` shows no state file and no new untracked file (`.terraform/` is ignored). R: PASSED
- The lock check is real: change the provider version in `terraform.tf` without touching the lock file, and `make tf-validate` must fail at `init`. Restore. R: PASSED
- The first CI run is the only proof that the `linux_amd64` hash works. Do not call the task done before that run is green.
