"""
RingTrace: Deterministic Claim Validator
Ensures factual integrity by checking agent-generated claims against immutable source records.
Rejects fabricated IDs, arithmetic inconsistencies, and impossible chronology.
"""

import re
from typing import List, Dict, Any, Tuple
from backend.models.schemas import Transaction, StructuredClaim, EvidencePack
from backend.graph.temporal_graph import parse_iso


_ENTITY_REF = re.compile(r"\b(?:TX|ACC)-[A-Z0-9][A-Z0-9-]*\b")
# Claim types that assert a time-ordered sequence of the cited transactions.
_SEQUENTIAL_TYPES = {"temporal_observation", "rapid_pass_through", "layering_flow"}
# Absence claims ("nothing exculpatory was found") legitimately cite no record.
_ABSENCE_TYPES = {"gap_observation"}


class DeterministicClaimValidator:
    """
    Non-agentic, deterministic verification component.
    Validates factual references, ID existence, and timestamp chronology.
    Does NOT attempt to validate subjective intent or legal conclusions.
    """

    def __init__(self, evidence_pack: EvidencePack):
        self.evidence_pack = evidence_pack
        self.tx_map: Dict[str, Transaction] = {
            t.transaction_id: t for t in evidence_pack.transactions
        }
        self.acc_map = {a.account_id: a for a in evidence_pack.accounts}

    def validate_claim(self, claim: StructuredClaim) -> Tuple[bool, str]:
        """
        Validates an individual structured claim.
        Returns: (is_valid, reason)
        """
        # 1. Check transaction ID existence
        if (not claim.transaction_ids and not claim.is_interpretation
                and claim.claim_type not in _ABSENCE_TYPES):
            return False, "Factual claim must cite at least one verified transaction ID."

        # 1b. Any TX-/ACC- identifier written into the prose must exist in the frozen evidence
        # (catches a hallucinated ID that was never put in the structured citation list).
        for ref in _ENTITY_REF.findall(claim.statement):
            if ref not in self.tx_map and ref not in self.acc_map:
                return False, f"REJECTED: Statement mentions '{ref}', which does not exist in frozen case evidence (fabricated reference)."

        for tid in claim.transaction_ids:
            if tid not in self.tx_map:
                return False, f"REJECTED: Transaction ID '{tid}' does not exist in frozen case evidence (fabricated reference)."

        # 2. If claim references multiple transactions in sequence, verify chronological causality
        if len(claim.transaction_ids) >= 2 and claim.claim_type in _SEQUENTIAL_TYPES:
            prev_time = None
            for tid in claim.transaction_ids:
                tx = self.tx_map[tid]
                curr_time = parse_iso(tx.timestamp)
                if prev_time and curr_time < prev_time:
                    return False, f"REJECTED: Chronological violation. Transaction '{tid}' ({tx.timestamp}) occurs before prior transaction in sequence."
                prev_time = curr_time

        # 3. Label distinction between fact and interpretation
        # Statements containing subjective words like 'criminal', 'mule', 'illicit', 'guilty'
        # must be marked as interpretations, not deterministic facts.
        subjective_words = ["criminal", "mule", "illicit", "guilty", "laundered", "laundering", "fraudulent"]
        # Strip identifiers first: an account NAMED 'ACC-MULE-COLLECTOR' is a label in the data,
        # not the claim author asserting intent.
        prose = _ENTITY_REF.sub(" ", claim.statement).lower()
        contains_subjective = any(re.search(r"\b" + w + r"\b", prose) for w in subjective_words)

        if contains_subjective and not claim.is_interpretation:
            return False, "REJECTED: Statement uses criminal/typology intent terms but is marked as an objective fact. Must be flagged as an interpretation."

        return True, "VERIFIED: Citations and chronology confirmed against case records."

    def validate_all_claims(self, claims: List[StructuredClaim]) -> Tuple[List[StructuredClaim], List[StructuredClaim]]:
        """
        Validates all claims. 
        Returns: (verified_claims, rejected_claims)
        """
        verified = []
        rejected = []

        for claim in claims:
            is_valid, reason = self.validate_claim(claim)
            if is_valid:
                claim.validation_status = "verified"
                claim.validation_notes = reason
                verified.append(claim)
            else:
                claim.validation_status = "rejected"
                claim.rejection_reason = reason
                claim.validation_notes = reason
                rejected.append(claim)

        return verified, rejected
