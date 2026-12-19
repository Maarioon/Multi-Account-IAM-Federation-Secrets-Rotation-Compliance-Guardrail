# Multi-Account IAM Federation, Secrets Rotation & Compliance Guardrail Rollout

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

Tighten permissions and rotate credentials without breaking pipelines: usage-based least-privilege analysis, dual-user rotation and cross-account KMS checks.

![Architecture](docs/architecture.svg)

## Problem

Large organizations run hundreds of accounts, which makes static credentials, wildcard roles and unrotated secrets prime audit and breach targets. Tightening too fast breaks CI/CD; rotating without dual-user support causes outages.

## Architecture

- Identity comes from a central IdP through IAM Identity Center or OIDC federation with scoped roles; SCPs set the outer boundary.
- The **policy tightener** compares a role's policy with the actions seen in CloudTrail and proposes a narrower policy plus a list of still-used wildcards that must be migrated first.
- The **dual-user rotation** state machine alternates two database users so one is always valid while the other changes, and applications re-read the secret.
- A **KMS access checker** verifies a cross-account role has the key permissions it needs (decrypt/generate data key) in addition to S3/log access.

| Component | Role |
|---|---|
| `guardrail/tighten.py` | Usage-based least-privilege proposal with safe-removal report |
| `guardrail/rotation.py` | Alternating-user rotation state machine with version tracking |
| `guardrail/kms.py` | Cross-account KMS permission checker |
| `terraform/` | KMS key, secret, EventBridge rule for IAM changes, SNS alerting |

## Operational challenges and how this design handles them

| Challenge | Approach |
|---|---|
| Breaking pipelines when tightening | Proposal shows which unused actions can go and which wildcard grants are still exercised |
| Rotation outages | Dual-user scheme: the previous credential stays valid until the new one is confirmed |
| Cross-account KMS failures | Checker reports exactly which of Decrypt/GenerateDataKey is missing |

## Getting started

Full detail, with Windows and macOS/Linux commands, expected output and troubleshooting, is in the [step-by-step guide](docs/STEP-BY-STEP.md). The short version:

1. Install Git and Python 3.11+ (add Docker Desktop and Terraform if the guide's prerequisites list them).
2. Clone and enter the repo: `git clone https://github.com/Maarioon/Multi-Account-IAM-Federation-Secrets-Rotation-Compliance-Guardrail.git` then `cd` into it.
3. Create and activate a virtual environment: `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS/Linux).
4. Install and test:

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

5. Continue with *Build and understand it, step by step* in the guide to run the stack, deploy and adapt it.

## How to prove it works

- `pytest` covers the proposal logic, rotation sequence, and KMS gaps.
- `terraform validate`.

## Layout

Every tracked file and what it is for (the step-by-step guide explains each one in depth):

| Path | What it is |
|---|---|
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `guardrail/kms.py` | Check that a cross-account role can both reach the object and use the KMS key. |
| `guardrail/rotation.py` | Alternating-user secret rotation: the active user stays valid until the standby is verified. |
| `guardrail/tighten.py` | Propose a least-privilege policy from observed usage (e.g. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/main.tf` | Terraform configuration (7 resources, 1 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/test_core.py` | Unit tests (4 test functions) |

## License

MIT
