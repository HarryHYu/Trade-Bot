# Tuning log
Every change made by a review shift: date | change | evidence | expected effect | how to judge it next time.

- 2026-11-28 | Regime filter: trades against SPY's 50-day trend get half size (config/risk.yaml regime) | Oct 27-Nov 27: all
  longs lost in a falling tape; short ideas were the best | fewer/lighter losing longs in downtrends | compare average R of
  against-trend vs with-trend trades after 20+ trades.
- 2026-11-28 | Watch theses re-checked by Opus after 5 days (brain.recheck_watch) | BRBR +73% sat on watch with a dated trigger |
  watch ideas whose trigger fired become trades | count re-checks that turned into trades and their outcome.
- 2026-11-28 | Rejected ideas paper-tracked at every stage (haiku, sonnet, opus, risk) | owner request; skipped ideas beat traded
  ones last month | know which stage throws away winners | REPORT "Rejected ideas" by stage after 2-4 weeks.
- 2026-11-28 | Opus research checks: 'noticed' compares the move since public data first showed and broker targets; 'reaction'
  treats binary events by their record and dated catalysts with strong leading data as setups | judgement pass: TBLD
  (sell-the-news), CAPR (skewed FDA), TTWO (dated launch) | fewer longs bought after the data is priced; directional stances
  on skewed binaries | re-judge similar cases in 4 weeks via 'Calls that teach the most'.
- 2026-11-28 | Movers bank seeded with 10 judged moves; digest fed to Sonnet, Opus and the explorer director | judgement pass |
  the swarm flags early signs (self-help guidance, controlled-company deals, DC/ERP cutovers, neocloud financing) | count
  dossiers/theses citing a movers-bank pattern and their outcomes.
- 2026-11-28 | Fast lane OFF; Opus daily cap counts only Sonnet-shortlisted research; tradability floor before Opus (price >= 1,
  ~$2M+/day traded, no repeat within 5 days; filtered ideas paper-tracked as stage "filter"); evaluator every 30 min and told
  about recent rejections | first export: 452 Haiku flags -> 66 Sonnet picks -> 12 Opus theses, ALL from the fast lane, all
  watch-tier untradable micro-caps (BZAI researched 6x, VIVK 4x); 0 full research runs, 0 trades; fast lane used up the cap |
  Opus researches Sonnet's picks; theses on tradable names; first paper trades | next export: count research vs research_fast
  calls, theses by tier, trades opened.
- 2026-11-28 | Emergency lane back ON, Sonnet-gated: urgent Haiku flags (last 2h, priority >= 0.25) -> tradability filter ->
  one batched Sonnet "is this a genuine emergency?" check every 3 min -> Opus fast research (max 4/day, small size);
  non-emergencies stay in the normal queue; emergency picks scored as source "sonnet_emergency" | owner request; the
  Haiku-only lane wasted all Opus research on micro-cap filings | fast reaction to real breaking news without junk |
  emergency runs per day, their tiers, and the outcome of emergency trades vs the normal queue.
- 2026-12-02 | Armed orders: Opus gives up to 3 machine-checkable triggers on watch verdicts; price triggers trade small
  automatically, event triggers (keywords in new items) send the idea back to Opus fast; checked every 3 min | 16/16 Opus
  theses were watch with explicit "would short if X" conditions (e.g. CoreWeave loan pulled or priced >8.5%), 0 trades |
  watch ideas convert to trades when their conditions hit | fired triggers per week and the outcome of armed trades.
- 2026-12-24 | Trigger loop fixed: event triggers ignore the bot's own items (evaluator, watch_recheck, armed_trigger), Haiku
  confirms the condition really happened, one re-check per ticker per 24h, a new thesis supersedes old triggers | 29 of 60
  event fires matched the bot's own notes; IREN produced 13 theses | far fewer junk re-checks | event fires per week and how
  many cite a real, satisfied news item.
- 2026-12-24 | 8-specialist follow-up diligence only for theses that are trades (small and above) | it ran on 45 watch ideas
  and was the largest cost ($252 of ~$470 in 30 days) with nothing to protect | diligence spend falls sharply | diligence $
  per trade opened.
- 2026-12-24 | Fractional shares in the simulator | MU long was called and blocked: 1 share exceeded the $25 risk budget |
  small positions possible in expensive stocks | "could not size" rejections should be zero.
- 2026-12-24 | Raw export of every item with its triage verdict (desk-raw branch) | only 30 Haiku discards a day were visible |
  reviews can find what was thrown away.
