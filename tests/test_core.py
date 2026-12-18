from guardrail.kms import missing_kms_actions
from guardrail.rotation import DualUserSecret
from guardrail.tighten import propose

POLICY = {"Statement": [{"Effect": "Allow", "Action": ["s3:*", "ec2:*", "iam:CreateUser", "logs:PutLogEvents"], "Resource": "*"}]}


def test_tighten_reports_removals_and_wildcards_in_use():
    r = propose(POLICY, {"s3:GetObject", "s3:PutObject", "logs:PutLogEvents"})
    assert r["removable"] == ["ec2:*", "iam:CreateUser"]
    assert r["wildcards_in_use"] == [{"grant": "s3:*", "replace_with": ["s3:GetObject", "s3:PutObject"]}]
    assert r["proposed"]["Statement"][0]["Action"] == ["logs:PutLogEvents", "s3:GetObject", "s3:PutObject"]


def test_nothing_used_means_nothing_proposed():
    assert propose(POLICY, set())["proposed"] is None


def test_rotation_alternates_and_rolls_back_on_failure():
    s = DualUserSecret()
    assert s.rotate(lambda u, p: True) == "B" and s.credential()[0] == "B"
    assert s.users["A"]["valid"]                                  # previous user stays valid for in-flight clients
    before = s.credential()
    assert s.rotate(lambda u, p: False) == "failed"
    assert s.credential() == before                               # active credential untouched by the failed attempt
    assert s.rotate(lambda u, p: True) == "A"


ROLE = "arn:aws:iam::222222222222:role/log-writer"


def test_kms_gaps_reported():
    key = {"Statement": [{"Effect": "Allow", "Principal": {"AWS": ROLE}, "Action": ["kms:Decrypt"]}]}
    assert missing_kms_actions(ROLE, key, {"kms:Decrypt", "kms:GenerateDataKey"}) == ["kms:GenerateDataKey"]
    full = {"Statement": [{"Effect": "Allow", "Principal": {"AWS": "arn:aws:iam::222222222222:root"}, "Action": ["kms:Decrypt", "kms:GenerateDataKey"]}]}
    assert missing_kms_actions(ROLE, full, {"kms:Decrypt", "kms:GenerateDataKey"}) == []
    assert missing_kms_actions(ROLE, full, {"kms:Decrypt"}) == ["kms:GenerateDataKey"]   # role policy lacks it
