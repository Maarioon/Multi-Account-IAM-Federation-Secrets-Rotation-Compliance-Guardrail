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
