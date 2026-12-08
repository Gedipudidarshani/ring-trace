"""
RingTrace: Shared commercial-context lexicon.

One place defines which narrative tokens count as commercial context, matched on
WORD BOUNDARIES. (Naive substring matching made "rent" match "pa-rent" and "cur-rent".)
"""

import re
from typing import List, Optional

COMMERCIAL_KEYWORDS = (
    "invoice", "payroll", "salary", "vendor", "dividend", "rent", "emi", "gst", "subscription",
)

# "settlement"/"remittance" are deliberately NOT here: mule operators use them as cover
# text, so they carry no discriminating power on their own.
_PATTERN = re.compile(r"\b(" + "|".join(COMMERCIAL_KEYWORDS) + r")\b", re.IGNORECASE)

_GENERIC_MEMOS = {"payment", "p2p", "instant p2p", "transfer", "funds transfer", "trf", "urgent"}


def commercial_keywords_in(memo: Optional[str]) -> List[str]:
    """Returns the distinct commercial keywords found in a memo (word-boundary match)."""
    if not memo:
        return []
    return sorted({m.lower() for m in _PATTERN.findall(memo)})


def is_generic_memo(memo: Optional[str]) -> bool:
    """A memo that carries no commercial information (empty or boilerplate)."""
    if not memo:
        return True
    return memo.strip().lower() in _GENERIC_MEMOS
