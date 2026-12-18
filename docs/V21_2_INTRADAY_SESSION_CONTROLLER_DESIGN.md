# JKJ AI Trader — V21.2 Intraday Session Controller Design

## 1. Purpose

Introduce a controlled intraday session controller that orchestrates the
existing JKJ AI Trader observation, candidate qualification, evidence,
risk, paper-trade preparation, handoff, and position-monitoring components.

The controller is an orchestration layer only.

It must not duplicate or replace existing:
- market-data validation
- candidate ranking
- evidence collection
- risk/stop/target calculation
- fresh quote validation
- position sizing
- trade-ID registration
- paper-trade handoff safety
- paper-trade persistence
- exit persistence

Live order placement remains disabled.

---

## 2. Core Safety Principles

1. `LIVE_ORDER` must remain `False`.
2. Paper trading must remain disabled until the complete controlled path is
   explicitly enabled and validated.
3. Every new entry must pass the existing final safety boundary.
4. Missing, stale, ambiguous, or invalid market data must fail closed.
5. A recovery baseline must never be presented as the genuine 09:15 baseline.
6. Existing registries, baselines, backups, journals, and safety files must
   not be deleted or overwritten unnecessarily.
7. The controller must not manufacture a candidate, price, baseline, or trade.
8. Existing validated modules remain the source of truth for their respective
   responsibilities.

---

## 3. Morning Baseline

### 3.1 Protected 09:15 Baseline

The existing protected baseline rule remains:

- Baseline capture window: 09:15:00–09:16:00 IST.
- A genuine baseline is labelled `PROTECTED_0915`.
- The baseline must be based on valid fresh market data.
- A timeout or unavailable quote must not be converted into a synthetic
  baseline.

### 3.2 Recovery Baseline

If the protected 09:15 baseline cannot be established, the controller may
attempt a bounded recovery process later in the early session.

A successful recovery must be explicitly labelled:

`RECOVERY_BASELINE`

It must retain its actual capture timestamp.

It must never overwrite or masquerade as:

`PROTECTED_0915`

If neither protected nor recovery baseline is valid, the session remains
fail-closed for automated entry.

---

## 4. Intraday Session Model

The controller operates through repeated controlled discovery cycles.

Target cycle duration:

~5 minutes.

The cycle is not intended to stretch the existing observation window itself.

A typical cycle is:

1. Obtain/reuse validated session and market-data access.
2. Run the existing short observation/discovery pipeline.
3. Preserve candidate lifecycle information.
4. Refresh developing candidates.
5. Perform existing B.1 candidate selection.
6. Perform existing B.2 detailed evidence for selected candidates.
7. Perform existing reconciliation/final evidence gate.
8. Perform existing risk qualification.
9. Attempt automatic paper-trade preparation only when all existing
   qualification gates succeed.
10. If no qualifying entry exists, wait for the next controlled cycle.

The controller repeats this process until the new-entry cutoff.

---

## 5. Candidate Universe

The existing observation universe (approximately 42/43 contracts in current
operation) is an observation universe, not a trade count.

The controller must not increase the universe merely to create more trades.

Existing candidate lifecycle and ranking logic should be reused.

Candidate ranking remains observational and explainable.

The controller must select only candidates that pass the existing qualification
and evidence gates.

---

## 6. New-Entry Window

Target new-entry cutoff:

`14:30 IST`

Before 14:30:

- discovery may continue
- candidate qualification may continue
- a new paper trade may be prepared only when all safety gates pass
- at most one paper position may be open at a time in the first controlled
  version

At or after 14:30:

- new entries are blocked
- existing open paper positions may continue to be monitored and managed
- the controller must not open another position.

---

## 7. One-Open-Paper-Position Rule

First controlled version:

`MAX_OPEN_PAPER_POSITIONS = 1`

If an open paper position exists:

`OPEN_PAPER_POSITION_EXISTS`

must prevent a new paper entry.

Candidate discovery may continue so that the system can retain market awareness,
but no second entry may be handed off.

This restriction is deliberate for the first real-market paper-trading
validation phase.

---

## 8. Paper-Trade Entry Path

The controller must reuse the existing production entry architecture.

Expected sequence:

Observation
→ Candidate Lifecycle
→ B.1 Selection
→ B.2 Detailed Evidence
→ Evidence Reconciliation
→ Final Evidence Gate
→ Risk Qualification
→ Automatic Candidate Selection
→ Fresh Exact-Contract Quote Validation
→ Instrument/Contract Validation
→ Whole-Lot Sizing
→ Trade-ID Registration
→ Existing Final Paper-Trade Handoff Boundary
→ Persistent OPEN Paper Trade

The controller must not bypass any of these gates.

The existing automatic selector remains responsible for selecting a valid
rank-preserving candidate.

The existing fresh-entry quote validation remains responsible for validating
the actual current entry price and sizing inputs.

The existing final paper-trade handoff remains the final safety boundary.

---

## 9. Open Position Monitoring

Once a paper trade is OPEN, it must be monitored separately from discovery.

The intended runtime sequence is:

