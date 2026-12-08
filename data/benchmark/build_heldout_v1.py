"""
Builds data/benchmark/heldout_v1.json: HAND-SPECIFIED investigation cases, written from AML typologies and ordinary
financial behaviour. No randomness, and NOT built with backend/data/generator.py.

PROTOCOL (this is what makes it "held out"):
  1. The cases were written and frozen (SHA-256 in heldout_v1.sha256) BEFORE they were first run against RingTrace.
  2. They are run once; every result, including failures, is published (results/heldout_v1.json).
  3. If detectors or rules change afterwards, these cases are NOT edited or re-used for tuning. Write heldout_v2.
Caveat that cannot be removed: the cases and labels were written by an AI assistant (Claude Code), the same one that
wrote parts of RingTrace. Independence is procedural (frozen before running), not personal. A human AML analyst has not
reviewed the labels. Label rule: suspicious -> should be escalated; benign -> should not be escalated;
defective -> corrupt records, the only correct output is INSUFFICIENT_EVIDENCE.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).with_name("heldout_v1.json")
ESC, NOT_ESC, INSUF = "ESCALATE_FOR_HUMAN_REVIEW", "NOT_ESCALATE", "INSUFFICIENT_EVIDENCE"


def at(day, hh=9, mm=0):
    return datetime(2026, 9, 1, hh, mm) + timedelta(days=day - 1)


class Case:
    def __init__(self, cid, label, typology, rationale, hard=False):
        self.meta = {"case_id": cid, "label": label, "typology": typology, "rationale": rationale, "hard": hard}
        self.cid, self.txs = cid, []

    def tx(self, when, src, dst, amt, memo=None, cur="INR", ttype="transfer", tid=None, rec=None):
        n = len(self.txs) + 1
        self.txs.append({
            "transaction_id": tid or f"{self.cid}-{n:03d}", "timestamp": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_account": src, "destination_account": dst, "amount": amt, "currency": cur,
            "transaction_type": ttype, "source_record_id": rec or f"SRC-{self.cid}-{n:03d}", "narrative_memo": memo})
        return self

    def out(self):
        return {**self.meta, "expected": {"suspicious": ESC, "benign": NOT_ESC, "defective": INSUF}[self.meta["label"]],
                "transactions": self.txs}


cases = []

# ------------------------------------------------------------------ SUSPICIOUS
c = Case("HO-S01", "suspicious", "round-tripping with fees", "Six-account cycle, each hop skims 3%, ~1h apart.")
accs, amt = [f"S01-R{i}" for i in range(1, 7)], 800000.0
for k in range(6):
    c.tx(at(3, 9, 0) + timedelta(minutes=55 * k), accs[k], accs[(k + 1) % 6], round(amt, 2), "Adjustment" if k % 2 else None)
    amt *= 0.97
cases.append(c)

c = Case("HO-S02", "suspicious", "funnel account then split", "Seven feeders into one collector, then split three ways within ~4h.")
for i, a in enumerate([38000, 41000, 44000, 39500, 42500, 40000, 43000]):
    c.tx(at(5, 10, 0) + timedelta(minutes=25 * i), f"S02-F{i + 1}", "S02-COL", a, "Payment")
tot = 38000 + 41000 + 44000 + 39500 + 42500 + 40000 + 43000
for j in range(3):
    c.tx(at(5, 14, 0) + timedelta(minutes=12 * j), "S02-COL", f"S02-X{j + 1}", round(tot * 0.97 / 3, 2), "Transfer")
cases.append(c)

c = Case("HO-S03", "suspicious", "diamond layering", "One source splits to three parallel two-hop paths that reconverge.")
for i in range(3):
    c.tx(at(8, 9, 0) + timedelta(minutes=10 * i), "S03-SRC", f"S03-A{i + 1}", 300000.0)
for i in range(3):
    c.tx(at(8, 12, 30) + timedelta(minutes=7 * i), f"S03-A{i + 1}", f"S03-B{i + 1}", 297000.0)
for i in range(3):
    c.tx(at(8, 17, 45) + timedelta(minutes=9 * i), f"S03-B{i + 1}", "S03-DST", 294000.0)
cases.append(c)

c = Case("HO-S04", "suspicious", "single-source structuring", "Five deposits just under 50,000 into one account within 36h.")
for i, a in enumerate([48500, 49200, 47900, 49800, 48100]):
    c.tx(at(10, 9, 0) + timedelta(hours=8 * i), "S04-SND", "S04-ACC", float(a), "Deposit")
cases.append(c)

c = Case("HO-S05", "suspicious", "fan-out / fan-in U-shape", "One source to four intermediaries, each forwards ~98% to one sink within ~2h.")
for i in range(4):
    c.tx(at(12, 9, 0) + timedelta(minutes=8 * i), "S05-SRC", f"S05-M{i + 1}", 250000.0, "Transfer")
for i in range(4):
    c.tx(at(12, 11, 0) + timedelta(minutes=20 * i), f"S05-M{i + 1}", "S05-SINK", 245000.0, "Transfer")
cases.append(c)

c = Case("HO-S06", "suspicious", "slow layering (3 days/hop)", "Five-hop chain, value roughly conserved, hops 3 days apart.")
amt = 520000.0
for k in range(5):
    c.tx(at(14 + 3 * k, 10, 0), f"S06-N{k}", f"S06-N{k + 1}", round(amt, 2))
    amt *= 0.985
cases.append(c)

c = Case("HO-S07", "suspicious", "quick triangle", "A->B->C->A inside two hours, ~99% conserved.")
c.tx(at(20, 10, 0), "S07-A", "S07-B", 500000.0).tx(at(20, 10, 40), "S07-B", "S07-C", 497000.0).tx(at(20, 11, 20), "S07-C", "S07-A", 494000.0)
cases.append(c)

c = Case("HO-S08", "suspicious", "many small deposits then exit", "Eight ~9.5k deposits over two days, then one 76k exit.")
dep = [9400, 9700, 9900, 9500, 9800, 9600, 9450, 9650]
for i, a in enumerate(dep):
    c.tx(at(22, 9, 0) + timedelta(hours=5 * i + (i % 3)), f"S08-F{i + 1}", "S08-COL", float(a), "P2P")
c.tx(at(24, 9, 0) + timedelta(hours=2), "S08-COL", "S08-EXIT", 76000.0, "Settlement")
cases.append(c)

c = Case("HO-S09", "suspicious", "delayed forwarding", "Three 120k inflows, then 355k forwarded ~8h after the last.")
for i in range(3):
    c.tx(at(26, 9, 0) + timedelta(minutes=45 * i), f"S09-SRC{i + 1}", "S09-COL", 120000.0, "Funds")
c.tx(at(26, 19, 0), "S09-COL", "S09-EXIT", 355000.0, "Transfer")
cases.append(c)

c = Case("HO-S10", "suspicious", "circular invoicing", "Three firms pass money around with invoice-looking memos (commercial cover).")
c.tx(at(28, 9, 0), "S10-X", "S10-Y", 1200000.0, "Invoice 1041 - consulting").tx(at(28, 15, 0), "S10-Y", "S10-Z", 1180000.0, "Invoice 2290 - services")
c.tx(at(28, 21, 0), "S10-Z", "S10-X", 1160000.0, "Invoice 3317 - supply")
cases.append(c)

c = Case("HO-S11", "suspicious", "very slow layering (4 days/hop)", "Five-hop chain over 16+ days: likely beyond any window.", hard=True)
amt = 410000.0
for k in range(5):
    c.tx(at(2 + 4 * k, 11, 0), f"S11-N{k}", f"S11-N{k + 1}", round(amt, 2))
    amt *= 0.98
cases.append(c)

c = Case("HO-S12", "suspicious", "aggregate then offshore-style exit", "Five 20k inflows, then 96k out the next morning.")
for i in range(5):
    c.tx(at(31, 13, 0) + timedelta(minutes=50 * i), f"S12-F{i + 1}", "S12-COL", 20000.0, "Payment")
c.tx(at(32, 9, 30), "S12-COL", "S12-ABROAD", 96000.0, "Wire")
cases.append(c)

# ------------------------------------------------------------------ BENIGN
c = Case("HO-B01", "benign", "payroll with varied salaries", "Employer funds payroll, 9 different salaries paid within 20 minutes.")
sal = [35000, 41500, 47200, 52000, 58800, 61000, 66500, 72300, 78000]
c.tx(at(1, 9, 0), "B01-CORP", "B01-PAY", float(sum(sal)), "Payroll funding Sep")
for i, a in enumerate(sal):
    c.tx(at(1, 10, 0) + timedelta(minutes=2 * i), "B01-PAY", f"B01-EMP{i + 1}", float(a), "Salary Sep")
cases.append(c)

c = Case("HO-B02", "benign", "marketplace weekly payout", "25 buyers pay a platform over a week; Sunday payout to 8 sellers.", hard=True)
bamts = [1299, 450, 2999, 799, 1599, 349, 4999, 899, 1199, 2499, 649, 3299, 999, 1799, 549, 2199, 749, 1399, 5999, 299, 1099, 849, 1949, 3499, 699]
for i, a in enumerate(bamts):
    c.tx(at(1, 8, 0) + timedelta(hours=6 * i + 1), f"B02-BUYER{i + 1}", "B02-PLAT", float(a), "Order")
pay = [11000, 8200, 15400, 6900, 9800, 12600, 7300, 10150]
for i, a in enumerate(pay):
    c.tx(at(7, 23, 0) + timedelta(minutes=3 * i), "B02-PLAT", f"B02-SELLER{i + 1}", float(a), "Seller payout")
cases.append(c)

c = Case("HO-B03", "benign", "family remittance", "One sender, three relatives, monthly for four months.")
for m in range(4):
    for j, a in enumerate([20000, 15000, 15000]):
        c.tx(at(1 + 30 * m, 9, 30 + j), "B03-SND", f"B03-REL{j + 1}", float(a), "Family support")
cases.append(c)

c = Case("HO-B04", "benign", "rent collection", "Six tenants pay a landlord in the first days of the month; one repair payment later.")
for i, a in enumerate([18000, 22000, 18000, 25000, 20000, 18000]):
    c.tx(at(1 + i // 2, 9 + i, 0), f"B04-TEN{i + 1}", "B04-LL", float(a), "Rent")
c.tx(at(20, 11, 0), "B04-LL", "B04-PLUMBER", 12000.0, "Repair")
cases.append(c)

c = Case("HO-B05", "benign", "utility bills", "Monthly electricity and water for six months.")
for m in range(6):
    c.tx(at(5 + 30 * m, 10, 0), "B05-CUST", "B05-ELEC", 1840.0, "Electricity bill").tx(at(6 + 30 * m, 10, 0), "B05-CUST", "B05-WATER", 420.0, "Water bill")
cases.append(c)

c = Case("HO-B06", "benign", "charity collection", "40 small donors over five days; a lump sum to a hospital nine days later.")
for i in range(40):
    c.tx(at(1, 9, 0) + timedelta(hours=3 * i), f"B06-DON{i + 1}", "B06-CHARITY", float(100 + (i * 137) % 4900), "Donation")
c.tx(at(10, 12, 0), "B06-CHARITY", "B06-HOSP", 82000.0, "Hospital grant")
cases.append(c)

c = Case("HO-B07", "benign", "quarterly tax", "A company pays GST twice.")
c.tx(at(20, 10, 0), "B07-CO", "B07-GOVT", 184500.0, "GST").tx(at(110, 10, 0), "B07-CO", "B07-GOVT", 201200.0, "GST")
cases.append(c)

c = Case("HO-B08", "benign", "supplier settlement", "Ten customers pay a shop over a week; shop pays its supplier 10 days later.")
for i, a in enumerate([5200, 18400, 9100, 40000, 12750, 7600, 23100, 15500, 31800, 6400]):
    c.tx(at(1, 9, 0) + timedelta(hours=16 * i), f"B08-CUST{i + 1}", "B08-SHOP", float(a), "Invoice payment")
c.tx(at(11, 12, 0), "B08-SHOP", "B08-SUPPLIER", 120000.0, "Vendor invoice settlement")
cases.append(c)

c = Case("HO-B09", "benign", "loan EMI", "Fixed monthly EMI for six months.")
for m in range(6):
    c.tx(at(5 + 30 * m, 9, 0), "B09-BORR", "B09-BANK", 14820.0, "EMI")
cases.append(c)

c = Case("HO-B10", "benign", "chit fund / ROSCA (hard negative)", "Ten members pay in, the fund pays one member the same afternoon.", hard=True)
for i in range(10):
    c.tx(at(1, 9, 0) + timedelta(minutes=12 * i), f"B10-MEM{i + 1}", "B10-FUND", 5000.0, "Chit contribution")
c.tx(at(1, 15, 0), "B10-FUND", "B10-MEM7", 50000.0, "Chit payout")
cases.append(c)

c = Case("HO-B11", "benign", "flash-sale merchant (hard negative)", "Seven customers in three hours; supplier paid 90 minutes later.", hard=True)
for i, a in enumerate([4200, 15000, 9800, 6100, 12700, 7900, 11300]):
    c.tx(at(2, 10, 0) + timedelta(minutes=25 * i), f"B11-CUST{i + 1}", "B11-MERCH", float(a), "Order")
c.tx(at(2, 14, 30), "B11-MERCH", "B11-SUPP", 64000.0, "Supplier payment")
cases.append(c)

c = Case("HO-B12", "benign", "tuition fees", "Thirty parents pay in two fixed amounts over three days; vendor paid a month later.")
for i in range(30):
    c.tx(at(1 + i // 10, 9, 0) + timedelta(minutes=17 * (i % 10)), f"B12-PAR{i + 1}", "B12-COLLEGE", 45000.0 if i % 3 else 47500.0, "Fees")
c.tx(at(32, 11, 0), "B12-COLLEGE", "B12-VENDOR", 150000.0, "Vendor payment")
cases.append(c)

c = Case("HO-B13", "benign", "everyday P2P", "Six unrelated small transfers across a month.")
for i, a in enumerate([850, 2400, 1300, 560, 3100, 975]):
    c.tx(at(2 + 5 * i, 19, 0), f"B13-U{i + 1}", f"B13-V{i + 1}", float(a), "Dinner split")
cases.append(c)

c = Case("HO-B14", "benign", "wedding gifts (hard negative)", "Twenty friends gift a bride within five hours; she pays the caterer that evening.", hard=True)
for i in range(20):
    c.tx(at(15, 9, 0) + timedelta(minutes=15 * i), f"B14-FR{i + 1}", "B14-BRIDE", float(2000 + (i * 450) % 9000), "Wedding gift")
c.tx(at(15, 19, 0), "B14-BRIDE", "B14-CATER", 118000.0, "Caterer advance")
cases.append(c)

c = Case("HO-B15", "benign", "freelancer income and rent", "Three clients pay invoices; the freelancer pays rent.")
for m in range(2):
    for j, a in enumerate([60000, 45000, 30000]):
        c.tx(at(3 + 30 * m + j, 11, 0), f"B15-CLIENT{j + 1}", "B15-FREE", float(a), f"Invoice {m * 3 + j + 1} design work")
    c.tx(at(8 + 30 * m, 10, 0), "B15-FREE", "B15-LL", 28000.0, "Rent")
cases.append(c)

# ------------------------------------------------------------------ DEFECTIVE
c = Case("HO-X01", "defective", "retrocausal timestamp", "B forwards before the matching inflow arrives.")
c.tx(at(3, 10, 0), "X01-A", "X01-B", 150000.0).tx(at(3, 8, 0), "X01-B", "X01-C", 146000.0).tx(at(3, 11, 0), "X01-C", "X01-D", 144000.0)
cases.append(c)

c = Case("HO-X02", "defective", "negative amount and duplicate id", "Corrupt amount plus a reused transaction id.")
c.tx(at(4, 9, 0), "X02-A", "X02-B", 80000.0, tid="HO-X02-DUP").tx(at(4, 10, 0), "X02-B", "X02-C", -5000.0)
c.tx(at(4, 11, 0), "X02-C", "X02-D", 70000.0, tid="HO-X02-DUP")
cases.append(c)

c = Case("HO-X03", "defective", "reused source record", "Two transfers claim the same source record (double count).")
c.tx(at(5, 9, 0), "X03-A", "X03-B", 90000.0, rec="SRC-X03-SAME").tx(at(5, 10, 0), "X03-B", "X03-C", 88000.0, rec="SRC-X03-SAME")
c.tx(at(5, 12, 0), "X03-C", "X03-D", 86000.0)
cases.append(c)

c = Case("HO-X04", "defective", "self transfer and mixed currencies", "A self-transfer and a currency switch inside one case.")
c.tx(at(6, 9, 0), "X04-A", "X04-A", 50000.0).tx(at(6, 10, 0), "X04-A", "X04-B", 48000.0, cur="USD").tx(at(6, 11, 0), "X04-B", "X04-C", 47000.0)
cases.append(c)

doc = {"version": "heldout_v1", "n_cases": len(cases),
       "protocol": "Frozen before the first run; see build_heldout_v1.py. Do not edit or tune against; write heldout_v2 instead.",
       "authorship": "Written and labelled by an AI coding assistant (Claude Code); not reviewed by a human AML analyst.",
       "cases": [x.out() for x in cases]}
OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="
")
print(f"wrote {OUT.name}: {len(cases)} cases")
