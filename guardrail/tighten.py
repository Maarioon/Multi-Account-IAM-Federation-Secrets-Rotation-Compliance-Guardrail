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