- 2026-12-24 | SEC filings are now opened and read (filings.py): press release, guidance, deal and restatement text, insider
  open-market buys; exact form types; only companies trading $5M+ a day; every 4 minutes | the feed stored only the cover
  line, so 60% of all items were blank to triage (it said so on 3,603), and "4" also matched 5,494 bank notes | fewer, readable
  items | share of filings with a driver; leads that start from a filing.
- 2026-12-24 | Research notes must end with a VERDICT block (probability, move, horizon, 5-session call); a note without numbers is asked
  again | the prompt said "the verdict fields requested" but never named them, so 81 of 95 theses were stored with probability 0 and
  could never trade | theses get real numbers; more of them reach small tier | share of theses with probability > 0 (was 15%).
- 2026-12-24 | New layer, readers.py: two independent Opus reads of up to 40 tradable new ideas a day (4 runs), trade only when both agree;
  smallest size; no shorts under $5 or $20M a day | the live path reached Opus with 95 of 1,446 ideas and traded 1; on 578 unseen ideas this rule was
  right 61% and made +2.0% per trade after costs (90% range -1.0..+4.1) | 3 to 8 small paper trades a day in earnings season, 1 to 3 outside it |
  share right and mean 5-session result of `read_twice` decisions against the replay numbers; stop it if 60 trades average below zero.
- 2026-12-24 | Reader trades that are not up 1R are sold after 5 sessions, not 10 | in both replays 5 sessions beat 10 (capped mean +1.8 vs +0.3 and +1.6 vs +1.1) | shorter holds | mean result by days held.
- 2026-12-24 | Budget: readers 20%, explorers 30% to 25%, research 48% to 38%, reviews 8% to 5% (reviews run on the Ultra plan) | reads cost about $2 a day | - | -
- 2026-12-24 | The two readers run on the newer Opus (same price), with one retry; Sonnet cache reads priced at $0.10, not $0.20 | the replay was run with that model, so live reads now match the test; spend had been slightly overstated | reads the same quality as the replay | share of ideas with both reads present, agreement rate (replay: 83% same direction).
- 2026-12-24 | Fact sheet filled in by code (`facts.py`) goes to the shortlist and to research: price against the last close before the news, full sessions
  since, after-hours price, the company's filings, shares outstanding, what the desk said before. Eleven look-back rules put in the prompts, after a
  sceptic dropped ten others | of 32 bad stops, 12 said "priced in" and 8 had not opened the filing; NVDA was refused ten times as "already seen" while it
  fell from 152 to 119 | fewer rejections for a false reason; about $0.30 a day more | share of bad stops tagged priced_in or stale facts in the next
  look-back (now 12 and 8 of 32).
- 2026-12-24 | A name ruled on in the last 5 days is reopened when a newer SEC filing arrives | same NVDA case | more second looks | leads filtered as
  "already researched".
- 2026-12-24 | Yahoo leaves the latest finished day empty for hours; such days are now rebuilt from hourly bars | 22 Dec was missing for US stocks (NVDA fell
  4.6% that day and the bot never saw it) | stops, 1-day and 5-day returns correct | -
- 2026-12-24 | Results filings no longer go first in the readers' queue; size stays smallest | test of 720 unseen results: agreed trades +1.95% against SPY but
  buying all 720 made +2.11%, so no picking skill | reads spent on ideas where the readers did show skill | live agreed trades against the average read idea of
  the same day (read_twice in the export).
- 2026-12-24 | Reader trades: held five sessions, stop at 3.5 ATR, no breakeven move, no trail (was 1.5 ATR with both) | 493 agreed trades of the three tests: +1.4% each
  against +0.6% with the old exits, same or better in every set | fewer exits on noise; positions about 15% smaller than before, up to 0.5% of the account at the stop | share of reader trades stopped
  before day 5.
- 2026-12-24 | No buying within 5 sessions of a one-day jump over 25%; at most 3 open positions on one theme (the limit was in risk.yaml but nothing enforced it) | such jumps
  were followed by a rise only 23 to 35% of the time in three data sets | a few blocked buys a month | ledger rejections with "not chasing".
- 2026-12-24 | Reader trades buy at the next open, as in the tests; every waiting buy is checked again for a jump before it is sent; stop and target move with
  the real fill price | a second pair of eyes ran the code: a stock proposed at 100 that opened at 140 was bought and sold at once | live entries match the
  tested ones | decisions "proposal_blocked" with "not chasing".
- 2026-12-24 | One position per name; the 3-per-theme cap applies to reader trades only | a new filing could open a second position in a name already held, or a
  short against our own long | no doubled names | ledger rejections "already in".
