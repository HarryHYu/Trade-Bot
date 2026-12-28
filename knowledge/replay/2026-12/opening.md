# Is the opening a good moment to buy?
28 December 2026. Rule and guess written first.

**Why asked.** Every order of the bot goes out at the opening after the decision. ALM jumped 4% at the opening of 28 December, was bought at 9.88 and stood at 9.20 five minutes later. One case, so it was counted: all US shares since 2018 ($5+, $2M+ a day), opening to
close of the same day, against the average share of the same wildness that opened without a jump.

| jump at the opening (without the market's) | calm (under 3% a day) | 3 to 6% | wild (6%+) | wild, ten sessions from that close |
|---|---|---|---|---|
| +1 to +3% | -0.1% | 0.0% | -0.1% | -0.2% |
| +3 to +8% | -0.1% | -0.1% | -0.3% | -1.5% |
| **over +8%** | -0.3% | -0.2% | **-1.7%** (4,390, t -6.1; both halves) | **-6.6%** (t -8.8) |
| -3 to -8% | +0.1% | +0.4% | +0.3% | -2.1% |
| under -8% | +0.4% | +0.3% | -0.7% | -7.2% (t -10.7) |

- **The opening is fine.** A jump of 3 to 8%, as with ALM, costs 0.1 to 0.3% by the evening, less than the 1% asked for. Waiting for the close would earn nothing. (Guess: 0.7% in wild shares.) With fresh news the numbers are smaller still.
- **One bucket passes:** a wild share that opens more than 8% up. It loses 1.7% by the close and goes on losing, so waiting does not help either: the purchase is dropped (`no_long_after_gap_pct`). Part of the -6.6% comes from these shares being the wildest of
  their class; the 1.7% on the first day hardly.
- Dead companies are missing, so the truth for wild shares is a little worse.

Script: `score_opening.py.txt`.
