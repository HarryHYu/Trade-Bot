# Eight lessons from the lessons bank, tested together

Written on 24 December 2026 before any of the eight was looked at. The bank (`knowledge/movers/`) holds 43 lessons, nearly all from one single case, and three models read them on every call. These eight say something general that prices and filings since 2022 can answer.

**The same for all.** First stretch January 2022 to 26 September 2025, second stretch October 2025 to December 2026. Result = return from the open of the entry session to the close of the last session held, less the average of stocks alike in size and volatility on the same day. Cases of one week count as one group for t. Unless said otherwise: stock at $5+ trading $20M+ a day, entry at the open of the first session after the filing, one case per stock in 20 sessions.

**The rule for all.** Eight questions at once give a false hit easily, so t must be 2.7, not 2.
- Holds: average in the lesson's direction, at least 1% in size, t of 2.7 or more in the first stretch, and the same sign in the second. The lesson stays, with its number.
- Turned round: the same the other way.
- Fewer than 40 cases in the first stretch: undecided, the lesson says "untested, few cases".
- Anything else: says nothing by itself. The lesson says so.

Each test is written twice, by two agents who do not see each other's work. If the averages differ by more than 0.3 points or the verdicts differ, the reason is found before anything is published.

| | The lesson | The test | Lesson's direction |
|---|---|---|---|
| 1 | When the closest peers cut or miss, look for the same in a company that reports later (RH and MillerKnoll, THOR and Winnebago, D.R. Horton and Hovnanian) | Every results day (8-K item 2.02). Relatives: the ten stocks whose daily returns less the median stock's ran most alike over the 120 sessions before, share classes of one company left out. At least two of them must have had a results day in the 30 sessions up to two sessions before the news. Their average reaction (reaction-day return less the median stock's, divided by the usual swing). Lowest fifth of the quarter = peers did badly. Enter at the open of the last session before the news, hold 5 | Lowest fifth falls. The highest fifth (rises) is shown beside it and judged by the same rule |
| 2 | "It also fell 22.5% on its December 2025 report": a stock reacts to the same quarter's results as it did a year before | Every results day with another 350 to 380 days earlier. That reaction, same unit. Lowest and highest fifth of the quarter. Enter at the open of the last session before the news, hold 5 | Lowest fifth falls, highest rises |
| 3 | A merger that closes with many new shares: supply overhang for two weeks | 8-K with items 2.01 and 3.02 in one filing. $1+ and $2M+ a day. Hold 10. Beside it: item 2.01 without 3.02 | Falls |
| 4 | An earlier one-day crash, then a multiple of the low: never buy | One day of -60% or worse in the last 500 sessions, and the close is for the first time three times the lowest close since. $1+ and $2M+ a day. Enter at the next open, hold 20 | Falls |
| 5 | Fade a one-day surge in a very large stock | A day of +15% or more in a stock trading $500M+ a day on average before. Enter at the next open, hold 5. Beside it: +20% or more | Falls |
| 6 | Keep a list of companies known to be for sale | First 8-K in twelve months with the words "explore strategic alternatives". $1+ and $2M+ a day. Hold 20. Beside it: 60 sessions | Rises |
| 7 | A crushed stock with a new chief executive before its next results | 8-K with item 5.02 and the words "new Chief Executive Officer", the stock at least 40% below its highest close of the 250 sessions before. Enter at the open of the last session before its next results day (within 120 sessions), hold 5 | Rises |
| 8 | After a rejection by the FDA, watch for a second leg down | First 8-K in twelve months with the words "received a complete response letter". $1+ and $2M+ a day. Enter at the open after the first session that could react, hold 20. Beside it: 5 sessions | Falls |

Not tested: lessons about one named company, product or date; lessons that say where to look (a register, a calendar, a press page) without saying which way the price goes.

## Result (24 December 2026)

Sixteen agents, two for each test, none saw another's work. Verdicts agreed in all eight. One pair differed by 0.37 points (test 3), and the reason was a mistake in the shared price table: for 2022 to 2025 it did not know the share mergers of 2026, so 549 stocks looked too expensive. The numbers below are with the corrected table.

| | 2022 to September 2025 | Since October 2025 | Verdict |
|---|---|---|---|
| 1 Peers did badly / well | +0.1% / +0.2% (2,800 each, t 0.3 and 1.1) | +0.1% / +0.6% (1,229 each, t 0.4 and 1.7) | says nothing |
| 2 Same quarter a year ago bad / good | +0.1% / +0.3% (2,900 each, t 0.4 and 1.6) | +0.8% / -0.3% (1,550 each, t 3.0 and -0.7) | says nothing |
| 3 Merger closed with new shares, 10 sessions | **-5.8%** (220, t -4.4) | **-5.7%** (151, t -4.3) | **holds** |
| 3 beside it: closed without new shares | -0.2% (788, t -0.5) | -0.6% (439, t -1.2) | |
| 4 Crash of 60% once, then three times the low, 20 sessions | **-19.7%** (96, t -4.9) | **-23%** (75 to 76, t -6.2) | **holds** |
| 5 +15% in a day, very large stock | +1.4% (247, t 1.5) | -2.0% (200, t -1.8) | says nothing |
| 6 "Explore strategic alternatives", 20 sessions | +1.9% (181, t 1.7) | +4.4% (118, t 2.8) | says nothing |
| 7 Crushed stock, new chief executive | -2.5% (20) | -9.7% (5) | too few |
| 8 After an FDA rejection, 20 sessions | +10.2% (17) | +3.4% (8) | too few, and no second fall |

All sixteen scripts ran again on the final price table (`price_table.md`, second part): no verdict changes, and nothing in the table moves by more than 0.7 points. Where the two agents' numbers were equal they still are; in test 1 they differ as before, because each chose its cases a little differently. The details below are from the run before.

To be careful with:

- **Test 3** is mostly the new shares, not the merger: new unregistered shares without a merger fall too (-2.9% and -4.6%), which the bot has traded as a rule since December. Blank-cheque mergers fall most (-12 to -16%); without them -3.6% (171) and -4.5% (133). In stocks at $5+ and $20M+ a day -3.1% (72, t -1.9) and -4.1% (73, t -2.5). A lesson with a number, not a new trade.
- **Test 4** is mostly the jump, not the old crash. Those that had doubled within five days: -28% and -35%; the others -11% (45) and -2% (27). Stocks that doubled without an earlier crash fall almost as much (-20% and -25%), which was a rule of the bot's until 24 December 2026 and is only watched since. Without the cap on single results the first stretch has t -2.6, just short.
- **Test 6** did not ask what it meant to: in 144 of 181 cases the words stood only in a contract attached to the filing. Where they stood in the text itself: 37 cases, +1.5%, t 0.4.
- **Test 2** since October 2025 points the other way (t 3.0). One stretch only, so nothing.
- Stocks that have left the market are missing from the prices. For 3 and 4 the truth is probably worse than the table.

Scripts: `scripts/bank_1.py.txt` to `bank_8.py.txt`.

The bank was sorted at the same time: 41 lessons (not 43). 30 of the 40 in `knowledge/movers/` are now shown to the models, reworded so that they fit any company, with the number where there is one. Ten are left out: they repeat another, stand in the instructions already, or were refuted. The last one stands in `external_factors.md`.
