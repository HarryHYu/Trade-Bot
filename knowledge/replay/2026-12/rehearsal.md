# Dress rehearsal: the real trading code run through the past (24 Dec 2026)

**What it is.** Not a study of ideas but a test of the machine: the bot's own code (rules, readers, orders, stops, hedge, fees, borrowing, splits, daily report) is run minute by minute with a moved clock and recorded
prices, filings, trading halts and company numbers. The borrow list is invented (a quarter of the wild stocks cannot be borrowed, fees 40 to 120% a year), because nobody recorded the real one.

## Rules only, $100k, November 2025 to December 2026

| Period | Result | Worst fall |
|---|---|---|
| Nov 2025 to Jan 2026 | -1.3% | -2.1% |
| Feb to Apr 2026 | +5.0% | -1.8% |
| May to Jul 2026 | -1.5% | -5.6% |
| Aug to Oct 2026 | +6.4% | -1.7% |
| Oct to 22 Dec 2026 | +2.5% | -3.1% |

About +8.6% for the first twelve months, against +11.5% in the study (portfolio.md): the difference is stocks that cannot be borrowed. Cash, fees and positions agree with the orders.
Of 1,034 rule trades in the study every one the bot did not make has a reason (same stock already traded, not borrowable, company has cash, split in the last month, a closed-end fund, places full); one trade of
the bot was not in the study.

## What went wrong, and is fixed

- One short cost 2.5% of the account overnight (REPL): shorts of the new-shares rule now stay under 1.5% of the account.
- The first run's reader ideas took every place and blocked 163 later ones. Now 14 places, at most 8 for the kinds without a passed test (longs, shorts in calm stocks).
- **With one request in ten failing**, 190 trading passes broke off half way and 43 of 55 daily reports were lost. Now: three tries on two servers, a holding without a price keeps its last one and is not traded, each step stands
  alone. Same test afterwards: no broken pass, 55 of 55 reports. A whole day without any data: the same.
- The after-close scan gave up after 20 minutes of refusals. Now six tries over seven hours, and yesterday's list of stocks when today's does not come.
- A new-shares filing that arrives too late to short now still bans buying for 28 days.
- The daily message was several thousand characters long. Now about a third of a page; the long version is in the export and in Chat.
- Eight invented splits in stocks we held (1-for-25 to 4-for-1): profit the same to within $4.

## With the readers' recorded reads, 28 October to 22 December

| Places for the readers | Result | Worst fall | Daily swing | Reader shorts in volatile stocks |
|---|---|---|---|---|
| Old: 12, first come | +3.8% | -1.8% | 0.45% | 3 |
| First idea: 14, at most 6 longs | +0.9% | -2.4% | 0.54% | 15 |
| Only shorts | +2.2% | -2.3% | 0.53% | 20 |
| **Now live: 14, at most 8 longs and calm shorts** | +3.7% | -1.8% | 0.41% | 19 |

None of the differences is solid (39 days, |t| below 1.8). The first idea did worst because the room went to shorts in calm stocks, which lost to the index in every version and get positions more than twice as large; that kind
never passed a test. The choice rests on the tests, not on this table.

These reads were used before, so this says nothing about whether the readers are good; it shows how the places are used.

## Also looked at

- **Stocks that split in the last month** are skipped by the doubled and halted rules, 141 of the 165 trades that first looked unexplained. In the study they were no clear exception, on few cases (doubled since June 2021: -3.1% on 29 and +7.8% on 39, others
  +4.6% and +4.9%; halted: +6.5% on 29 and -0.3% on 38, others +5.8% and +1.1%; price table corrected on 24 December 2026). No reason to change it: a fresh split is also where price data is most often wrong.

## With honest trading costs (24 December, 02:43 UTC)

Until now the simulator took 0.05% on every fill plus commission. The studies behind the rules counted 0.6 to 1% for a round trip, because stocks that move 10% a day have wide spreads. A fill now costs 5% of a normal day's move (0.05% to 1%), and what a trade
reports as its result includes commission and borrowing. The rules alone, five periods, end of period for 100,000:

| | a (Nov-Jan) | b (Feb-Apr) | c (May-Jul) | d (Aug-Oct) | e (Oct-Dec) |
|---|---|---|---|---|---|
| before | 98,724 | 105,007 | 98,500 | 106,353 | 102,469 |
| honest costs | 98,514 | 104,560 | 98,408 | 106,014 | 102,074 |

With one request in ten failing, period d ends at 104,971 and nothing breaks. The repairs from the independent review change nothing in normal weeks: d and e end on the same cent with and without them.

## After the five reviews (24 December, 03:30 UTC)

| | a (Nov-Jan) | b (Feb-Apr) | c (May-Jul) | d (Aug-Oct) | e (Oct-Dec) |
|---|---|---|---|---|---|
| honest costs (above) | 98,514 | 104,560 | 98,408 | 106,014 | 102,074 |
| after the reviews | 98,463 | 103,835 | 98,084 | 104,928 | 101,597 |

