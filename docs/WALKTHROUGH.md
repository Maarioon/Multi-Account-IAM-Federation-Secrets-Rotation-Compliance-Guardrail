# Hands-on walkthrough: three guardrails for cross-account access, secret rotation and least privilege

Three recurring cloud-security problems, each solved with a small tested module:

1. **"Why can my other-account role not decrypt this?"** Cross-account KMS needs both sides to agree (`guardrail/kms.py`).
2. **"How do I rotate a database password without a single failed login?"** Use two database users and flip between them (`guardrail/rotation.py`).
3. **"What permissions can I safely remove?"** Compare what a policy grants with what was actually used (`guardrail/tighten.py`).

Plus a Terraform foundation that alerts the security team whenever IAM policies or access keys change.

Time: about 90 minutes. Python 3.11+ locally; Terraform 1.6+ and a lab AWS account for the cloud part.

---

## Step 1. Tests

```powershell
git clone https://github.com/Maarioon/Multi-Account-IAM-Federation-Secrets-Rotation-Compliance-Guardrail.git
cd Multi-Account-IAM-Federation-Secrets-Rotation-Compliance-Guardrail
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```

## Step 2. Cross-account KMS: both policies must allow (`guardrail/kms.py`)

To use a KMS key from another account, the **key policy** (in the key's account) and the caller's **IAM policy** (in the caller's account) must both allow each action. `missing_kms_actions(role_arn, key_policy, role_actions, need)` returns the actions that are missing on **either** side (default needed set: `kms:Decrypt`, `kms:GenerateDataKey`). It also understands that a key policy granting an account `:root` covers roles of that account. Real runs for role `arn:aws:iam::222222222222:role/app`:

```text
key policy allows only Decrypt (to the account root); role allows both  -> ['kms:GenerateDataKey']
key policy grants both to the role; role allows both                    -> []
key policy grants both; role's IAM policy has only Decrypt              -> ['kms:GenerateDataKey']
```

Use it as a pre-deployment check: write the missing actions in the pull request instead of discovering them as a 3 a.m. `AccessDenied`. (Simplification: it considers only `Allow` statements; it ignores `Deny`, conditions and grants.)

## Step 3. Zero-failure secret rotation (`guardrail/rotation.py`)

Changing a database password in place has a gap: between changing it and updating every application, logins fail. The **alternating users** strategy avoids that with two users, `A` and `B`; applications always use the **active** one:

1. Change the password of the **standby** user only (the active user is untouched).
2. **Verify** the new credential really works (a real login test).
3. Only then flip `active` to the standby. The old active user remains valid, so in-flight connections and cached credentials keep working until the next rotation.

If verification fails, the standby's old password is restored and the generation counter rolls back, so a failed rotation changes nothing the applications can see. Real run:

```text
start                         -> active A, password pw-A-0
rotate(verify ok)             -> 'B'   credential now ('B', 'pw-B-1')
rotate(verify ok)             -> 'A'   credential now ('A', 'pw-A-2')
rotate(verify FAILS)          -> 'failed'; active still ('A', 'pw-A-2'); generation back to 2;
                                 B's password restored to pw-B-1
```

AWS Secrets Manager implements exactly this with its "alternating users" rotation template (see the `aws-secrets-rotation` project in this series for the single-user variant and a Lambda).

## Step 4. Tighten policies from evidence (`guardrail/tighten.py`)

`propose(policy, used_actions)` takes an IAM policy and the set of actions actually seen (from CloudTrail or IAM Access Analyzer's generated policies) and returns:

- `proposed`: a policy with only the used actions (wildcards expanded to the real actions),
- `removable`: grants never used,
- `wildcards_in_use`: wildcard grants to replace, with what to replace them with.

Real run, policy `s3:*`, `ec2:DescribeInstances`, `iam:PassRole`; observed use: `s3:GetObject`, `s3:PutObject`, `ec2:DescribeInstances`:

```text
proposed actions   -> ['ec2:DescribeInstances', 's3:GetObject', 's3:PutObject']
removable          -> ['iam:PassRole']
wildcards_in_use   -> [{'grant': 's3:*', 'replace_with': ['s3:GetObject', 's3:PutObject']}]
```

Caution: "not used in the observation window" is not "never needed". A disaster-recovery action may only run once a year. Treat the proposal as a **review list**, check the window length (90 days or more), and keep break-glass permissions separately. The proposal keeps `Resource: *`; scoping resources is a second step.

## Step 5. The infrastructure (`terraform/main.tf`)

| Resource | Purpose |
|---|---|
| `aws_kms_key.secrets` (rotation on) + `aws_secretsmanager_secret.db` | Secret `app/db` encrypted with a customer-managed key |
| `aws_sns_topic.security` + email subscription | Security alerts (`alert_email` default `security@example.com` is a placeholder: set yours and confirm) |
| `aws_cloudwatch_event_rule.iam_changes` | Matches CloudTrail IAM calls: `PutRolePolicy`, `AttachRolePolicy`, `CreateAccessKey`, `PutUserPolicy` |
| `aws_cloudwatch_event_target.alert` + topic policy | Sends those events to the SNS topic (EventBridge needs permission to publish) |

Requirement: CloudTrail must be recording management events in the region for these EventBridge rules to fire (a default trail does). IAM is global, and its events appear in `us-east-1`, which is where this rule lives.

```powershell
aws sso login
cd terraform
terraform init
terraform validate
terraform plan -var alert_email=you@yourdomain.com -out tfplan
terraform apply tfplan
```

Test: create and delete a throwaway access key (`aws iam create-access-key --user-name <test user>`); an email should arrive within a minute or two.

## Exercises

1. Make `missing_kms_actions` honour `Deny` statements and grants.
2. Add a 90-day `DualUserSecret` expiry: rotate when `generation` is older than N days.
3. Turn `propose` output into a real IAM policy file and test it with `aws iam simulate-principal-policy`.
4. Add more event names (`CreateUser`, `PutUserPermissionsBoundary`) to the rule.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `AccessDenied` using the key from another account | One side missing | Run `missing_kms_actions`; fix the key policy and the role policy |
| No alert email | Subscription unconfirmed, or no CloudTrail | Confirm the email; enable CloudTrail |
| Rotation returns `failed` | Verification login failed | Check the verify callback, DB connectivity and the standby user's grants |

## Clean up

`terraform destroy` (the KMS key is scheduled for deletion; the secret has a recovery window).
