# Stocks that double within five days

**The price table was corrected on 24 December 2026.** Stocks that merged their shares after the price files ended had been shown many times too dear, so some that really cost under $5 passed the $5 filter: just the ones that fell later.
Every number below that rests on it is computed again. **The short no longer passes its fixed test on 2015 to 2021** (+3.3% a trade, t 1.4; the mark was 2), so since 24 December 2026 the bot only watches it. The warning against buying holds in every period.

**Found** (24 Dec 2026) on daily prices of about 5,400 US stocks, June 2021 to December 2026: 27 price patterns looked at, entry at the next open, five sessions, against stocks of the
same size and wildness ($5+, $20M+ traded a day on average over the 20 sessions before entry).

| Pattern | to end 2023 | 2024 on |
|---|---|---|
| up 100%+ in 5 sessions | -11.8% (168 cases) | -12.3% (464) |
| up 50 to 100% in 5 sessions | -3.1% (380) | -3.4% (839) |
| up 50%+ in one day | -8.5% (193) | -10.6% (435) |
| up 25 to 50% in one day | -2.0% (409) | -2.9% (938) |
| down 50%+ in one day | -6.1% (33) | -13.1% (57) |
| calm stock up or down 10% in a day | +0.4, 0.0 | +0.1, 0.0 |

These numbers cap single moves at 60%. As a real short (nothing capped, 1% fees, borrowing at 50 to 150% a year, stop at +50%) only the first line still pays: +4.5% a trade on 644 cases
(t 3.0, 64% won, worst -130%). The others make about nothing after costs. So: **not buying** after such jumps is sound; **shorting** makes sense only after a double, and
only if the shares can really be borrowed, which prices cannot tell us.

Drift after results was tested as well (13,500 results, by size of the first reaction, 5, 10 and 20 sessions): nothing that shows up in both halves.

## Test on unseen years, fixed before the data was downloaded

**January 2015 to May 2021.** Short at the open after a close at least double the close five sessions before; price $5+ at the time; $20M+ average traded over the 20 sessions before entry; one
case per stock per ten sessions; stop at +50% (filled at the open if it opens above); out at the fifth close; 1% fees; borrowing at 150% a year, or 50% if the stock already traded $20M+ a day before the
run; SPY as hedge. **Passes if** the mean is above zero with t above 2 and at least 5 of the 7 calendar years are positive. If it passes, it goes live only for stocks that
Interactive Brokers lists as available to borrow, at the smallest size and with the listed fee.

The new-shares rule gets the same extra years (January 2015 to December 2021), unchanged, as a third look; it stays unless the mean there is above zero.


## Result (24 Dec 2026, with the corrected price table): NOT PASSED

January 2015 to May 2021: **254 cases, +3.3% a trade after costs, t 1.4, 65% won**, five of seven years positive (2015 +3, 2016 -6, 2017 +4, 2018 +3, 2019 +10, 2020 +6, 2021 -2). Two of the three marks are met, t above 2 is not. Worst trade
-82%. Against stocks of the same size and wildness: -9.7%, a little less than in the later years. Holding 10 sessions was no better (+2.5%).

With the first table this read 325 cases, +4.95%, t 2.5, six of seven years, passed. About 80 of those cases dropped out, nearly all because the stock really cost under $5, and they had made +11% each.
By the rule above the short should not have gone live. A reviewer who computed the test from the rules alone, without seeing the code, gets the same (254 cases, +3.3%, t 1.45), and a fail in all 25 mixes of $4 to $6 and $15M to $25M. What is left for it is the period it was found on, picked from 27 patterns.

**What happens now:** no more orders from it (`trade: false` in `config/strategy.yaml`). Every case is still written down, once in 14 days per stock, and scored like a rejected idea, and a doubled stock that was also halted can still be shorted
under the halt rule (`halts.md`), which passed its own test. The short comes back only if the test years and the new cases from 25 December 2026 on together reach t above 2; looked at in July 2027 and January 2028, not more often. For that count use the study's own trade (five sessions, stop at +50%), not the ten-session score of rejected ideas, and look at cases without shares to borrow separately (`reason`).

**The doubt that prices cannot settle:** by how much the stock traded a day *before* its run, the trade made +5.4% under $5M (126 cases, t 1.9), -1.6% at $5M to $20M (51) and +3.0% above $20M (77, t 0.6). So most of it
comes from the smallest stocks, which are the hardest to borrow. Whether real shares were available then is not in any free data.

