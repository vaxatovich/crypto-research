"""Standalone evidence quality policy, no network calls or incident data.

Inputs are already reviewed attestations, not raw proofs. This module does
not establish source independence or canonicality by itself.
Run python evidence_quality_dec15.py to execute synthetic tests.
"""
from dataclasses import dataclass, replace
from enum import Enum
import unittest

class Grade(str, Enum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"

@dataclass(frozen=True)
class Observation:
    scope: str  # Exact observation identity, including ledger and snapshot.
    value: str | None  # Reviewed canonical representation, not a float.
    source: str
    independence_group: str | None = None  # Explicitly reviewed, not URL-derived.
    status: str = "ok"
    canonical_header_verified: bool = False
    proof_valid_for_scope: bool = False

def assess(scope: str, rows: list[Observation]) -> Grade:
    if not scope:
        raise ValueError("Explicit observation scope required")
    relevant = [r for r in rows if r.scope == scope]
    if any(r.status in {"conflict", "invalid_proof"} for r in relevant):
        return Grade.D
    usable = [r for r in relevant if r.status == "ok" and
              r.value is not None and r.value != "" and r.source.strip()]
    if not usable or len({r.value for r in usable}) != 1:
        return Grade.D
    if any(r.canonical_header_verified is True and
           r.proof_valid_for_scope is True for r in usable):
        return Grade.A
    # Require distinct reviewed sources and distinct independence groups.
    independent = [(r.source, r.independence_group) for r in usable
                   if r.independence_group and r.independence_group.strip()]
    if any(s1 != s2 and g1 != g2 for s1,g1 in independent
           for s2,g2 in independent):
        return Grade.B
    return Grade.C

class PolicyTests(unittest.TestCase):
    x = Observation("synthetic_snapshot", "10", "source1", "group1")
    y = Observation("synthetic_snapshot", "10", "source2", "group2")
    def grade(self,*rows):
        return assess("synthetic_snapshot",list(rows))
    def test_no_data(self): self.assertEqual(self.grade(), Grade.D)
    def test_one(self): self.assertEqual(self.grade(self.x), Grade.C)
    def test_independent(self): self.assertEqual(self.grade(self.x,self.y), Grade.B)
    def test_shared_upstream(self): self.assertEqual(self.grade(self.x,replace(self.y,independence_group="group1")), Grade.C)
    def test_unverified_independence(self): self.assertEqual(self.grade(self.x,replace(self.y,independence_group=None)), Grade.C)
    def test_duplicate_source(self): self.assertEqual(self.grade(self.x,replace(self.y,source="source1")), Grade.C)
    def test_missing_not_zero(self): self.assertEqual(self.grade(replace(self.x,value=None)), Grade.D)
    def test_real_zero(self): self.assertEqual(self.grade(replace(self.x,value="0")), Grade.C)
    def test_conflict(self): self.assertEqual(self.grade(self.x,replace(self.y,value="20")), Grade.D)
    def test_timeout_not_conflict(self): self.assertEqual(self.grade(self.x,replace(self.y,status="timeout",value=None)), Grade.C)
    def test_scope(self): self.assertEqual(self.grade(self.x,replace(self.y,scope="different_snapshot")), Grade.C)
    def test_verified_proof(self): self.assertEqual(self.grade(replace(self.x,canonical_header_verified=True,proof_valid_for_scope=True)), Grade.A)
    def test_proof_without_anchor(self): self.assertEqual(self.grade(replace(self.x,proof_valid_for_scope=True)), Grade.C)
    def test_anchor_without_proof(self): self.assertEqual(self.grade(replace(self.x,canonical_header_verified=True)), Grade.C)
    def test_invalid_proof(self): self.assertEqual(self.grade(self.x,replace(self.y,status="invalid_proof")), Grade.D)
    def test_conflict_even_with_proof(self): self.assertEqual(self.grade(replace(self.x,canonical_header_verified=True,proof_valid_for_scope=True),replace(self.y,value="20")), Grade.D)

if __name__ == "__main__":
    unittest.main(verbosity=2)
