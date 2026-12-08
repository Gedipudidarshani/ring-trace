# RingTrace: Evidence-Grounded Financial Crime Investigation with Adversarial Case Stress-Testing

[![CI](https://github.com/Gedipudidarshani/ring-trace/actions/workflows/ci.yml/badge.svg)](https://github.com/Gedipudidarshani/ring-trace/actions/workflows/ci.yml)

**Trace the flow. Challenge the hypothesis. Verify the evidence.**

RingTrace is a post-alert financial crime investigation and decision-support system. It transforms raw alerts and transaction networks into structured, evidence-tested investigation files before human compliance review.

---

## 🌟 Why RingTrace?

Traditional transaction monitoring flags suspicious patterns (e.g. MuleHunter, rules, graph anomalies), but an **alert is not an investigation**. When AI is applied to AML reporting, generative LLMs often act as overconfident storytellers—hallucinating connections, ignoring legitimate business explanations, and masking critical data gaps.

**RingTrace changes the paradigm:**
1. **Facts & Interpretations Separated:** Transaction records and computed graph metrics are immutable facts; typology labels are hypotheses.
2. **Mandatory Adversarial Challenge with Intrinsic Graph Evidence:** A dedicated **Defender Agent** tests legitimate alternative hypotheses using read-only algorithmic tools against *Intrinsic Graph Evidence* (exact-amount clustering, temporal cadence, flow reciprocity, and operating capital retention).
3. **Targeted Evidence Acquisition Requests (TEAR):** When extrinsic context (invoices, corporate registry) is unavailable, the Defender does not fabricate excuses—it specifies the exact discriminating documentation compliance must request (`REQUEST_MORE_INFORMATION`).
4. **5-Dimension Case Evidence Stress-Testing:**
   - **Stress Test 1: Provenance Integrity** (Deterministic check of IDs, amounts, accounts, timestamps)
   - **Stress Test 2: Temporal Consistency** (Flow-of-funds causality on the *raw* records: does an account forward money before the matching inflow arrives?)
   - **Stress Test 3: Competing Hypothesis Coverage** (Tests suspicious vs alternative explanations)
   - **Stress Test 4: Contradiction & Missing Context** (Explicitly flags unverified assumptions and unknowns)
   - **Stress Test 5: Pivotal-Evidence Sensitivity** (Leave-one-out: removes each supporting transaction, re-runs every detector, and reports whether any *single* record is the sole support of the alert)
5. **Case Evidence Robustness Profile (CERP):** Replaces deceptive single "risk scores" with an actionable multi-dimensional profile (Verified, Challenged, Unknown, Sensitive, TEAR).
6. **Deterministic Claim Validator:** Rejects claims referencing non-existent records or violating temporal chronology.
7. **Self-Falsifying Defender:** every legitimacy indicator (fixed amounts, "Salary" memos, exact funding) can be forged by a mule operator, so the Defender also tests its own hypothesis: if most payees of a "payroll" immediately forward the money onward, the legitimate explanation is *refuted*, not merely weakened.
8. **Tamper-Evident Audit Trail:** every event is hash-chained (SHA-256); `GET /api/cases/{id}/audit/verify` recomputes the chain.
9. **Human-in-the-Loop Governance:** Generates reviewable recommendations (`ESCALATE_FOR_HUMAN_REVIEW`, `CLOSURE_REVIEW`, `INSUFFICIENT_EVIDENCE`, `REQUEST_MORE_INFORMATION`) without ever autonomously taking enforcement actions.

---

## 🏗️ System Architecture

```text
Synthetic Transactions / Alert Subgraph
               │
               ▼
┌──────────────────────────────────────────────┐
│  Temporal Transaction Graph & Pattern Engine │
│  (Cycles, Layering Chains, Fan-In/Out, Rapid)│
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│   Evidence Pack & Provenance Snapshot        │
│   (Immutable records, paths, graph metrics)  │
└──────────────────────┬───────────────────────┘
                       │
        ┌──────────────┴──────────────┐
        ▼                             ▼
┌───────────────┐             ┌───────────────┐
│  Prosecutor   │             │   Defender    │
│  (Suspicious) │             │ (Alternative) │
└───────┬───────┘             └───────┬───────┘
        │                             │
        └──────────────┬──────────────┘
                       ▼
┌──────────────────────────────────────────────┐
│    Evidence Stress-Test & Validation Engine  │
│  - Provenance Check   - Chronology Check     │
│  - Contradiction Check- Sensitivity Check    │
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│          Reconciliation Agent                │
│    (Balanced synthesis, highlights gaps)     │
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│    Case Evidence Robustness Profile (CERP)   │
│         & Human Analyst Workspace            │
└──────────────────────────────────────────────┘
```

---

## 🖼️ Screenshots

Captured from the running app on the **synthetic** preset cases (`scripts/` is not needed: just `python run_demo.py`). Each recommendation is produced by the code, not mocked.

| Case | Recommendation | Screenshot |
| :--- | :--- | :--- |
| RT-1042 circular mule ring | `ESCALATE_FOR_HUMAN_REVIEW`: the alert survives removal of any single transaction | ![mule ring](docs/img/mule-ring.png) |
| RT-2091 corporate payroll | `CLOSURE_REVIEW`: four legitimacy indicators, contingent on the requested documents | ![payroll](docs/img/payroll-closure.png) |
| RT-3015 smurfing | `ESCALATE_FOR_HUMAN_REVIEW`: structuring plus aggregate pass-through | ![smurfing](docs/img/smurfing.png) |
| RT-4088 corrupt records | `INSUFFICIENT_EVIDENCE`: a retrocausal timestamp and a negative amount are caught | ![corrupt records](docs/img/corrupt-records.png) |

The **Baseline Benchmark** panel (measured live, with the known misses listed) :

![benchmark](docs/img/benchmark.png)

## 🚀 Quickstart

### Prerequisites
- Python 3.10+ (`pip install -r requirements.txt`: FastAPI, Uvicorn, Pydantic, httpx)
- Modern web browser

### Running the Prototype
```powershell
python run_demo.py
```
Then open:
- **Analyst Investigation Workspace:** `http://127.0.0.1:8000` (port auto-selected; printed on start)
- **Interactive API Documentation:** `/docs`

The server binds to **loopback only** by default: it handles case data and has no authentication.
To expose it on a trusted LAN for a demo, opt in explicitly: `$env:RINGTRACE_HOST="0.0.0.0"`.
Cross-origin access is off unless `RINGTRACE_CORS_ORIGINS` is set.

### Running the Test Suite
```powershell
python -m unittest discover tests -v
```

---

## 📊 Benchmark: measured, not asserted

`GET /api/benchmark/run` (or the **Benchmark** button) runs every arm live on a **labelled suite**: 4 curated presets +
72 seeded synthetic cases (8 standard archetypes + 4 adversarial/hard archetypes × 6). Ground-truth labels are fixed at
generation time: *suspicious* → should escalate, *benign* → must not escalate, *defective* → only correct output is
`INSUFFICIENT_EVIDENCE`. Nothing in the results is hard-coded (an earlier version hard-coded the baseline numbers and
latencies; that has been removed).

Arms (all deterministic): **A** detectors only · **B** detectors + Prosecutor, *no Defender / validator / stress tests*
(an **ablation of RingTrace, not a real LLM**, so it says nothing about GPT/Claude-class models) · **C** full RingTrace.

| Metric (seed 42, 76 cases) | A. Detector-only | B. Unchallenged | C. RingTrace |
| :--- | :--- | :--- | :--- |
| Overall decision accuracy | 58% | 58% | **84%** |
| Suspicious-case recall | 100% | 100% | 81% |
| False-escalation rate on benign (↓) | 68% | 68% | **16%** |
| Suspicious case closed / ignored (↓) | 0% | 0% | 0% |
| Corrupt-record cases withheld | 0% | 0% | **100%** |
| Accuracy on the hard / adversarial subset | 50% | 50% | 50% |

**Validator red-team** (injected fabricated IDs, retrocausal order, intent-stated-as-fact, uncited claims): 456/456
rejected, 0/254 genuine claims on clean cases falsely rejected. This tests the validator, not any LLM.

### What this does and does not show
- The adversarial layer **cuts false escalations (68% → 16%) and refuses to escalate on corrupt data (0% → 100%)**.
  It **does not improve recall**, and RingTrace's recall (81%) is *lower* than the baselines' (100%) because the baselines
  escalate everything. The honest claim is "fewer wasted escalations at no dangerous misses", not "more crimes found".
- **Synthetic data, authored by the same team as the detectors.** Re-seeding only re-samples the same generators; it does
  not test generalisation. Real-world AML performance is unmeasured.

## 🔬 Held-out benchmark and LLM analysts (new)

**Held-out benchmark v1** (`data/benchmark/heldout_v1.json`, 31 hand-written cases, [full report](docs/HELDOUT_V1.md)).
Frozen with a SHA-256 and committed **before any evaluation code existed**; run once; failures published; the runner refuses
to run if the file changes.

| | Detector-only | RingTrace |
|---|---|---|
| Overall decision accuracy | 16/31 | **22/31** (71%; 95% CI 53-84%) |
| Suspicious cases escalated | 12/12 | **5/12** (42%; CI 19-68%) |
| Benign cases not escalated | 4/15 | **13/15** |
| Corrupt cases withheld | 0/4 | **4/4** |
| Suspicious silently closed | 0/12 | 0/12 |

**Read this honestly.** The in-house suite above (written alongside the detectors) reported 81% recall; on cases written
and frozen first, recall is **42%**. Five of the seven misses come from one design flaw the in-house suite hid: the
leave-one-out "fragility" rule treats a genuine 3-hop structure as weak because removing any one of its three transactions
collapses it. The misses become `REQUEST_MORE_INFORMATION` (still surfaced), never a silent closure. Caveat: the cases and
labels were written by an AI assistant, not reviewed by a human AML analyst.

**LLM analysts are advisory** (`POST /api/cases/{id}/investigate?llm=true`, needs `ANTHROPIC_API_KEY`). Their claims pass the
deterministic validator plus stricter rules (no fabricated identifiers, no recommendations) and are returned in `llm_claims`,
**separate from anything the recommendation reads**; a test runs every preset and held-out case against a deliberately hostile
scripted model and asserts the output is identical. Any model error fails closed; `RINGTRACE_OFFLINE=1` disables model calls.
**Real-model claim quality is NOT MEASURED** (no key was available): run `python scripts/llm_claim_audit.py` to measure it.

## 📚 Docs
[Architecture and decision rules](docs/ARCHITECTURE.md) · [Worked examples, generated from real runs](docs/WORKED_EXAMPLE.md) · [Contributing](CONTRIBUTING.md)

## ⚠️ Known Limitations
| Weakness | Evidence | Why it remains |
| :--- | :--- | :--- |
| **Quick merchant payout is escalated** (false positive) | `quick_merchant_payout` ×6 | Collect-from-many then pay-out-within-hours is *identical* in transaction data to smurfing. Separating them needs extrinsic context (merchant registry / MCC), which is what the TEAR requests ask for. Escalating is the safer failure. |
| **Deliberately slowed layering is downgraded** to `REQUEST_MORE_INFORMATION` | `slow_drip_layering` ×6 | The slow chain *is* detected (14-day window), but a single linear chain depends on every link, so leave-one-out correctly calls it fragile. It is surfaced for follow-up, never closed. |
| Detector thresholds (48h, 70-130%, 6h, ₹ ladder) are hand-set | `detectors.py` | Not tuned or validated on real data. |
| In-memory store, single process | `main.py` | Prototype; no persistence, auth, or multi-user locking. |
| Agents are rule-based, not LLMs | `agents/` | Deliberate for determinism and auditability; an LLM front-end would plug in behind the same `StructuredClaim` + validator contract. |

## 🔧 v1.1 Audit: bugs found and fixed
- **Temporal test could never fail** (re-checked paths the graph had already built in time order). Now checks raw-record causality; the planted retrocausal timestamp is caught (it previously passed).
- **Benchmark was rigged** (constant baseline numbers, fake latency, tests asserting marketing strings). Replaced by the measured suite above.
- **Payroll case was escalated** despite the README claiming 100% false-positive mitigation; now `CLOSURE_REVIEW`.
- **"rent" matched "parent"/"current"**; "settlement" counted as commercial evidence. Word-boundary lexicon; generic cover words removed.
- **Sender-only accounts were reported as "retaining capital"**, and "aggregator" was inferred from degree then cited as proof of legitimacy (even on the mule collector). Removed.
- **Every ring was "fragile"** (removing any cycle edge breaks the cycle). Replaced by leave-one-out over the whole alert.
- **Smurfing exit missed** (1:1 pass-through only) and **structuring undetected**. Added aggregate pass-through and structuring detectors.
- **Fan-in/out ignored its 48h window**; layering chained unrelated transfers (no value-conservation check); DFS unbounded. Fixed and capped.
- **Validator** rejected a claim because an account was *named* `ACC-MULE-COLLECTOR`; missed fabricated IDs written in prose; rejected honest absence claims.
- **Security/robustness:** loopback-only default (was `0.0.0.0` + a hard-coded IP), CORS `*` with credentials removed, input validation (bad timestamp was a 500), bounded case size, hash-chained audit trail, evidence hash re-verified at the end of every run.

---

## 👥 Team Twilight (K! Hacks 4.0)
- Track: Agentic AI / FinTech
- Institution: Saveetha Engineering College
- Team members and roles: [FILL: member names and what each person built]
- My contribution: [FILL: exactly which parts you implemented]

## 📎 Notes on the submission deck
`docs/RingTrace_K!_Hacks_4.0_Submission.pptx` (and any newer deck) was written **before the v1.1 audit**. Its benchmark slide
and its description of the agents as "LLM agents" are superseded: the agents here are deterministic and rule-based, and the
only authoritative results are those returned by `GET /api/benchmark/run`. See [CONTRIBUTING.md](CONTRIBUTING.md).