- 2026-12-24 | Reads: only live positions block a name (an open thesis blocked it for good), a failed look-up or API error no longer uses the idea up, new filings
  reopen a name | names were silently lost for days | more ideas read per day | "read_twice" count per day against the cap of 40.
- 2026-12-24 | Every paid model answer is recorded before it is checked | cut-off or invalid answers cost money but never showed in the budget | API spend here matches
  the Console | -
- 2026-12-24 | No fills when a stock last traded over 45 minutes ago (holidays, early closes, halts); $1 commission minimum capped at 1% | the simulator would have
  traded on Christmas Day | no fills on 25 Dec | -
- 2026-12-24 | Australian prices no longer count the last day twice; share counts older than 400 days are ignored | BHP showed "1d 0.0%", Visa's share count was from
  2010 | correct fact sheets | -
- 2026-12-24 | Trading hours for 25 more exchanges (Milan, India, Zurich, Oslo, Shanghai and others; Tokyo now closes 15:30); orders that cannot fill are dropped after 5
  days | anything not listed was treated as New York, so Milan could only fill for two hours and India at a stale price | non-US ideas fill at their own open | -
- 2026-12-24 | One VOO position against the net exposure of all reader trades (hedge.py); the old per-trade hedge removed (it was off, and closing one would have
  closed all) | replays: 68-79% net long; hedging cut daily swings 56 to 26 (Oct-Nov) and 40 to 36 (Dec) | smoother account, result shows stock picking | daily
  swing of the account with and without the VOO line
- 2026-12-24 | Every idea read twice is scored after five sessions against the average idea of its day (scoreboard.py); home index per exchange as in the tests |
  the results filings beat SPY without any skill | we know within weeks if the live edge is real | `scoreboard.md` in the desk feed, from about 1 Jan
- 2026-12-24 | Shorts wild stocks (6%+ a day) that file to issue new shares, without a model (newshares.py); no buying them for 7 days | found on 365 cases (-5.8%
  against lookalikes), then a fixed test on 490 unseen cases 2022-2025: -3.4%, t -3.6 | about 5 to 8 trades a week, +2 to +4% each, some large losers |
  drop it if the first 40 live trades average below zero after costs
- 2026-12-24 | Third reader test not passed: 202 trades, +0.1% against the same-day average; at most 12 reader positions at a time | all unseen sets together: 634
  trades, 53% right, +0.5% (-0.1 to +1.1) | readers stay at the smallest size | scoreboard.md after about 100 live trades
- 2026-12-24 | SEC pages with an error are no longer stored as news; watched companies are read whatever their size; one busy moment at the SEC no longer stops
  the whole filings pass | about 1,100 junk items a day; adding a company did nothing; a real 504 in a dry run | fewer pointless Haiku calls | item counts in desk-raw
- 2026-12-24 | The simulator charges for borrowed shares: 3% a year, 50% for wild stocks | shorts were free | honest results for shorts | cash in the ledger
- 2026-12-24 | Shorts are checked against Interactive Brokers' public list of shares to borrow: none available = no trade, and the listed fee is charged (borrow.py) |
  the stocks that fall hardest are often impossible to borrow; until now the simulator let us short anything | honest short results | `borrow_list` in status.json
- 2026-12-24 | "Not chasing" also covers a rise of 50%+ over five sessions, not only 25%+ in a day | 2021 to 2026, both halves: such stocks then lag similar ones by
  3 to 13% in a week (doubled.md) | fewer bad longs | rejected longs in the ledger
- 2026-12-24 | Fourth reader test not passed: Opus + Sonnet agreeing made +0.5% (110 trades, -0.7 to +1.7); Haiku and day-ranking added nothing | 1,093 unseen-by-them ideas,
  decisions locked first | live readers unchanged, no more reader variants on old ideas | scoreboard.md
- 2026-12-24 | New-shares rule shorts only on S-1/F-1, effective registrations and 8-K 3.02, and only at a borrowing fee up to 100% a year; 424B only stops buying | every form in,
  2015 to 2021 gave -0.7% (t -0.9) and lost money as a trade; those three held in all three periods (but were picked after seeing them) | fewer, better shorts | 40 live trades
- 2026-12-24 | Shorts stocks that doubled within five sessions, if they can be borrowed (scan.py) | found on 2021 to 2026, fixed test on 2015 to 2021 passed: 325 cases, +5.0% each, t 2.5 |
  two or three trades a week, +5% each at best, some losing half | drop it if the first 30 live trades average below zero
