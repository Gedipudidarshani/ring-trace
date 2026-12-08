# Architecture

```mermaid
flowchart TD
    T[Transactions] --> G[Temporal graph<br/>time-respecting paths, cycles]
    G --> P[Pattern detectors<br/>cycle, layering, pass-through,<br/>fan-in/out, structuring]
    P --> E[(Evidence pack<br/>SHA-256 sealed)]
    E --> PR[Prosecutor<br/>suspicious claims]
    E --> D[Defender<br/>legitimacy indicators<br/>+ falsification test]
    E -.advisory, optional.-> LLM[LLM analysts<br/>untrusted-data prompt]
    LLM -.-> LV{Validator + no-fabrication,<br/>no-recommendation rules}
    LV -.-> N[llm_claims<br/>NOT read by reconciler]
    PR --> V{Deterministic validator<br/>citations, chronology,<br/>fact vs interpretation}
    D --> V
    V --> S[5 stress tests<br/>provenance, temporal, competing,<br/>contradictions, leave-one-out]
    S --> R[Reconciler<br/>ordered decision rules]
    R --> C[CERP report<br/>+ TEAR requests]
    C --> H[/Human analyst decides/]
    A[(Hash-chained audit trail)] -.records every step.-> R
```

## Why deterministic guardrails
Every component here is deterministic code; there is no LLM in this repository. The design assumes that if an
LLM were added as an agent, it could be trusted to *propose* but not to *verify*: whether a cited transaction ID exists,
whether a sequence is chronologically possible, and whether a statement is a fact or an interpretation are decided by the
validator, not by the agent that wrote the claim.

## Decision rules (reconciler, in order)
1. Provenance or chronology failure → `INSUFFICIENT_EVIDENCE`
2. No reproducible pattern → `INSUFFICIENT_EVIDENCE`
3. Defender refuted its own legitimate-batch hypothesis **and** only hub topology was found → `ESCALATE_FOR_HUMAN_REVIEW` (if flow-through patterns exist, the later rules apply and a refuted hypothesis contributes zero legitimacy indicators)
4. ≥3 legitimacy indicators including a recurring batch, and no flow-through structure → `CLOSURE_REVIEW` (contingent on TEAR documents)
5. Hub topology only (fan-in/out) → `REQUEST_MORE_INFORMATION`
6. Alert collapses if any single transaction is removed → `REQUEST_MORE_INFORMATION`
7. Some legitimacy indicators → `REQUEST_MORE_INFORMATION`
8. Otherwise → `ESCALATE_FOR_HUMAN_REVIEW`

Real examples of each outcome, generated from the code: [WORKED_EXAMPLE.md](WORKED_EXAMPLE.md).
