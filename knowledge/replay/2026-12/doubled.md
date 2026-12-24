# Stocks that double within five days

**Found** (24 Dec 2026) on daily prices of about 5,400 US stocks, June 2021 to December 2026: 27 price patterns looked at, entry at the next open, five sessions, against stocks of the
same size and wildness ($5+, $20M+ traded a day on average over the 20 sessions before entry).

| Pattern | to end 2023 | 2024 on |
|---|---|---|
| up 100%+ in 5 sessions | -11.3% (178 cases) | -13.1% (534) |
| up 50 to 100% in 5 sessions | -3.4% (408) | -3.8% (912) |
| up 50%+ in one day | -8.5% (208) | -11.1% (501) |
| up 25 to 50% in one day | -2.7% (423) | -3.3% (995) |
| down 50%+ in one day | -5.8% (39) | -15.6% (77) |
| calm stock up or down 10% in a day | +0.4, 0.0 | +0.1, 0.0 |

These numbers cap single moves at 60%. As a real short (nothing capped, 1% fees, borrowing at 50 to 150% a year, stop at +50%) only the first line still pays: +4.9% a trade on 724 cases
(t 3.4, 65% won, worst -130%). The others make about nothing after costs. So: **not buying** after such jumps is sound; **shorting** makes sense only after a double, and
only if the shares can really be borrowed, which prices cannot tell us.

Drift after results was tested as well (13,500 results, by size of the first reaction, 5, 10 and 20 sessions): nothing that shows up in both halves.

## Test on unseen years, fixed before the data was downloaded

**January 2015 to May 2021.** Short at the open after a close at least double the close five sessions before; price $5+ at the time; $20M+ average traded over the 20 sessions before entry; one
case per stock per ten sessions; stop at +50% (filled at the open if it opens above); out at the fifth close; 1% fees; borrowing at 150% a year, or 50% if the stock already traded $20M+ a day before the
run; SPY as hedge. **Passes if** the mean is above zero with t above 2 and at least 5 of the 7 calendar years are positive. If it passes, it goes live only for stocks that
Interactive Brokers lists as available to borrow, at the smallest size and with the listed fee.

The new-shares rule gets the same extra years (January 2015 to December 2021), unchanged, as a third look; it stays unless the mean there is above zero.


## Result (24 Dec 2026): PASSED

January 2015 to May 2021: **325 cases, +4.95% a trade after costs, t 2.5, 68% won**, six of seven years positive (2015 +3, 2016 -1, 2017 +8, 2018 +5, 2019 +8, 2020 +8, 2021 just above zero). Worst trade
-82%. Against stocks of the same size and wildness: -11.3%, the same as in the later years. Holding 10 sessions was no better (+3.6%).

**The doubt that prices cannot settle:** by how much the stock traded a day *before* its run, the trade made +8.7% under $5M (167 cases), -1.0% at $5M to $20M (69) and +2.5% above $20M (89, t 0.6). So most of it
comes from the smallest stocks, which are the hardest to borrow. Whether real shares were available then is not in any free data.

**Built** (`src/tradebot/scan.py`): after each close every US-listed stock is looked at once. A double is shorted at the next open only if Interactive Brokers' list shows shares to borrow at 200% a year or less,
with a stop at +50%, for five sessions, at about 1.5% of the account, at most five at a time. The ones that cannot be borrowed are tracked on paper, to see how much of the edge is out of reach.
**How it is judged:** after 30 live trades the average must be above zero after costs, or it goes. Expect two or three a week and some losses of 50% or more of the position.

## How long does it last? (24 Dec 2026)

Against stocks of the same day, volatility and size, one case per stock in 20 sessions:

