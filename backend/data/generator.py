"""
RingTrace: Seeded synthetic case generator for the benchmark.

Each archetype carries a GROUND-TRUTH label that is fixed at generation time, independent of
RingTrace's output:
    suspicious : a human analyst should escalate        -> expected disposition ESCALATE_FOR_HUMAN_REVIEW
    benign     : legitimate activity                     -> must NOT be escalated
    defective  : the records themselves are corrupt      -> expected INSUFFICIENT_EVIDENCE

Benign "hard negatives" (merchant settlement, P2P noise) are included on purpose: a benchmark made
only of cases the system is built to solve proves nothing.
"""

import random
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List
from backend.models.schemas import Transaction

BASE = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)


def _ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class _Builder:
    def __init__(self, prefix: str):
        self.prefix, self.n, self.txs = prefix, 0, []

    def add(self, when: datetime, src: str, dst: str, amt: float, memo=None, **kw) -> Transaction:
        self.n += 1
        t = Transaction(transaction_id=f"TX-{self.prefix}-{self.n:03d}", timestamp=_ts(when),
                        source_account=src, destination_account=dst, amount=round(amt, 2),
                        source_record_id=f"SRC-{self.prefix}-{self.n:03d}", narrative_memo=memo, **kw)
        self.txs.append(t)
        return t


def _ring(rng, tag):
    b, k = _Builder(tag), rng.randint(4, 7)
    accs = [f"ACC-{tag}-{i}" for i in range(k)]
    amt, t = rng.uniform(200_000, 900_000), BASE + timedelta(days=rng.randint(0, 20))
    for i in range(k):
        b.add(t, accs[i], accs[(i + 1) % k], amt, rng.choice(["Funds transfer", "Adjustment", "Bridge", None]))
        amt *= rng.uniform(0.96, 0.99)
        t += timedelta(minutes=rng.randint(60, 240))
    return b.txs


def _layering(rng, tag):
    b, k = _Builder(tag), rng.randint(4, 6)
    accs = [f"ACC-{tag}-{i}" for i in range(k + 1)]
    amt, t = rng.uniform(150_000, 600_000), BASE + timedelta(days=rng.randint(0, 20))
    for i in range(k):
        b.add(t, accs[i], accs[i + 1], amt, rng.choice(["Transfer", "Payment", None]))
        amt *= rng.uniform(0.95, 0.99)
        t += timedelta(minutes=rng.randint(30, 180))
    return b.txs


def _smurf(rng, tag):
    b, n = _Builder(tag), rng.randint(4, 8)
    thr = rng.choice([50_000, 100_000, 200_000])
    t, total = BASE + timedelta(days=rng.randint(0, 20)), 0.0
    for i in range(n):
        a = thr * rng.uniform(0.93, 0.995)
        total += a
        b.add(t, f"ACC-{tag}-F{i}", f"ACC-{tag}-COLL", a, rng.choice(["P2P", "Payment", "Instant P2P"]))
        t += timedelta(minutes=rng.randint(10, 50))
    b.add(t + timedelta(hours=rng.uniform(0.5, 3)), f"ACC-{tag}-COLL", f"ACC-{tag}-EXIT", total * rng.uniform(0.97, 1.0), "Escrow")
    return b.txs


def _payroll(rng, tag):
    b, n = _Builder(tag), rng.randint(4, 12)
    sal = rng.choice([25_000, 32_000, 45_000, 60_000])
    t = BASE + timedelta(days=rng.randint(0, 20))
    b.add(t, f"ACC-{tag}-CORP", f"ACC-{tag}-DISB", sal * n, f"Monthly payroll funding")
    t += timedelta(hours=1)
    for i in range(n):
        b.add(t, f"ACC-{tag}-DISB", f"ACC-{tag}-EMP{i}", sal, "Salary for the month")
        t += timedelta(minutes=rng.randint(1, 3))
    return b.txs


def _rent_emi(rng, tag):
    b, amt = _Builder(tag), float(rng.choice([18_000, 22_500, 35_000]))
    t = BASE
    for _ in range(rng.randint(3, 5)):
        b.add(t, f"ACC-{tag}-TENANT", f"ACC-{tag}-LANDLORD", amt, "Rent")
        t += timedelta(days=30)
    return b.txs


def _merchant(rng, tag):
    """Hard negative: many customers pay a merchant over days; one later bulk settlement."""
    b, n = _Builder(tag), rng.randint(5, 9)
    t, total = BASE + timedelta(days=rng.randint(0, 10)), 0.0
    for i in range(n):
        a = rng.uniform(300, 9_000)
        total += a
        b.add(t, f"ACC-{tag}-CUST{i}", f"ACC-{tag}-MERCH", a, rng.choice(["Order", "Purchase", None]))
        t += timedelta(hours=rng.randint(6, 20))
    b.add(t + timedelta(days=3), f"ACC-{tag}-MERCH", f"ACC-{tag}-BANK", total * 0.92, "Settlement")
    return b.txs


def _p2p_noise(rng, tag):
    b, t = _Builder(tag), BASE + timedelta(days=rng.randint(0, 20))
    for i in range(rng.randint(2, 4)):
        b.add(t, f"ACC-{tag}-U{i}", f"ACC-{tag}-V{i}", rng.uniform(500, 15_000), "Dinner split")
        t += timedelta(days=rng.randint(1, 4))
    return b.txs