- 2026-12-24 | Every US stock is looked at once after the close; the biggest moves go into the export with whether we had a lead on them (movers.json) | we only knew what our own feeds showed |
  finds blind spots every day | share of big movers with a lead
- 2026-12-24 | The simulator handles stock splits; an order is dropped when the price has more than doubled or halved since it was decided | a 1-for-10 reverse split would have been booked as a
  900% loss on a short, and about three stocks a day split | honest results | `split` in the decisions log
- 2026-12-24 | Shorts stocks that were halted for moving too fast and closed up, if they can be borrowed; nobody buys a halted stock for a week (scan.py, halts.md) | fixed test on June 2021 to
  September 2025 passed: -10.7% against similar stocks (473, t -8.4), short +7.2% after costs (351, t 4.2, five of five years); since then only +0.8% | one or two trades a week | 30 live trades
- 2026-12-24 | Nobody buys within 14 days of a reverse split | fixed test on 2015 to March 2021: -4.6% against similar stocks (94, t -2.4) | few cases | -
- 2026-12-24 | Not built: buying when an IPO lock-up ends (+3% on recent years, nothing on 2015 to 2021), shorting reverse splits (+0.6%, t 0.3) | lockups_splits.md | - | -
- 2026-12-24 | Research and evaluator prompts carry measured base rates; "its peers moved and it has not" is no reason | 21,800 cases since 2021: such stocks do not catch up (links.md) | fewer
  late obvious links | share of ideas whose stated reason is a price gap to peers
- 2026-12-24 | The daily export moved from 08:28 to 09:17 Sydney | it ran before the scan of the US close in summer | movers.json is from the same session | -
- 2026-12-24 | One AI conversation stays on one account (llm.py); status.json now carries why missions fail | since 10 December 54% of the explorers' missions failed (3% before) with no change in our code, the same angles again and
  again, and multi-step calls cost 45% more while single calls did not. The key with the most credit left was picked for every call, so conversations moved between accounts once both had about the same left. Cause not proven until
  the reasons show up in status.json | twice as many dossiers for the same money | share of failed missions over the next two days, back under 10%
- 2026-12-24 | Haiku prompts over 100,000 tokens are booked at five times the price, as they are billed | price list | the explorers' share of the budget may run out a little earlier | -
- 2026-12-24 | Nobody buys for a week after a listing notice (8-K 3.01) or, in volatile stocks, a resale prospectus (424B3) | seven filing types fixed first, then tested on 2022 to 2025 (filings2.md): -2.6% (405, t -3.5) and -2.5% (948, t -4.7),
  below zero in all four years; 13D, PRE 14A and Form D failed, and there was no new short | fewer longs in stocks about to be diluted | -
- 2026-12-24 | Nobody buys for 28 days (was 7, and for doubled stocks nothing) after a stock doubled in five sessions, was halted for moving too fast or filed for new shares | sessions 6 to 20 are as bad as the first five: -4 to
  -19%, t -2.9 to -9.7 in all periods (doubled.md); holding the shorts longer did not pay | a few longs fewer each month | -
- 2026-12-24 | Proven: the missions failed because a conversation moved to another account ("Invalid encrypted_content in search_result block", 94 of 166 in a day). Research and diligence use the same code | status.json | - |
  failures of that kind should be zero from 00:41 UTC on