The new numbers are lower and more honest. d and e were compared trade by trade: all of the difference comes from two repairs. The planned money is bought instead of the planned number of shares, so a short in a stock that gapped up overnight is no longer
too big (those shorts happened to win), and "five sessions" are five sessions in holiday weeks too.

**When things fail.** One request in ten failing: d ends at 106,063, no broken pass. Five long outages in each period, one of them a whole day: d 102,552, e 101,468, every daily report sent (65 of 65, 59 of 59). The 2,400 missing in d are shorts that could not
be opened on the day without data: SDEV had already lost half by the next morning and was dropped, XRPN was shorted a day late, MI not at all. That is the price of an outage, not a fault.

**One request in ten failing, four more patterns of failures** (period d, code before and after the last repairs): 105,103 / 103,781 / 104,385 / 104,481 after, 104,004 / 104,080 / 104,505 / 104,534 before. The average is the same (104,440 and 104,280);
which requests fail decides over a few hundred dollars either way, so the 106,063 above was luck.

## Without "doubled" (24 December, 08:30 UTC)

The same five periods with the code that only watches "doubled" (`doubled.md`):

| | a (Nov-Jan) | b (Feb-Apr) | c (May-Jul) | d (Aug-Oct) | e (Oct-Dec) |
|---|---|---|---|---|---|
| after the reviews (above) | 98,463 | 103,835 | 98,084 | 104,928 | 101,597 |
| "doubled" only watched, all halt lists there | 99,246 | 101,994 | 98,238 | 99,887 | 99,240 |

About -0.7% for the first twelve months, where the version with "doubled" made about +5.2%. That profit is not a reason to keep it: 2026 is one of the years the rule was found on, and it failed on the years it was not.
By rule, all five periods together (October is in d and e, so counted twice): new shares 26 trades, +3.2% each; insiders 27, -2.1%; **halted 85, -2.9% each, uncertain by 4 points either way**. The halt rule passed its test on June 2021 to September 2025 (+6.1%), but since
then the study has it at only +0.8% (183 cases), and here it lost. It is the year and not the machine: the study's arithmetic on the same trades (82, October counted once) gives -1.9%, and so does the bot, with the same 18 stops (where a stop is hit the bot loses 58%, the study 53%). That is not enough to drop the rule and too much to forget: it stays at the small size, and its 30 closed live trades decide. **Expect the rules to earn little or nothing in a year like this one.**

## When a source says "OK" and sends nothing (24 December, 08:55 UTC)

After the empty halt lists a reviewer asked every source the same question: what does the bot make of an answer that is empty or breaks off? Eight of them were taken as facts: a chart without days ("no split", "no dividend", "nothing traded"),
a price without its currency (won read as dollars turned $10,000 into $709,159 in a trial), a price of zero (a position sold for nothing), half a list of companies or of shares to borrow, a filing's empty index page, company numbers with nothing in them, and one leg of an option pair.
Now each of them counts as "no answer yet" and is asked again (`tests/test_empty_answers.py`).

The five periods with good answers: the same trades, except one more in August (WYHG: exactly 14 days after its first halt, where the bot had counted to the minute). With one answer in ten hollow, August to October: every trade it makes is one the rules would make, some of them a pass later. The old code
had made shorts that the cash rule forbids, because "no numbers" was read as "little cash".
An idea whose price is missing at the moment it is opened used to be left out of the ledger; it is now written down on a later pass.

## With invented model answers (29 December, 01:30 UTC)

Until now the rehearsals ran the trading code only; every model was switched off. This time each model call got a random answer in its own form, one in twenty of them broken, and the costs were booked. 29 and 30 December, 06:50 to 22:40: about 700 calls a day, 74 and 82 finds, 27 and 31 ideas, 4 and 5 orders filled. **No error of our own**; every failure in the log is an invented one, and none of them lost an idea or stopped a run.
The money limits were not tried: an empty database hands the whole month's budget to its last days, so nothing ever ran out. So 30 December ran once more with a January day's $17.26: **the half-hourly ranking (7% of the day, 4 cents a call by now, 32 calls a day) was out of money at 08:00 UTC and nothing was ranked while New York traded; the emergency check hung on the same share and would have gone silent with it.** Repaired the same night: 9%, given out in four parts over the day, and the emergency check runs on the day's money. (The invented costs of a ranking were 10 cents in that run, so it ran dry sooner than the live bot would have; at the real 4 cents it would have been about 30 rankings, the last around 15:00.)
It looked as if finds never got an order ("the account would be 65 to 81% full"). That was the rehearsal's own doing: it holds ten positions of $400. The real account is 37% full.
Three days in one go (28 December 22:30 to 31 December 23:30, 773 steps): no error of our own, the time stop of 31 December and three changes of the market hedge went as planned.
The program is now in the repo: `scripts/rehearsal/`.
