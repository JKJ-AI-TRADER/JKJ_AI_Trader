# JKJ AI Trader — V21.2.16 Same-Session Validation Milestone

**Date:** 15 December 2026
**Branch:** recovery/2026-12-11-before-validation
**Purpose:** Record the V21.2.15 observation bridge and V21.2.16 decision-entry validation.

## 1. Validation scope

A dedicated diagnostic captured one unified market-observation session and
passed that exact session to V21.2.16.

- Contracts evaluated: 4
- Observations per contract: 4
- Movement intervals per contract: 3
- Observation interval: approximately 10 seconds
- Additional observations after initial capture: None
- Zerodha session: Reused
- Live orders: Disabled
- Paper trading: Disabled

## 2. Observed momentum sequences

| Contract | Option direction sequence | Persistence |
|---|---|---|
| 25950 CE | UP → UP → DOWN | NOT_PERSISTENT |
| 26000 CE | UP → UP → DOWN | NOT_PERSISTENT |
| 25950 PE | DOWN → DOWN → UP | NOT_PERSISTENT |
| 26000 PE | DOWN → DOWN → UP | NOT_PERSISTENT |

All four contracts changed direction during the observation sequence.
The V12.6 persistence evaluator correctly classified each sequence as
NOT_PERSISTENT.

## 3. V12.6 evidence-chain findings

The source inspection established:

1. The Zerodha adapter maps the quote's `volume` field into `Volume`.
2. Market-data validation checks that volume is numeric, finite and non-negative.
3. The observation record carries the volume value forward.
4. V12.4 calculates interval volume change as current volume minus previous volume.
5. V12.5 classifies any positive volume change as INCREASING.
6. V12.6 Stage 1 converts INCREASING into Boolean Volume Evidence.
7. V12.6 Stage 3 requires persistence and price evidence. Volume distinguishes
   CONFIRMED from PARTIALLY_CONFIRMED.
8. Open Interest and NIFTY relationship are reported as supporting evidence;
   they do not independently determine confirmation.

All 12 observed interval volume changes were positive. This means the current
implementation reports increasing volume activity, but does not measure
whether that activity is unusually strong or significant.

The quote field is passed through unchanged. The captured values and interval
differences should be treated as observed data; volume-strength thresholds
have not been established or validated.

## 4. V13.2 entry qualification findings

V13.2 has strict qualification paths.

ENTRY_QUALIFIED requires supported momentum, confirmed momentum, supported
opportunity, strong opportunity strength, lower-risk context and high-quality
trade context.

ENTRY_DEVELOPING requires supported momentum, partially confirmed momentum,
supported opportunity, developing strength, moderate-risk context and
developing-quality context.

All four contracts returned ENTRY_NOT_QUALIFIED. This was consistent with
their NOT_CONFIRMED momentum and MIXED_CONTEXT / MIXED_OPPORTUNITY results.

## 5. Validation outcome

- The same-session diagnostic completed.
- V21.2.16 evaluated all four contracts.
- The decision pipeline did not create new market observations after the
  initial session.
- All four entries remained NOT_QUALIFIED.
- No live orders were placed.
- No paper trades were executed.

**Conclusion:** The observed direction reversals prevented persistence
confirmation and entry qualification. The system correctly withheld entry
under the rules inspected.

This is a focused same-session validation result, not a claim that every
production scenario or the entire trading system has been exhaustively tested.

## 6. Future research — volume strength

No existing confirmation or entry rules are changed by this milestone.

A separate future research task may evaluate:
- interval volume activity;
- relative volume against a suitable historical baseline;
- consistency across observation intervals;
- data quality and sampling interval effects;
- whether volume strength adds predictive value in historical testing.

Any future volume-strength measure must be separately explainable and tested.
It must not override failed price persistence.

## 7. Safety and repository handling

The validation was observation and decision analysis only.

- LIVE_ORDER = False
- PAPER_TRADE = False

Existing modified files, backups, recovery files and untracked artifacts are
preserved. This milestone does not authorize cleanup, staging, committing,
or changes to the existing V12.6/V13.2 rules.