- 2026-12-24 | Independent review of the changes above before they went live | eight faults found, all fixed with a test each: a harmless later filing lifted a standing warning; a failed price look-up could lose a short for good; filings that came too late were looked up every ten minutes for four days (about 3,700 calls a day); a second warning did not make the ban longer; a report with a listing notice and new shares was judged on one only; with one account left, a single rate limit lost a whole conversation; chat died when it changed account after a web search; dossiers cut off for length were not asked again. The daily review now says who made each idea and keeps a record per rule.
- 2026-12-24 | Sixth reader test: shorts in volatile stocks on 754 headline cases | +1.7% each, 40 trades, range -0.03 to +3.5: not passed by a hair, so the size stays. The live trades are the seventh test, rule fixed in prereg.md | - | -
- 2026-12-24 | Nobody buys a wild stock whose company has cash for under two quarters (cash.py); the fact sheet and the shortlist say so too | -4.0% against similar stocks in 20 sessions, 2022 to 2025 all four years; the readers' ten such buys lost 5.4% each | no model cost | -
- 2026-12-24 | The new-share rule leaves companies with 4+ quarters of cash or a profit alone; halted stocks without US quarterly numbers are shorted one step larger | -0.6% against +1.2%; +10.4%, t 3.2 (cash.md) | - | -
- 2026-12-24 | First long rule: insiders who pay up (insiders.py), about 1% of the account, 20 sessions | +2.5% against similar stocks on unseen years, t 2.05, just passed; nothing against the index (insiders.md) | no model cost | judge after 30 trades
- 2026-12-24 | Tested and dropped: buying after better company numbers (better_numbers.md) | +3.2% on 2022 to 2025, +0.3% since | - | -
- 2026-12-24 | Checked whether the three short rules live off stocks that could not be borrowed (portfolio.md) | few undelivered shares: +2.7% a trade, many: +6 to +8% | expect +3 to +4% a year, not +11% | the live borrow log decides
- 2026-12-24 | Second independent review, of the cash and insider changes, before they went live | nine faults found and fixed with tests, the worst: the insider rule could buy at 16:00 a stock that was banned later that evening. It now waits until 22:15 New York time, and every purchase is checked against the bans again at the open | - | -
- 2026-12-24 | The readers' ideas seem to go on paying until session 20 (holding.md); the scoreboard now also records 10 and 20 sessions | shorts +2.2% after 5 and +5.4% after 20, one autumn only; a test on cases without a trade passed just (t 1.71) | holding stays 5 until test 8c, 20 January | -
- 2026-12-24 | Checked who finds the good ideas (28 Nov to 23 Dec, one entry per stock and week) | reason right: 11 of 16 judged ideas straight from the feeds, 33 of 89 from explorers' missions, 91 of 245 thrown away by Sonnet; five sessions in the leaned direction against the S&P: +4.0% (12), +1.2% (72), +2.4% (230) | explorers take about half of the
  daily spend and have not shown that they find better ideas; 16 cases are too few to cut them | look again at the end of January, with the missions that no longer fail
