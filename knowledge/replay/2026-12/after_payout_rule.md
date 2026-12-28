# Do shares rise before ANY big cash dividend, not only a one-time one? Written 28 December 2026, 19:35 UTC, before anything is computed
Why: the first long rule that passed (special dividends) lives on a last day everybody can see. Nine cases a year. If the same holds for every large dividend (oil, shipping, lenders, yearly payers), there would be hundreds, without borrowing anything, for the nine tenths of the account that do nothing.
EVENT: a US-listed share (price table, 2 Oct 2017 to 24 Dec 2026) loses a cash dividend of X% of its last close on day E (read off the adjusted against the plain close). Companies name the day 10 days or more before (law and exchange rules), so the buyer five sessions earlier knows it. That is a fact about rules, not checked paper by paper.
TRADE: buy at the opening of the 5th session before E, sell at the last close before E. Price $5, $2M a day. Against the 40 shares most alike (swing, turnover, last month) and beside it SPY and IWM.
MAIN: dividend of 3% to 25% of the price. BESIDE IT, only to look: 1.5 to 3%, 0.5 to 1.5% (should be near nothing), 10 sessions before, 3 before, and five sessions after E (short).
PASS: +0.7% in five sessions (costs of a round trip about 0.2 to 0.4%), t 2.7 with weeks as one group, 100 cases, both halves (1 July 2024) above zero.
MY GUESS: +0.6%, t 2.5: just fails, because regular payers are no surprise.
RESULT (19:25): 1,309 cases, -0.01%, t -0.1: FAILED, clearly. A known last day alone does nothing. What passed with one-time dividends is the surprise, not the queue before the day.
SEEN BESIDE IT, not asked for: from the opening of day E, five sessions: -1.0% (1,355 cases, t -4.8, both halves) for 3 to 25%, -0.5% for 1.5 to 3% (4,639, t -5.4).

# After the payout: do shares fall behind in the week after a big dividend? Written 28 December 2026, 19:26 UTC, before a single price of the older years is loaded
SEEN (October 2017 to December 2026, the find itself, not a test): from the opening of the first day without the dividend, five sessions, against the 40 most alike: -1.0% after dividends of 3 to 25% (1,355 cases, t -4.8; -1.2 and -0.7 in the halves), -0.5% after 1.5 to 3% (4,639, t -5.4). Day by day: +0.3% over the night, then about -0.25% on each of the first four days, then nothing.
WHY it could be so: some buy only to be paid and sell right after; nobody new has a reason to come in that week.
FRESH YEARS: January 2004 to September 2017, US-listed shares of today's list (companies that vanished are missing; that makes a short look worse, not better).
RULE: the share loses a cash dividend of 3 to 25% of its last close on day E. Sell short at the opening of E, buy back at the close of the fifth session. $5, $2M a day. Against the average of SPY and IWM (MAIN), and against the 40 most alike.
PASS: -0.6% on both measures, t 2.7 with weeks as one group, 300 cases, both halves (1 January 2011) below zero.
BESIDE IT: 1.5 to 3%; without closed-end funds and lenders (names); only $5M a day and more.
MY GUESS: -0.6%, t 2.5. It passes in one measure and just fails in the other.
WHAT MUST BE TAKEN OFF: spread twice (0.1 to 0.3%), borrowing (a few hundredths of a per cent for five days in most, more in a few). So below 0.5% it is worth nothing as a trade; it would then still tell us when NOT to buy.
RESULT (19:32): 1,222 cases, -1.06% against SPY and IWM (t -6.4; -1.28 before 2011, -0.87 after), -1.17% against alike (t -7.3): PASSED in both measures. 1.5-3%: 3,822 cases, -0.71% (t -6.9), -0.84% (t -9.3).
SEEN AFTERWARDS (19:45): payout days between 26 December and 3 January do NOT work: 2004-17 +0.6% (80), 2017-26 +0.2% (120), both spans alike. All other parts of the year do. So the rule leaves the turn of the year out, and nothing is traded on 31 December 2026.

# The same week after the payout, abroad. Written 28 December 2026, 19:38 UTC, before anything is computed there
Tables already loaded for older tests: Hong Kong, Australia, Nordic countries, about 2014 to 2026 (shares that still trade).
RULE as at home: dividend of 2.5 to 25% of the last close, short at the opening of day E, out at the opening of the sixth session (E+5). Average turnover of 20 sessions at least HK$10M, A$1M, 5M crowns or 0.5M euro (one number for the mixed table: 5M in its own money). Against the average of all shares in that table that pass the same turnover and have no dividend in those days.
PASS for each market: -0.7%, t 2.7 with weeks as one group, 150 cases, both halves (cut 1 January 2021) below zero.
MY GUESS: Australia -0.6 (its tax credits make people hold 45 days, so perhaps nothing), Hong Kong -0.8 passes, Nordics -0.3.
RESULT (19:35): Australia PASSED (1,178 cases, -0.85%, t -6.1, halves -0.65 and -1.02; 1.5 to 2.5%: 1,635 cases, -0.68%, t -5.5). Hong Kong FAILED the mark by a little (2,730, -0.62%, t -4.5; and everything there happens on the first day: from the first close nothing). Nordics FAILED (779, -0.42%, t -2.2, since 2021 nothing).
CALENDARS: stockanalysis.com and marketindex.com.au forbid robots in their terms: not used. nasdaq.com does not answer. So the dates must come from first-hand papers: the company's 8-K in the US, the exchange notice "Dividend/Distribution" in Australia.

# Can the bot earn it with the dates it finds by itself? Written before any older paper was loaded (28 Dec 2026, 19:50 UTC)
Seen in July 2025 to December 2026: large payouts found by the bot's reader lagged only 0.2% (95), those it missed about 2%.
Test: US home companies that file 8-Ks, payout 2.5-25%, $5, $5M a day, ex-day from January 2018 to June 2025, without 26 December to 3 January. All their 8-Ks of the 75 days before are read with the bot's own reader
(src/tradebot/payouts.py as it stands now) the way the bot reads them.
FOUND = the reader names that record day (the amount may be off, as it would be live, if it still says 2.5% or more), or the share has the habit (last session of March, June, September for the third time running).
Pass: FOUND cases average -0.6% or less against SPY/IWM in five sessions (opening of the ex-day to opening of the sixth), t -2 or stronger, both halves (before and from 2022) negative,
and still -0.4% or less without the 5% best cases for a short. Fail: the rule is only written down (trade: false), nothing is shorted.
Addendum, 20:12 UTC, before any score: until 27 May 2024 US trades settled in two days, so a share went without its dividend one session BEFORE the record day; since then on the record day itself. The papers name the record day; the test turns it into the
ex-day with the rule of its time (last session on or before the record day, one earlier until 27 May 2024). The habit is counted the same way: record day = last session of the quarter, three times running. Measured with "o5" (opening of the ex-day to the opening of the sixth session, against the index), before costs.