| | Sessions 1 to 5 | Sessions 6 to 20 |
|---|---|---|
| Doubled, 2015 to May 2021 | -11.2% (317, t -6.4) | -7.3% (t -4.7) |
| Doubled, June 2021 to Sep 2025 | -13.2% (497, t -8.9) | -15.7% (t -9.7) |
| Doubled, since | -14.7% (218, t -6.4) | -15.8% (t -6.9) |
| Halted, June 2021 to Sep 2025 | -13.9% (330, t -8.4) | -14.5% (t -9.0) |
| Halted, since | -10.4% (165, t -3.6) | -19.0% (t -7.7) |
| New shares, 2015 to 2021 | -3.6% (205, t -3.1) | -4.2% (t -2.9) |
| New shares, 2022 to Sep 2025 | -3.5% (354, t -2.8) | -10.8% (t -7.5) |
| New shares, since | -6.0% (190, t -3.9) | -5.9% (t -2.9) |

(The halted rows are the ones that closed up.) So nobody buys any of the three for 28 days instead of 7. The rule for the longer ban, t of -2 or lower in every older period, was written down before the 2015 to 2021 numbers were
looked at.

**Holding the shorts longer does not pay.** With the live stop, costs and borrowing, 10 sessions make +3.2, +5.4 and +6.6% on doubled stocks against +4.9, +4.7 and +6.4% for five, and 20 sessions less: the fall goes on, but so do the
borrowing bill and the squeezes. It stays at five sessions, which frees the place for the next one.

**Does the ban change the readers?** No. Of the 550 long trades both readers agreed on in the three unseen sets, none was in a stock under one of these bans. It guards against a rare mistake; it does not improve the average.

## Is the stop at +50% right? (24 Dec 2026, 04:50 UTC; the rule below was written before the numbers were looked at)

**Why.** In the dress rehearsal (August to December 2026) seven doubled stocks were stopped out at -52 to -89%, and six of them stood lower ten sessions later. Seven cases prove nothing, and a short without a stop has no worst case.
**Look.** The same trades as above (doubled 2015 to May 2021, June 2021 to September 2025, since; halted in the last two), next open to fifth close, 1% fees, borrowing at 150% a year, with a stop at +30, 50, 75, 100, 150% or none.
**The stop is changed only if** another one earns more per unit of tail loss (average result divided by the average of the worst 5% of trades) than +50% in all five groups, and earns more per trade in all five. The position would then shrink so that the worst 5% cost the account the same as now.

**Result: +50% stays.** Average a trade, and in brackets the average per 100 lost in the worst 5% of trades (`score_stops.py.txt`):

| | cases | +30% | **+50%** | +75% | +100% | +150% | none | worst without a stop |
|---|---|---|---|---|---|---|---|---|
| Doubled, 2015 to May 2021 | 325 | +4.0 (11) | **+4.3 (8)** | +3.4 (4) | +3.2 (3) | +4.3 (3) | +5.8 (6) | -231% |
| Doubled, June 2021 to Sep 2025 | 449 | +3.8 (9) | **+4.2 (7)** | +5.0 (6) | +5.8 (5) | +5.9 (4) | +5.7 (3) | -1,453% |
| Doubled, since | 203 | +3.0 (7) | **+5.4 (10)** | +4.2 (5) | +3.0 (3) | -0.1 (0) | +6.3 (3) | -671% |
| Halted, June 2021 to Sep 2025 | 351 | +4.7 (12) | **+6.2 (11)** | +6.9 (9) | +7.0 (7) | +7.1 (6) | +9.7 (12) | -164% |
| Halted, since | 179 | -0.4 (-1) | **+0.2 (0)** | -1.2 (-1) | -3.8 (-4) | -6.2 (-3) | -0.5 (0) | -671% |

No other stop is better in all five. Wider ones earn a little more in quiet years and much less since 2025; without one, a single trade lost fourteen times its stake. That most stopped stocks fall in the end is true and of no use: the few that do not are the ones that ruin a short seller.
**A trap for the reviews:** the scorecard measures ideas over ten sessions without a stop, so it will always make these rules look better (+35% an idea) than their trades (+5%). Judge the rules by their trades.
