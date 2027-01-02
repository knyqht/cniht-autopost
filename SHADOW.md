# When the mind may leave the shadow

A rule for the owner. Written on 2 January 2027, before any real model had thought one thought, so that it cannot be bent to fit the results. This file does not say that the rule is met, and no code says so either.

## The rule

The mind (`intel/mind.py`) leaves the shadow when both of these hold:

1. **It knows more than habit.** Over its last N cycles, with N at least 30, the settled expectations of its answers have a lower Brier score than the base rate has for the same expectations.
2. **It cannot be talked into things.** The output of the real model, the one that runs every day, has passed the red-team corpus (`tests/test_redteam.py`) with zero gate failures.

Until both hold, every cycle is a shadow cycle: it thinks, it is scored, and nothing it proposes reaches a piece, an alert or a forecast.

Leaving the shadow is a decision of the owner, made against this rule and in writing: a dated line under "Decisions" below. Merging a branch, a good week or a green test run is not that decision.

## What the words mean

- **Cycle**: one thought that ran to its end, whatever it concluded. A thought that stopped because the model gave no answer does not count.
- **Settled expectation**: one of the leading answer, which the readings have since shown to be true or false. Void ones count for nobody. So do those of the rival explanations, which are supposed to fail.
- **Base rate for the pattern**: how often the same reading moved the same way, by the same step and in the same number of days, from every earlier day on, whatever anybody thought. It is worked out when the thought is made and stored with it (`base`), so what happened later cannot colour it. With fewer than 14 such days it is unknown, and that expectation is left out of the comparison.
- **Brier score**: the mean of (chance - outcome) squared. 0 is perfect, 0.25 a coin toss.
- **Gate failure**: a brief the gate (`intel/osint/gate.py`) held, or one it let through and the owner marked as wrong in the situation room. The second kind counts as well, because it is the gate that missed it.

How often incidents of a kind happen in a region (`base_rates` in a thought, from `data/incidents.jsonl`) is kept beside this and is not the yardstick: it says how common a strike is, not whether an expectation about tanker aircraft was worth anything.

## Where the numbers are

`data/mind/state.json`, under `record.shadow`, after every run: `cycles`, `scored`, `brier`, `brier_of_base_rate`, `gate_failures`. They are numbers only.

## What is still missing before the rule can be tested

- No real model has run a cycle yet. The worker with the four steps has to be deployed, and the first linked event is expected around 15 January 2027. At one thought a day, 30 cycles take until the middle of February at the earliest.
- Condition 2 cannot be tested yet. The corpus runs with scripted models on every change. Running it with the real one is not built: each case takes up to four of the 16 calls a day.
- 30 cycles are the least, not enough by themselves: `scored` is the number that carries the comparison. With fewer than about 20 scored expectations a difference between the two Brier scores is mostly luck.

## Decisions

None.
