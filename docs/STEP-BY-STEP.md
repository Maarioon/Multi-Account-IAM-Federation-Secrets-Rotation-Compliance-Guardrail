# Multi-Account IAM Federation, Secrets Rotation & Compliance Guardrail Rollout: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

Tighten permissions and rotate credentials without breaking pipelines: usage-based least-privilege analysis, dual-user rotation and cross-account KMS checks.

**The problem it solves.** Large organizations run hundreds of accounts, which makes static credentials, wildcard roles and unrotated secrets prime audit and breach targets. Tightening too fast breaks CI/CD; rotating without dual-user support causes outages.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2 |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** The unit tests pass (4 tests on the last run). `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/Multi-Account-IAM-Federation-Secrets-Rotation-Compliance-Guardrail.git
cd Multi-Account-IAM-Federation-Secrets-Rotation-Compliance-Guardrail
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `guardrail/__init__.py` | Package marker |
| `guardrail/kms.py` | Check that a cross-account role can both reach the object and use the KMS key. |
| `guardrail/rotation.py` | Alternating-user secret rotation: the active user stays valid until the standby is verified. |
| `guardrail/tighten.py` | Propose a least-privilege policy from observed usage (e.g. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/main.tf` | Terraform configuration (7 resources, 1 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/__init__.py` | Package marker |
| `tests/test_core.py` | Unit tests (4 test functions) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install -r requirements-dev.txt
```
`requirements-dev.txt` lists exactly what is needed:

```text
pytest>=8
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
4 passed, 1 warning in 0.07s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. Identity comes from a central IdP through IAM Identity Center or OIDC federation with...

**What and why.** Identity comes from a central IdP through IAM Identity Center or OIDC federation with scoped roles; SCPs set the outer boundary.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 2. The policy tightener compares a role's policy with the actions seen in CloudTrail and...

**What and why.** The **policy tightener** compares a role's policy with the actions seen in CloudTrail and proposes a narrower policy plus a list of still-used wildcards that must be migrated first.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 3. The dual-user rotation state machine alternates two database users so one is always...

**What and why.** The **dual-user rotation** state machine alternates two database users so one is always valid while the other changes, and applications re-read the secret.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_secretsmanager_secret` | `db` | Secret container in AWS Secrets Manager |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 3.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 4. A KMS access checker verifies a cross-account role has the key permissions it needs...

**What and why.** A **KMS access checker** verifies a cross-account role has the key permissions it needs (decrypt/generate data key) in addition to S3/log access.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_kms_key` | `secrets` | Customer-managed encryption key (rotation on) used to encrypt data at rest |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 4.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 5. Supporting files that wire the pieces together

**What and why.** Supporting files that wire the pieces together

**Files for this step:** `guardrail/kms.py`, `guardrail/rotation.py`, `guardrail/tighten.py`

`guardrail/kms.py` explained: Check that a cross-account role can both reach the object and use the KMS key.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `missing_kms_actions` | def | `(role_arn: str, key_policy: dict, role_actions: set[str], need: set[str] | None=None) -> list[str]` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `missing_kms_actions` (line 7)
  - **Takes** `role_arn` (`str`), `key_policy` (`dict`), `role_actions` (`set[str]`), `need` (`set[str] | None`)
  - **Decides on** `st.get('Effect') != 'Allow'`; `role_arn in pr or any((p.endswith(':root') and role_arn.split(':')[4] == p.split`
  - **Calls** `any`
  - **Returns** `sorted((a for a in need if a not in granted_by_key or a not in role_ac`

<details>
<summary><code>guardrail/kms.py</code> (19 lines) &mdash; click to read the full file</summary>

```python
"""Check that a cross-account role can both reach the object and use the KMS key."""
from __future__ import annotations

REQUIRED = {"kms:Decrypt", "kms:GenerateDataKey"}


def missing_kms_actions(role_arn: str, key_policy: dict, role_actions: set[str], need: set[str] | None = None) -> list[str]:
    need = need or REQUIRED
    granted_by_key = set()
    for st in key_policy.get("Statement", []):
        if st.get("Effect") != "Allow":
            continue
        pr = st.get("Principal", {}).get("AWS", [])
        pr = [pr] if isinstance(pr, str) else pr
        if role_arn in pr or any(p.endswith(":root") and role_arn.split(":")[4] == p.split(":")[4] for p in pr):
            acts = st.get("Action", [])
            granted_by_key |= set([acts] if isinstance(acts, str) else acts)
    # cross-account use needs BOTH the key policy and the role's own IAM policy to allow the action
    return sorted(a for a in need if a not in granted_by_key or a not in role_actions)
```

</details>

`guardrail/rotation.py` explained: Alternating-user secret rotation: the active user stays valid until the standby is verified.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `DualUserSecret` | class | `` | Methods: `rotate`, `credential` |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `DualUserSecret.__init__` (line 6)
  - **Updates state** `self.users`, `self.active`, `self.generation`
- `DualUserSecret.rotate` (line 11)
  - **Takes** `verify`
  - **Decides on** `not verify(standby, new_pw)`
  - **Calls** `verify`
  - **Updates state** `self.generation`, `self.active`
  - **Returns** `self.active`; `'failed'`
- `DualUserSecret.credential` (line 24)
  - **Returns** `(self.active, self.users[self.active]['password'])`

<details>
<summary><code>guardrail/rotation.py</code> (25 lines) &mdash; click to read the full file</summary>

```python
"""Alternating-user secret rotation: the active user stays valid until the standby is verified."""
from __future__ import annotations


class DualUserSecret:
    def __init__(self):
        self.users = {"A": {"password": "pw-A-0", "valid": True}, "B": {"password": "pw-B-0", "valid": True}}
        self.active = "A"
        self.generation = 0

    def rotate(self, verify) -> str:
        standby = "B" if self.active == "A" else "A"
        self.generation += 1
        new_pw = f"pw-{standby}-{self.generation}"
        previous = self.users[standby]["password"]
        self.users[standby]["password"] = new_pw          # step 1: change the standby user only
        if not verify(standby, new_pw):                   # step 2: prove the new credential works
            self.users[standby]["password"] = previous    # roll back; the active user was never touched
            self.generation -= 1
            return "failed"
        self.active = standby                              # step 3: flip; old active remains valid for in-flight clients
        return self.active

    def credential(self) -> tuple[str, str]:
        return self.active, self.users[self.active]["password"]
```

</details>

`guardrail/tighten.py` explained: Propose a least-privilege policy from observed usage (e.g. CloudTrail events).

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `_list` | def | `(x)` | see source |
| `propose` | def | `(policy: dict, used_actions: set[str]) -> dict` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `_list` (line 7)
  - **Takes** `x`
  - **Returns** `x if isinstance(x, list) else [x]`
- `propose` (line 11)
  - **Takes** `policy` (`dict`), `used_actions` (`set[str]`)
  - **Decides on** `st.get('Effect') == 'Allow'`; `'*' in g`; `hits`; `g in used_actions`
  - **Calls** `_list`, `fnmatch`
  - **Returns** `{'proposed': new_policy, 'removable': sorted(set(removable)), 'wildcar`

<details>
<summary><code>guardrail/tighten.py</code> (30 lines) &mdash; click to read the full file</summary>

```python
"""Propose a least-privilege policy from observed usage (e.g. CloudTrail events)."""
from __future__ import annotations

import fnmatch


def _list(x):
    return x if isinstance(x, list) else [x]


def propose(policy: dict, used_actions: set[str]) -> dict:
    granted = []
    for st in policy.get("Statement", []):
        if st.get("Effect") == "Allow":
            granted += _list(st.get("Action", []))
    kept, removable, wildcards_in_use = [], [], []
    for g in granted:
        hits = sorted(a for a in used_actions if fnmatch.fnmatch(a, g))
        if "*" in g:
            if hits:
                wildcards_in_use.append({"grant": g, "replace_with": hits})
                kept += hits
            else:
                removable.append(g)
        elif g in used_actions:
            kept.append(g)
        else:
            removable.append(g)
    new_policy = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": sorted(set(kept)), "Resource": "*"}]} if kept else None
    return {"proposed": new_policy, "removable": sorted(set(removable)), "wildcards_in_use": wildcards_in_use}
```

</details>

**Checkpoint 5.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `main.tf`, `versions.tf`. Providers: aws.

**Variables you can set**

| Variable | Type | Default | Meaning |
|---|---|---|---|
| `alert_email` | `string` | `"security@example.com"` | see the file |

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_kms_key` | `secrets` | Customer-managed encryption key (rotation on) used to encrypt data at rest |
| `aws_secretsmanager_secret` | `db` | Secret container in AWS Secrets Manager |
| `aws_sns_topic` | `security` | SNS topic for fan-out notifications |
| `aws_sns_topic_subscription` | `email` | Subscription that delivers a topic's messages |
| `aws_cloudwatch_event_rule` | `iam_changes` | EventBridge rule that matches events or runs on a schedule |
| `aws_cloudwatch_event_target` | `alert` | Target (queue, function, bus) an EventBridge rule delivers to |
| `aws_sns_topic_policy` | `security` | Supporting resource; see the file |

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
alert_email = "security@example.com"
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/main.tf</code> (62 lines) &mdash; click to read the full file</summary>

```hcl
provider "aws" {
  region = "us-east-1"
}

data "aws_caller_identity" "me" {}

variable "alert_email" {
  type    = string
  default = "security@example.com"
}

resource "aws_kms_key" "secrets" {
  description         = "secrets encryption"
  enable_key_rotation = true
}

resource "aws_secretsmanager_secret" "db" {
  name       = "app/db"
  kms_key_id = aws_kms_key.secrets.arn
}

resource "aws_sns_topic" "security" {
  name = "iam-change-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.security.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_event_rule" "iam_changes" {
  name = "iam-policy-changes"
  event_pattern = jsonencode({
    source        = ["aws.iam"]
    "detail-type" = ["AWS API Call via CloudTrail"]
    detail = {
      eventName = ["PutRolePolicy", "AttachRolePolicy", "CreateAccessKey", "PutUserPolicy"]
    }
  })
}

resource "aws_cloudwatch_event_target" "alert" {
  rule = aws_cloudwatch_event_rule.iam_changes.name
  arn  = aws_sns_topic.security.arn
}

data "aws_iam_policy_document" "topic" {
  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.security.arn]
    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
  }
}

resource "aws_sns_topic_policy" "security" {
  arn    = aws_sns_topic.security.arn
  policy = data.aws_iam_policy_document.topic.json
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (9 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_core.py` | `test_tighten_reports_removals_and_wildcards_in_use` | Tighten reports removals and wildcards in use. |
| `tests/test_core.py` | `test_nothing_used_means_nothing_proposed` | Nothing used means nothing proposed. |
| `tests/test_core.py` | `test_rotation_alternates_and_rolls_back_on_failure` | Rotation alternates and rolls back on failure. |
| `tests/test_core.py` | `test_kms_gaps_reported` | Kms gaps reported. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

**Further checks suggested by the project:**

- `pytest` covers the proposal logic, rotation sequence, and KMS gaps.
- `terraform validate`.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (28 lines) &mdash; click to read the full file</summary>

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python -m pytest -q

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: 1.9.8 }
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false -input=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

### Design decisions you should understand before changing anything

| Challenge | Approach |
|---|---|
| Breaking pipelines when tightening | Proposal shows which unused actions can go and which wildcard grants are still exercised |
| Rotation outages | Dual-user scheme: the previous credential stays valid until the new one is confirmed |
| Cross-account KMS failures | Checker reports exactly which of Decrypt/GenerateDataKey is missing |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

