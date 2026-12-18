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