def _defective(rng, tag):
    """A clean layering chain with ONE injected record defect (kind varies)."""
    txs = _layering(rng, tag)
    kind = rng.choice(["retrocausal", "negative_amount", "duplicate_id", "duplicate_source"])
    victim = txs[rng.randint(1, len(txs) - 1)]
    if kind == "retrocausal":
        prev = txs[txs.index(victim) - 1]
        victim.timestamp = _ts(datetime.fromisoformat(prev.timestamp.replace("Z", "+00:00")) - timedelta(hours=3))
    elif kind == "negative_amount":
        victim.amount = -abs(victim.amount)
    elif kind == "duplicate_id":
        victim.transaction_id = txs[0].transaction_id
    else:
        victim.source_record_id = txs[0].source_record_id
    for t in (victim,):
        t.is_planted_defect, t.defect_description = True, kind
    return txs


# ----------------------------------------------------------------- hard / adversarial archetypes
def _payroll_mimic(rng, tag):
    """SUSPICIOUS: a mule hub dressed as payroll (fixed amounts, 'Salary' memos, exact funding),
    but every 'employee' forwards the money onward to one sink within hours."""
    b, n = _Builder(tag), rng.randint(5, 8)
    sal, t = rng.choice([40_000, 45_000]), BASE + timedelta(days=rng.randint(0, 20))
    b.add(t, f"ACC-{tag}-SRC", f"ACC-{tag}-HUB", sal * n, "Monthly payroll funding")
    t += timedelta(hours=1)
    emps = []
    for i in range(n):
        b.add(t, f"ACC-{tag}-HUB", f"ACC-{tag}-EMP{i}", sal, "Salary for the month")
        t += timedelta(minutes=2)
    t += timedelta(hours=rng.uniform(1, 3))
    for i in range(n):
        b.add(t, f"ACC-{tag}-EMP{i}", f"ACC-{tag}-SINK", sal * rng.uniform(0.97, 0.995), "Transfer")
        t += timedelta(minutes=rng.randint(5, 15))
    return b.txs


def _slow_drip(rng, tag):
    """SUSPICIOUS: a 5-hop layering chain deliberately slowed (~40-60h/hop) to slip under time windows."""
    b, k = _Builder(tag), 5
    accs, amt, t = [f"ACC-{tag}-{i}" for i in range(k + 1)], rng.uniform(200_000, 500_000), BASE
    for i in range(k):
        b.add(t, accs[i], accs[i + 1], amt, rng.choice(["Transfer", None]))
        amt *= 0.98
        t += timedelta(hours=rng.uniform(40, 60))
    return b.txs


def _irregular_payroll(rng, tag):
    """BENIGN: genuine payroll, but every salary differs (no fixed-amount signature)."""
    b, n = _Builder(tag), rng.randint(5, 10)
    sals = [round(rng.uniform(22_000, 90_000), 2) for _ in range(n)]
    t = BASE + timedelta(days=rng.randint(0, 20))
    b.add(t, f"ACC-{tag}-CORP", f"ACC-{tag}-DISB", sum(sals), "Payroll funding")
    t += timedelta(hours=1)
    for i, a in enumerate(sals):
        b.add(t, f"ACC-{tag}-DISB", f"ACC-{tag}-EMP{i}", a, "Salary")
        t += timedelta(minutes=2)
    return b.txs


def _quick_merchant(rng, tag):
    """BENIGN: a flash-sale merchant collects from many customers in hours and pays its supplier at once."""
    b, n = _Builder(tag), rng.randint(5, 8)
    t, total = BASE + timedelta(days=rng.randint(0, 20)), 0.0
    for i in range(n):
        a = rng.uniform(4_000, 19_000)
        total += a
        b.add(t, f"ACC-{tag}-CUST{i}", f"ACC-{tag}-MERCH", a, "Order")
        t += timedelta(minutes=rng.randint(15, 45))
    b.add(t + timedelta(hours=1), f"ACC-{tag}-MERCH", f"ACC-{tag}-SUPPLIER", total * 0.97, "Supplier payment")
    return b.txs


HARD_ARCHETYPES = [
    ("payroll_mimic", "suspicious", _payroll_mimic), ("slow_drip_layering", "suspicious", _slow_drip),
    ("irregular_payroll", "benign", _irregular_payroll), ("quick_merchant_payout", "benign", _quick_merchant),
]

ARCHETYPES = [
    ("mule_ring", "suspicious", _ring), ("layering_chain", "suspicious", _layering),
    ("smurfing", "suspicious", _smurf), ("payroll", "benign", _payroll),
    ("rent_recurring", "benign", _rent_emi), ("merchant_settlement", "benign", _merchant),
    ("p2p_noise", "benign", _p2p_noise), ("corrupted_records", "defective", _defective),
]


def generate_suite(per_archetype: int = 6, seed: int = 42, include_hard: bool = True) -> List[Dict[str, Any]]:
    """Deterministic labelled suite (same seed => identical cases and identical benchmark)."""
    rng = random.Random(seed)
    suite = []
    groups = [(ARCHETYPES, False)] + ([(HARD_ARCHETYPES, True)] if include_hard else [])
    for archetypes, hard in groups:
        for name, label, fn in archetypes:
            for i in range(per_archetype):
                tag = f"{name[:3].upper()}{i}"
                suite.append({"case_id": f"SYN-{name}-{i:02d}", "archetype": name, "label": label,
                              "hard": hard, "transactions": fn(rng, tag)})
    return suite
