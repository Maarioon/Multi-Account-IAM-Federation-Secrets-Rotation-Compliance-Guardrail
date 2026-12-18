# Multi-Account IAM Federation, Secrets Rotation & Compliance Guardrail Rollout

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

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

## How to prove it works

- `pytest` covers the proposal logic, rotation sequence, and KMS gaps.
- `terraform validate`.

## Layout

```
src dirs   guardrail
terraform/  infrastructure
tests/      unit tests
```

## License

MIT