Fresh exact-contract quote
→ Existing V10 position monitor
→ HOLD / PARTIAL EXIT / EXIT
→ Existing `process_paper_exit()`
→ Persistent trade state

The controller must not create a second exit engine.

The existing V10 position monitor evaluates supplied current-price information.
It is not itself the market-data fetcher or persistence layer.

The existing `process_paper_exit()` remains the persistence/state-transition
mechanism for HOLD, partial exit, and full exit.

If the current quote cannot be safely validated, the controller must not
invent an exit price or alter the trade state based on invalid data.

---

## 10. Discovery and Position Monitoring Separation

Discovery and open-position monitoring are separate responsibilities.

Discovery answers:

"Is there a new qualified opportunity?"

Position monitoring answers:

"What should happen to the existing open paper position?"

When one paper position is open:

- discovery continues for observation purposes
- new entry is blocked
- the open position continues to receive monitoring
- exit state is persisted through the existing paper-trading machinery

This prevents the discovery pipeline from becoming an accidental position
management system.

---

## 11. Fail-Closed Conditions

The controller must refuse new entry when any required condition is not
satisfied, including:

- invalid or unavailable Kite session
- unavailable NIFTY spot when required
- missing/invalid baseline where baseline is required
- stale quote
- missing exact-contract quote
- instrument identity mismatch
- expiry mismatch
- strike mismatch
- option-type mismatch
- instrument-token mismatch
- invalid lot size
- invalid risk structure
- incomplete evidence
- failed evidence reconciliation
- failed final evidence gate
- duplicate or invalid trade ID
- allocation insufficient for one whole lot
- existing open paper position
- new-entry cutoff reached
- any ambiguous safety state

No fallback may convert an invalid condition into a valid trade.

---

## 12. Time Controls

The controller should respect the following session phases:

### Pre-market
09:00–09:10

Prepare and validate readiness.

### Protected baseline
09:15–09:16

Attempt genuine protected baseline capture.

### Recovery
After protected-baseline failure, only through bounded explicitly labelled
recovery logic.

### Discovery
Continue controlled discovery cycles through the intraday session.

### New-entry cutoff
14:30

Stop new paper entries.

### Position management
Continue monitoring existing open paper position according to existing
exit logic and market-session safety rules.

---

## 13. Existing Components to Reuse

The controller should reuse the existing components, including the current
V21.2 observation/lifecycle path, B.1 selection, B.2 detailed evidence,
evidence reconciliation, final evidence gate, risk qualification,
automatic paper selector, fresh quote validation, contract validation,
paper-trade ID registry, paper-trade handoff, and paper-trading persistence.

No replacement implementation should be created when an existing validated
component already provides the required function.

---

## 14. Existing Components Deliberately Not Modified

Unless a specific integration defect is discovered, this design does not
require modifying:

- V21.2.21 automatic candidate selector
- B.2 detailed evidence collector
- existing final paper-trade handoff safety boundary
- existing paper-trade persistence
- existing V10 position monitor
- existing `process_paper_exit()`
- existing protected 09:15 baseline rule

The controller should orchestrate these components rather than rewrite them.

---

## 15. Controller Responsibilities

The new controller should be responsible only for:

- session lifecycle
- phase/time control
- controlled cycle scheduling
- baseline/recovery state coordination
- calling existing discovery/qualification pipelines
- enforcing the one-open-position rule
- coordinating separate position monitoring
- enforcing the 14:30 new-entry cutoff
- fail-closed handling
- clear operational logging
- clean session termination

It should not become a second implementation of the trading strategy.

---

## 16. Required Operational Logging

Each cycle should clearly report:

- IST timestamp
- session state
- baseline state/source
- cycle number
- observation status
- candidate count
- selected candidate(s)
- evidence status
- risk status
- paper-position state
- entry eligibility
- reason for rejection/blocking
- position monitoring status when applicable
- live-order state
- paper-trade state

Logs must distinguish observation from trade execution.

---

## 17. Initial Controlled Version

The first implementation should be intentionally conservative:

- one open paper position maximum
- controlled ~5-minute discovery cycles
- no expansion of the observation universe solely to increase trade count
- protected 09:15 baseline retained
- explicit recovery baseline support
- 14:30 new-entry cutoff
- existing exit machinery reused
- existing final handoff boundary preserved
- no live order capability
- fail closed on ambiguity

The objective is not maximum trading frequency.

The objective is to validate that JKJ AI Trader can safely observe,
qualify, enter, monitor, and exit a small number of explainable paper trades
through a real market session.

---

## 18. Implementation Order

Implementation should proceed in controlled steps:

1. Create and review this design document.
2. Inspect exact callable interfaces of the components to be orchestrated.
3. Define controller state transitions.
4. Implement the controller without enabling paper trading.
5. Add offline/unit tests for controller timing and state safety.
6. Validate integration without live orders.
7. Run the controller in observation-only mode.
8. Confirm one-open-position enforcement and monitoring separation.
9. Only after readiness is demonstrated, explicitly enable controlled paper
   trading.

No production paper-trading activation is implied by creation of this design.