**Built** (`src/tradebot/scan.py`; as it traded until 24 December 2026, the looking and the writing down go on): after each close every US-listed stock is looked at once. A double was shorted at the next open only if Interactive Brokers' list shows shares to borrow at 200% a year or less,
with a stop at +50%, for five sessions, at about 1.5% of the account, at most five at a time. The ones that cannot be borrowed are tracked on paper, to see how much of the edge is out of reach.
**How it was to be judged:** after 30 live trades the average must be above zero after costs, or it goes. Expect two or three a week and some losses of 50% or more of the position.

## How long does it last? (24 Dec 2026)

Against stocks of the same day, volatility and size, one case per stock in 20 sessions:

| | Sessions 1 to 5 | Sessions 6 to 20 |
|---|---|---|
| Doubled, 2015 to May 2021 | -9.5% (249, t -4.9) | -7.7% (t -4.0) |
| Doubled, June 2021 to Sep 2025 | -12.5% (419, t -7.8) | -14.3% (t -7.9) |
| Doubled, since | -14.6% (218, t -6.4) | -15.8% (t -6.9) |
| Halted, June 2021 to Sep 2025 | -13.0% (321, t -8.0) | -14.0% (t -8.5) |
| Halted, since | -10.4% (169, t -3.6) | -19.2% (t -7.9) |
| New shares, 2015 to 2021 | -3.2% (160, t -2.5) | -4.1% (t -2.5) |
| New shares, 2022 to Sep 2025 | -3.3% (290, t -2.7) | -8.2% (t -5.2) |
| New shares, since | -6.0% (190, t -3.9) | -5.9% (t -2.9) |

(The halted rows are the ones that closed up.) So nobody buys any of the three for 28 days instead of 7. The rule for the longer ban, t of -2 or lower in every older period, was written down before the 2015 to 2021 numbers were
looked at.

**Holding the shorts longer does not pay.** With the live stop, costs and borrowing, 10 sessions make +1.8, +4.4 and +6.6% on doubled stocks against +2.9, +4.1 and +6.4% for five, and 20 sessions less: the fall goes on, but so do the
borrowing bill and the squeezes. It stays at five sessions, which frees the place for the next one.

**Does the ban change the readers?** No. Of the 550 long trades both readers agreed on in the three unseen sets, none was in a stock under one of these bans. It guards against a rare mistake; it does not improve the average.

## Is the stop at +50% right? (24 Dec 2026, 04:50 UTC; the rule below was written before the numbers were looked at)

**Why.** In the dress rehearsal (August to December 2026) seven doubled stocks were stopped out at -52 to -89%, and six of them stood lower ten sessions later. Seven cases prove nothing, and a short without a stop has no worst case.
**Look.** The same trades as above (doubled 2015 to May 2021, June 2021 to September 2025, since; halted in the last two), next open to fifth close, 1% fees, borrowing at 150% a year, with a stop at +30, 50, 75, 100, 150% or none.
**The stop is changed only if** another one earns more per unit of tail loss (average result divided by the average of the worst 5% of trades) than +50% in all five groups, and earns more per trade in all five. The position would then shrink so that the worst 5% cost the account the same as now.

**Result: +50% stays.** Average a trade, and in brackets the average per 100 lost in the worst 5% of trades (`score_stops.py.txt`). Computed again with the corrected price table; a slip in the script, which left out later doubles of stocks that had already doubled before June 2021, is repaired too:

| | cases | +30% | **+50%** | +75% | +100% | +150% | none | worst without a stop |
|---|---|---|---|---|---|---|---|---|
| Doubled, 2015 to May 2021 | 254 | +3.6 (10) | **+2.5 (4)** | +0.8 (1) | +1.8 (2) | +2.6 (2) | +4.5 (4) | -231% |
| Doubled, June 2021 to Sep 2025 | 430 | +3.3 (9) | **+3.4 (6)** | +4.1 (5) | +4.9 (5) | +4.5 (3) | +4.3 (3) | -1,453% |
| Doubled, since | 221 | +2.6 (6) | **+4.8 (9)** | +3.6 (5) | +2.8 (3) | -0.2 (0) | +7.3 (4) | -671% |
| Halted, June 2021 to Sep 2025 | 324 | +4.5 (12) | **+5.7 (10)** | +6.1 (8) | +6.2 (6) | +6.0 (4) | +8.8 (10) | -164% |
| Halted, since | 179 | -0.4 (-1) | **+0.2 (0)** | -1.2 (-1) | -3.8 (-4) | -6.2 (-3) | -0.5 (0) | -671% |

No other stop is better in all five. Wider ones earn a little more in quiet years and much less since 2025; without one, a single trade lost fourteen times its stake. That most stopped stocks fall in the end is true and of no use: the few that do not are the ones that ruin a short seller.
**A trap for the reviews:** the scorecard measures ideas over ten sessions without a stop, so it will always make these rules look better (+35% an idea) than their trades (+5%). Judge the rules by their trades.
