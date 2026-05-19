# Logos Spike — Defeasible Reasoning via ASP

Lowest-investment validation of the foundational logic choice for the Logos
neuro-symbolic system. Before we build M1 (parser), M3 (knowledge graph),
or the LNN consistency checker, we need to know: **can defeasible logic via
Answer Set Programming actually solve the Penguin test?**

If yes, we proceed. If no, we change the logic foundation now, before any
further investment.

## What this spike validates

1. **Defeasible inference works** — the rule "birds fly" produces `can_fly`
   for normal birds but is blocked for known exceptions (penguin, ostrich,
   kiwi) without any meta-policy intervention.
2. **Non-monotonicity** — adding a new exception at runtime correctly
   removes a previously derived conclusion. This is the property classical
   FOL cannot express.
3. **Multiple competing defaults coexist** — bats are mammals (which by
   default don't fly) but have an explicit `can_fly` rule that overrides
   the default. Platypus is a mammal (which by default gives live birth)
   but is in the `ab_live_birth` exception list.

## How to run

```
uv sync                       # installs core deps (clingo is in core)
uv run python run_spike.py
```

(Or use the local `requirements.txt` here for a one-off `pip install`
if you prefer not to set up uv just for the spike.)

Expected output: 11 PASS lines and `ALL SPIKES PASS` at the bottom.

## Files

| File | Purpose |
| --- | --- |
| `rules.lp` | Defeasible rules + taxonomy + exception markers (the "schema") |
| `facts.lp` | Concrete entities (the "instances") |
| `run_spike.py` | Python harness — runs Clingo, parses stable model, validates against expected outcomes |
| `requirements.txt` | Just `clingo>=5.7.0` |

## The core idiom

```prolog
% Default: birds fly unless abnormal.
can_fly(X) :- bird(X), not ab_fly(X).

% Exceptions populate ab_fly/1.
ab_fly(X) :- penguin(X).
ab_fly(X) :- ostrich(X).
ab_fly(X) :- kiwi(X).
```

`not ab_fly(X)` is **negation as failure** (NAF) — it succeeds when
`ab_fly(X)` is not derivable in the stable model. That asymmetry is what
makes the rule defeasible: any future fact making `ab_fly(X)` true
silently disables the conclusion `can_fly(X)`.

In a classical FOL system, once you've derived `can_fly(pingu)`, adding
`ab_fly(pingu)` produces an inconsistency rather than a retraction. ASP's
stable model semantics handles this correctly out of the box.

## Why this matters for the full Logos system

The architecture decision (defeasible logic, Clingo as M2's symbolic core)
hinges on whether ASP can express the kind of reasoning we need without
gymnastics. This spike says: yes, and the idioms are clean enough that the
mapping from JSON-LD source facts to Clingo programs will be mechanical.

The next step in the plan (M3 V1) can now safely begin without re-litigating
the logic choice.

## What this spike does NOT validate

- Parsing natural language into ASP-ready IR (that's M1's job)
- Grounding symbols against a real knowledge graph (that's M3's job)
- Generalizing to unknown premises (that's the LNN's job)
- Performance at scale (Clingo is known fast at <1M atoms, untested here)

Those are deliberately out of scope for this spike. We're only validating
that the logic substrate is sound.
