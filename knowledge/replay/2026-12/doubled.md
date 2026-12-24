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