- 2026-12-24 | Five of the last twelve Opus notes were false alarms: a trigger fired on an old or unconfirmed article | Haiku is now told when the trigger was set and refuses items without a date | about $0.50 saved each time | false alarms should be rare from 24 Dec
- 2026-12-24 | Readers: filings by stocks swinging 4%+ a day go first, up to 6 of 10 a run (readers._wild) | their best test by far (all agreed trades +1.8%, shorts +4.3%), yet only about one a day got through triage's ranking | no more reads than before; fewer ordinary news ideas | the live test should reach 40 shorts in about two months instead of a year
- 2026-12-24 | Readers: 14 places instead of 12, at most 8 of them for longs and for shorts in stocks swinging under 4% a day; 30 positions in all (was 20) | dress rehearsal with recorded reads: the first run's longs took every place and blocked 163 later ideas | only shorts in volatile stocks did well on unseen cases (+3.0%, 77; longs -0.1%, 246; calm shorts +0.7% in used ones) | more of the shorts traded; compare readers' trades with the scoreboard in February
- 2026-12-24 | New shares: no position above 1.5% of the account | REPL cost 2.5% of the account in one night in the rehearsal; over 627 shorts the cap costs nothing (new_shares.md). The idea behind it, shorting only stocks with a daily range of 15%+, failed its test on 2015 to 2021 | worst single loss 1.7% instead of 2.1%
- 2026-12-24 | Daily Telegram message cut to about a third (review.brief); the long version is in the export as DAILY.md and in Chat on request | a normal day with readers would have been 60 lines | none
- 2026-12-24 | Buying the year's losers after Christmas | test fixed first, then failed on 2021 to 2025: +1.1% before costs, three of five years up (year_end.md) | - | dropped
- 2026-12-24 | Price requests: three tries on two servers; a holding without a price keeps its last one and is not traded; every trading step and every part of the daily report stands alone; after-close scan six tries over seven hours | failure rehearsal: one request in ten failing broke 190 trading passes and lost 43 of 55 daily reports; afterwards none (rehearsal.md) | none on normal days: the clean run is the same to the cent | errors_since_start in status.json
- 2026-12-24 | A new-shares filing that is too late to short still bans buying for 28 days | rehearsal: such filings left no trace | - | none
- 2026-12-24 | Opus's queue: one place per stock, freshest first, dropped after 48 hours; its money comes in three parts (00:00, 11:00, 20:00 UTC); research that breaks off is repeated, a finished note is never paid for twice | since 27 Nov Opus reached an idea a median of 23 hours after Sonnet picked it, 21 of 94 after more than three days, one after 24 days; 308 of 500 picks repeated a stock picked in the five days before; the day's money was gone by 01:00 UTC | an idea that needs three days to look good is lost; it can be picked again | check `opus_queue` in status.json; ideas should be under a day old when researched
- 2026-12-24 | The simulator charges what trading costs: 5% of a normal day's move on every fill (0.05% to 1%) instead of 0.05% for everything; each trade's result now includes commission and borrowing | the rules were tested with 0.6 to 1% a round trip, the account paid 0.1%; dress rehearsal: 0.1 to 0.4% of the account per quarter less | the account looks a little worse, and is right | none
- 2026-12-24 | Eight faults from an independent review of the day's changes, among them: a Yahoo outage made the daily report ask 39,106 times (now 15); a short in a company that was taken over stayed for good and stopped all borrowing fees (now closed at the last price after five days); a killed idea could still be bought on a retry | measured before and after (tests/test_market_data.py) | - | none
- 2026-12-24 | Eighth reader test: longs in calm stocks | not passed: +0.6% each over 143, range -0.2 to +1.4 (prereg.md) | - | nothing changed
- 2026-12-24 | Five independent reviews of the whole bot (money, control, rules, readers and reports, gathering and research); about 65 faults, the important ones fixed with a test each, and the reviewers' own demonstrations run again afterwards | nobody had ever read all of it against each other | see the next lines | `health` and `errors_since_start` in status.json
- 2026-12-24 | Orders: limits and the daily loss are checked again at the open, one order after the other (40 ideas approved overnight had filled 45 places of 30); the planned money is bought, not the planned number of shares (a short that gaps up 80% was 80% too big); "five sessions" are five sessions in holiday weeks too; exits go before entries; an order waits for prices until its market opens instead of being dropped after 20 minutes; an idea dropped overnight is not bought; one fill that hangs no longer locks out the others | reviewers' demonstrations | rehearsal: 106,000 becomes 104,900 and 102,100 becomes 101,600, every dollar of it from the smaller shorts in stocks that gapped up and from the extra session (rehearsal.md) | none
- 2026-12-24 | /halt stops a pass that is running and the hedge; /flatten closes what it can, one by one, books the results and names what it could not close; commands have threads of their own, so a slow one does not hold up /halt | a stock without a price had stopped the whole /flatten | - | -
- 2026-12-24 | The bot no longer writes into the repository's files: notes go to data/notes, settings changed in chat to data/rule_overrides.json, and a settings file that does not parse is replaced by the last good copy | one change in chat could have stopped every later update without a word | the bot says NEEDS ATTENTION on a full disk, a broken file, no news for 3 hours, or updates that stopped arriving | -
- 2026-12-24 | Rules: a stock Yahoo did not answer about is asked for again instead of being thrown away; the evening scan needs 90% of the market (was 55%); the list of halts is read first; listing notices and resale prospectuses count from $2 million a day | an outage had cost filings for good | a few more warnings | `missing` in status.json
- 2026-12-24 | Readers: reads, thesis and mark are saved in one write; a run lost to a restart is made up within 90 minutes; the live test counts only trades that were really made | a restart could lose $1 of reads | - | the live test
- 2026-12-24 | Dividends are booked: a holder gets them, a short pays them | every dividend was a gift to the shorts | small | -
- 2026-12-24 | The public export carries no keys, no private feed addresses and no personal address in its commits | the token owner's address was on every export commit | - | -
- 2026-12-24 | Gathering and research: news older than seven days is kept but no model reads it, and every prompt says what day it is and when the news came out; a confirmed emergency goes to Opus first and waits when money is short; two jobs cannot research the same idea; a watch idea is looked at again when its price moves (one a day) and closed after 14 days; a key without credit rests for 6 hours instead of being asked all day; pages that lead into the server's own network are refused; an explorer is told to write its notes before its last turn | a third of the news items in December were more than a week old and read as new; emergencies never reached Opus; an outage dropped ideas for good | old news saves triage on about 38% of news items; a re-check about $0.57 a day | `opus_queue`, `missions_24h` in status.json
- 2026-12-24 | The eight-report diligence only runs for ideas Opus wants to trade in size, when the day has $5 left besides the readers' share; without it an idea is traded at the smallest size at most | $256 of the $481 spent in 30 days went into it, on 45 ideas that were only watched; it changed the thesis of none | an idea may be traded smaller than it deserves | count `diligence_started` against trades in February
- 2026-12-24 | Ninth test fixed: Opus's "watch" shorts, ten sessions, stocks of $5+ that trade $20 million a day | 97 of 99 calls were "watch"; its shorts did +5.4% each, but that is 13 cases bought in two weeks, one theme, and +0.5% after five sessions | - | score once 30 cases are finished, about the middle of February (prereg.md)
- 2026-12-24 | Opus's armed triggers looked at: 63 fired, 32 of them the same stock again within a week (before the 24-hour pause existed); the first of each week, 19 cases: -0.4%, 47% right | - | - | no value shown yet; look again with 40 cases
- 2026-12-24 | Two threads saving settings at once could lose one change or fail; now one after the other. A settings file that cannot be read is no longer written over, because the keys are in it | seen in the outage rehearsal | - | -
- 2026-12-24 | Three more independent reviewers read the whole update before it went live: 24 faults, 8 of them made by today's own repairs, all fixed with a test that fails on the code before | see the next lines | - | from now on every large change is read by somebody who did not write it
- 2026-12-24 | Orders: trades that are due leave with the opening bell, and an order without room waits up to 30 minutes for them; a second try does not shrink an order again; one lock for everything that touches cash and holdings, so that a stop and /flatten cannot book a trade twice; the index hedge may shrink while the desk is halted; a reset closes the trades in the ledger too | with the real limits two of five overnight ideas were thrown away a minute before the exits freed their places | - | -
- 2026-12-24 | A trigger dies with its idea | 32 of the 38 armed triggers belonged to ideas that were closed or killed; a price could have reopened and traded them without any model looking | fewer trigger trades (they had shown no value: -0.4% on 19) | -
- 2026-12-24 | A full diligence is paid from the day's money, not from Opus's share | one at midnight would have left no research until 20:00 UTC, the whole US session | on such a day explorers and evaluator have less | -
- 2026-12-24 | When every account rests, the one that is due back first is asked | the bot would have asked the account without credit over and over | - | matters at the end of a month
- 2026-12-24 | The live test counts a trade only when it was bought on the day it is scored from; the export keeps SEC company links and Google News links whole | one late order would have been scored a day early; 5% of the news links came out dead | - | -
- 2026-12-24 | The reviewer of the order path looked at the repairs too and found eight leftovers: /flatten answers at once and closes in the background; an order filled a moment before /flatten is booked with its result; two threads cannot apply a split twice; an order cancelled by a reset is not bought; an order that came late because prices were away is bought the same morning, not a day later; a trade closed at the bell still pays or gets that morning's dividend | repairs have faults of their own: 8 of the 24 found before the release were made by the day's repairs | - | -
- 2026-12-24 | A diligence counts as a failed try only when it broke off; two in a week and there is no third. The other groups can no longer spend the readers' money | the second reviewer's check of the repairs: after two finished reviews that said "watch", a third idea on the same stock would have been bought without a review; with one full diligence a day the readers' last run would have found no money | on days with a full diligence Opus has about $1.20 less | -
- 2026-12-24 | An idea is judged by the ten sessions after it, and then its score is written down for good (`settle_ideas`). Until now it was measured up to today for ever | on the 1,793 ideas since 27 November: over ten sessions Opus's calls are 33 of 42 right, measured to today 37% of 95. 67 of 207 finished verdicts had turned round. The desk trades in days to weeks, and the evaluator reads these numbers in its prompt | the report also says how many stocks and weeks are behind a number, and leaves out ideas still running | -
- 2026-12-24 | "Does picking help?": the stocks we picked against those we threw away in the same direction, one case per stock | shorts picked 68% right, typical +3.6% (62 stocks); shorts thrown away 64% right, typical +5.0% (153). Choosing among shorts has shown no value so far; small wild stocks were falling | nobody takes 75% right for skill | look again when 150 picked stocks have finished
- 2026-12-24 | Every pick by Sonnet now says whether it came from the explorers or from the feed, and the scorecard counts them apart | 369 of 500 picks since 27 November rest on explorers' reports alone. Of those with ten sessions behind them (one per stock): explorers 65% right, typical +3.0% (51 stocks); feed 73%, typical +6.7% (11 stocks); shorts that were thrown away 64%, typical +5.0%. Explorers use a quarter of the money (about $4.60 a day) | nothing is cut on 51 cases from four weeks | end of January: if the explorers' picks are not better than the feed's and the thrown-away ones, their share goes to the readers
- 2026-12-24 | New measure for all reviews: an idea's rank among stocks of the same kind on the same day (`replay/2026-12/control.md`) | flagged shorts 55% (chance 50%), Sonnet's picks 55%, Sonnet's rejects 55%, Opus's own 71% on 11 stocks; longs 45%. About two thirds of the gain on shorts was the kind of stock | we stop calling a falling market skill | end of January
- 2026-12-24 | The stop of the doubled and halted shorts stays at +50% | 1,507 trades since 2015: no stop from +30% to none is better in all five groups; without a stop one trade lost 14 times its stake (`doubled.md`) | - | -
- 2026-12-24 | A page for the owner: github.com/HarryHYu/Trade-Bot/tree/desk-page, renewed every half hour (`page.py`), with a link under the daily message | what is held and why, ideas, what was thrown away and why, the tests, the money, without opening a file | the branch holds one commit, no history | -
- 2026-12-24 | The whole test suite run with the clock moved to 15 moments (midnight, weekend, New Year, both clock changes, 29 February): three tests assumed a date and would have begun to fail by themselves in January and in November 2027 | no fault in the bot | tests repaired | -
- 2026-12-24 | A ninth independent reader went through the page and the new scorecard: six faults, all fixed with a test. The worst: text was made safe for markdown before keys were filtered out, and no filter knows a key whose "_" is escaped (nothing had got out) | also: dropped ideas were shown as "watching"; the headline counted reasons of ideas we had thrown away as our own; the same stock stood on both sides of "does picking help?" | the headline is now the ideas we kept: 41 of 78 (53%), thrown away 113 of 193 (59%) | keys are filtered first, then text is escaped
- 2026-12-24 | An idea keeps its score so far until it is finished, and that one counts when Yahoo drops the stock (bought up or bankrupt); ideas without any price are counted and named | such ideas vanished from the scorecard without a word | - | -
- 2026-12-24 | The same reader checked the repairs and found three more: a long outage could have written a half-finished score down for good; Sonnet turning down a repeat counted as throwing the first idea away; some links still got through | repairs need a second look as much as new code does | kept shorts 72% right and +3.1%, thrown away 59% and +6.4%, rank 57% and 55% (`control.md`) | -
- 2026-12-24 | The page is a list of short entries, not tables | looked at on a phone: the tables became tall empty boxes with the reasons out of sight | - | -
- 2026-12-24 | Sonnet and Opus: a link to another company's event needs its size from a filing, long or short; "non-obvious links beat the headline name" is out | a sentence nobody had checked; rule fixed before 1,018 ideas were sorted blind, twice | reason came true: other company 8 of 32, the company itself 76 of 115, theme 25 of 39 (`linked.md`) | 20 Jan: again on ideas since 24 Dec
- 2026-12-24 | The self-test tries every model once at the start | the readers' model was never tried before their first run | all answered | -
- 2026-12-24 | Opus: a price that slid or climbed into a date says nothing either way (was: a slide into a date with strong data is a setup) | a sentence nobody had checked; rule fixed before looking | slid +0.13% (3,640 results days, t 0.6), since October 2025 +0.15% (`drift_before.md`) | -
- 2026-12-24 | Explorers look up how big a link between two companies is (share of sales, loans or profit, with the source) | Sonnet cannot open filings and now passes on links without a number; the explorers can | - | 20 Jan, with the links test
- 2026-12-24 | Two sentences taken out of the instructions were still in the lessons bank, which three models read on every call: a slide into a date as a setup, the confirming announcement as sell-the-news. Corrected there too, and a third with them (a run-up into an FDA date adds downside) | found by an independent reader who printed what the models really get | each rested on one case | when a sentence goes, search `knowledge/movers`, `external_factors.md` and `judgements.json` as well
- 2026-12-24 | The finding on links is weaker than first written: nine of the 24 failures come from two events, and rivals are too few to tell | the same reader | without ideas already in the price: links other than rivals 1 of 23, the company itself 30 of 115 (p 2.6%) | 20 Jan, rule fixed in `linked.md`
- 2026-12-24 | The size rule for links no longer covers rivals; a missing number is written down as "size not found", never guessed; Sonnet's "really about a different company" no longer rejects every link; the lessons bank is introduced as single cases | an independent read of the whole prompts | links without rivals 3 of 23, rivals 5 of 9 (`linked.md`) | 20 Jan
- 2026-12-24 | Self-test: a job without a model name fails instead of being skipped, and a job moved to another model is tried again after the restart | the same reader | test added | -
- 2026-12-24 | Lessons bank: a Wells notice is a place to look, not a ban on longs | from one case; rule fixed before looking | 14 cases since 2022, typical +1.8% after 20 sessions: too few to decide (`wells.md`) | -
