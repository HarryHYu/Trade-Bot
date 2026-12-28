# Do free public lists tell something before the share price does?

Night of 28 December 2026. Ten lists that anybody can read and hardly anybody watches, each tried on years of history. For every one the rule, the pass mark (at least +1% against similar stocks, t at
least 2.7, at least 40 cases, both halves of the time the same sign) and the list of names were written down before a price was loaded. "Against similar stocks" means the 15 stocks most alike that day.

| Source | Trade | Cases | Against similar stocks, 20 sessions | Verdict |
|---|---|---|---|---|
| Warning letters of the drug agency (FDA) | short | 65 | -0.12% (t -0.1) | failed |
| Recalls of goods, food, drugs (CPSC, FDA) | short | 819 | -0.17% (t -0.6); recalls worth 1% of sales or more: -0.20% (59) | failed |
| Vehicle recalls and defect investigations (NHTSA) | short | 433 | +1.23% (t 2.6), so tried again on 698 fresh cases: +0.07% (t 0.3) | failed |
| Government contracts on USAspending, big for the company | long | 109 | +1.57% (t 1.0), without the best five -0.56% | failed |
| First-time phrases in quarterly reports, bad ones | short | 166 | -0.30% (t -0.3) | failed |
| the same, good ones | long | 430 | +0.54% (t 0.9) | failed |
| What a company quietly changed in its quarterly report, read by two blind readers (318 reports) | 103 short, 6 long | 109 | -1.85% (t -1.1) | failed, the wrong way round |
| Player counts of new games (Steam) | both | 55 | +1.87% (t 0.9), false dates +4.05% | failed |
| Downloads of developers' packages (npm), five sessions before results | both | 767 | +0.89% (t 1.7), nothing since mid 2024 | failed |
| Complaints against banks and lenders (CFPB) | short | 191 | +2.25% (t 2.5; 2.7 asked), against other lenders +1.2% (t 1.5) | failed, close |

**What it says.** A public list about a company, turned into a trade in its own share, has given nothing ten times out of ten. That fits what was found before: what holds up is where somebody has to trade
or pay on a known day (new shares, funds before New Year, cash offers), not where somebody could have known something.

**What the scouts may still use** (as a reason to look, never as a reason to trade):
- Steam's review service gives exact counts for any past day, free.
- The vehicle recall page usually comes before the company's own word; drug warning letters come after it about every fifth time, and small medical firms often file an 8-K first.
- The federal contract list is often days to months ahead of the company's own word. Records are also entered late, up to ten months.
- "Sufficient positive evidence may become available" in a tax note announces a one-off tax gain within about a year.
- A company that says it got a civil investigative demand did not fall afterwards (+2.6% for the share, t 1.6): no short.
- A surge of complaints at a small lender or debt collector: look for a regulator's order and for one-day lumps in the count first. The newest two weeks of the count are always too low.
- 2 to 3 of 10 "hidden" lines were already in the results release of the same or the week before.

Written down on paper, judged with the 20 January tests: complaints rose at Synchrony, Capital One, Regions and KeyCorp in the count that became public on 21 December. The near miss says they should lag other lenders by 22 January.

## Which kinds of our reasons come true?

383 of the desk's own ideas (27 October to December 2026) whose reason had been checked by hand. Two readers, who did not know how it ended, sorted each by its wording alone. Odd numbers for looking, even
ones to check once; asked for: 8 points again, p under 0.02 together.

| Kind | Share of right reasons | against the others | p | Verdict | Share price in the idea's direction, ten sessions |
|---|---|---|---|---|---|
| hits a whole sector or country (69) | 61% | +16 points | 0.012 | passed | -1.5% |
| goes through a second company (74) | 36% | -14 points | 0.035 | missed the 0.02 | +0.7% |
| happens to the company itself (215) | 47% | | | not singled out | +2.6% |
| has a date, has an amount, "mechanical", known already, nine subjects | | | | nothing in the odd half, or under 30 cases | |

Being right about a sector is easy and pays nothing: everybody sees it. The chain through a second company agrees with `linked.md` of 24 December (8 of 32) but is partly the same ideas, so it stays a hint. What
was changed: a find that runs through another company now has to name the very plant, port, part, contract or loan that ties the two, with the paper that shows it (`config/flow.yaml`). It is a question, not a bar.

## New prompt for the scouts (v3)

First comparison, 24 missions: 2 good missions on both sides. The reason was not the wording: all scouts read the same English headlines, the one worldwide search came back empty 95 times out of 98, and PDFs and three
official sites came back as rubbish. So they got eyes first: news in the papers of 55 countries, the notice lists of ten exchanges, PDFs as text, and a ruler for size and price.

Second comparison, rule fixed before (12 starts, same cheap model, two judges who did not know which side was which):

| | old | new |
|---|---|---|
| missions with a good find | 0 | 4 |
| finds, average mark | 15, 0.83 | 20, 1.25 |
| not true | 7% | 0% |

The bar was three missions more: passed, live since 28 December. **The catch:** three of the four good missions brought the same story (the break-in at Base's subsidiary E-Store), because the notice list showed
every scout the same first line. It is shuffled now. So the honest count is two different stories against none.

## Five days of foreign notices, read in full

About 2,900 titles from Japan, Korea, Taiwan, Hong Kong, Australia, London, the Nordics, Brazil and France, some 300 opened. Not one trade for the same week scored above the desk's bar, and one pattern came out of it that
passed a test of its own: the end of the twelve-month lock-up in Hong Kong (`hk_lockups.md`).

## Every headline of the Australian exchange since 2015, searched by machine

1.56 million headlines, 952,000 of them of companies with a price history (1,899 names). Rule fixed first (`score_au_headlines.py.txt`): search in 2015 to 2020, look once at 2021 to 2026. For every phrase of one to three words and every report type of
the exchange: what did the share do in the 20 sessions from the next opening, against the shares of the same trading volume?
477 phrases had enough cases. **Two were kept, one held:** a trading halt that was lifted.

| after "trading halt lifted" | 2015-2020 | 2021-2026 | the same shares 60 sessions earlier / later |
|---|---|---|---|
| 5 sessions | -1.3% (356, t -3.2) | **-2.0% (547, t -5.2)** | - |
| 20 sessions | -2.8% (t -4.1) | -2.2% (t -2.7) | +1.5 / -1.1% |

The halt is nearly always for a sale of new shares at a discount; those who got them sell in the days after. After costs 1.4% is left for a short, the bar was 1.5%, and among shares large enough for our shorts (38 cases) there is nothing. So: no trade, but **do not buy a small Australian share
in the week after its trading halt is lifted.** Not built into the bot: in the form it could see (title "Trading Halt", then the first opening), shares with A$3M a day and more, the only ones it may buy, lose 0.4 to 0.7% in the week (t -0.8 and -1.2).
Over all phrases the first half says next to nothing about the second (correlation 0.16 to 0.18). What kind of notice it is, is known to everybody on the same morning. The same search was done for American filings (next section) and runs for Hong Kong and the Nordic exchanges.

## Every kind of American filing since 2018, alone and in pairs, searched by machine

1.9 million filings of 353 kinds from the SEC's own quarterly lists. Rule fixed first (`score_us_forms.py.txt`): each kind alone, for the first time in two years, for the third time in 60 sessions, and every pair within ten sessions; 20 sessions from the next opening against shares that swing
as much; search in 2018 to 2021, one look at 2022 to November 2026. 510 combinations had enough cases among large, liquid shares and 739 among all from $2M a day.
**One held among the large ones: new shares registered within ten sessions of a company report (8-K, then S-1): -9.9% (81 cases, t -3.9), then -10.5% (91, t -3.1).** The bot already shorts these, but gets out after five sessions, when only 4 points of the 10 are in. Whether ten sessions are better is being checked by somebody else before anything changes.
Eight were kept in the two groups together. The rest did not come back (reports of officers with large holdings, prospectuses, quarterly report then prospectus: between -0.6% and +1.9% in the second period).
**A trap for the next search:** the draft registration (DRS: -6.3%, then -8.7%, t -5.3) looks like the best find of all, and cannot be traded. It is listed under the day it was handed in secretly; the public sees it weeks later. The same goes for the SEC's letters (UPLOAD, CORRESP).
Over all kinds the first half says little about the second (correlation 0.20 among large shares, 0.35 among all).

**The same once more by what the report is about.** An American company report (8-K) carries a number for its subject and the minute it came in; the search above saw them all as one kind. 468,000 reports since 2015, every subject alone, two in one report, for the first time in two years, or one within ten
sessions after another (`score_us_items.py.txt`, rule first; 20 sessions, against shares that swing as much; search 2018 to 2021, one look at 2022 to November 2026). 163 combinations among large shares, 211 from $2M a day, 46 among wild ones. Four were kept; three held and one just missed. Three of the four are the bot's own rule again:

| | 2018-2021 | 2022-2026 |
|---|---|---|
| shares sold privately (3.02), then a press report within ten sessions, large shares | -6.9% (102, t -4.5) | -6.7% (221, t -3.2) |
| shares sold privately, then an agreement, all from $2M a day | -4.8% (270, t -4.0) | -3.7% (499, t -2.0: just missed) |
| agreement and private sale in one report, wild shares | -9.2% (90, t -3.5) | -15.0% (152, t -5.5) |
| press report, then an agreement within ten sessions, wild shares | -6.1% (96, t -3.4) | -9.6% (161, t -4.4) |

The last one is not about new shares, but it is no trade: short with a stop and after costs +0.7% in ten sessions (t 0.5), and a loss before 2022. **The private sale in a wild share is one: +4.3% a trade in five sessions after costs (289, t 3.2; +4.1 and +4.4% in the two halves), +5.1% in ten.** That report is already one of
the triggers of the rule `new_shares`; until now only its last 14 months had been counted.

## Buying after a Japanese share offering

New shares are priced below the market about a week after the announcement and delivered a few days later; do they come back once everybody has them? 243 company offerings and 151 of property trusts since 2015, rule first (`score_japan_offerings.py.txt`). Bought at the opening after delivery, 20 sessions, against similar shares, after costs:
companies -0.6% (t -0.8), trusts +0.1% (t 0.2). **The fall is real (-9.3% from the announcement to the delivery), the recovery is not.**

## Drug decisions that hang on a factory with open faults

48 refusals by the American drug agency that named a factory: large, liquid shares hardly moved (19 cases, middle value -0.4%), small ones fell 22% in the middle (29), but those we cannot short. No decision between 29 December and 12 February fits, no trade.
**Useful for the scouts:** the agency refuses NEW drugs from a factory with its worst mark (8 of 9 cases in which the trouble was public beforehand), but waves through new uses and texts of drugs already sold (13 of 14), even from the same factory in the same month.
In the diary: Inhibrx (14 April, both makers have objections; $18M a day, just under our limit), HLB in Korea (9 April, factories cleared since July and October), Unicycive (25 March, new maker), United Therapeutics (24 June, only maker has the worst mark).
Inspection marks were read from a copy of the agency's list (pharmatek.co.uk), because the original did not load.

## Every headline of the Hong Kong exchange since 2015, searched by machine

28 December 2026. Rule fixed before headlines and prices were joined. 1.71 million headlines, without 756,000 routine ones; 2,736 names with prices; 1,940 phrases and types with enough cases. What stood out in 2015 to 2020 had to stand up again in 2021 to 2026.

**Nothing did.** Seven phrases were kept from the first half (change of chairman, circulars, postponement and so on, all pointing down); the best had -5.7% in 20 sessions, then +0.1%. With the dates moved by chance, 3.5 to 3.8 are kept: seven is hardly more than luck.
The two halves have nothing to do with each other (correlation 0.01). The method itself works: "profit warning" opens 2.1% lower, "positive profit alert" 2.8% higher, and then nothing more comes.

Seen afterwards, picked by hand, so only a reason not to buy: a company that **sells new shares** ("placing": -4.3% in 20 sessions, 475 cases, t -4.0; "issue under the general mandate": -2.6%, 1,127 cases, t -4.8) lagged since 2021, as in the United States, but not before (+0.6 and +0.9%).
At a size we could short none of it is certain (t -1.0 to -1.4).

Weak: companies that have left the exchange have no prices at Yahoo (about 13% of the notices, probably the worst falls).

Script: `score_hk_headlines.py.txt`.

## Every headline of the Nordic exchanges since 2015, searched by machine

28 December 2026. Rule fixed before headlines and prices were joined. 828,000 headlines of Nasdaq Stockholm, Copenhagen and Helsinki and of Oslo, 1,272 shares with prices, 666 phrases with enough cases in shares of $1M+ a day.

**Nothing.** Two phrases stood out in 2015 to 2020 (chance alone gives 1.4), neither held afterwards. The halves have little to do with each other (correlation 0.16). Managers' trades, own purchases, big holders and "inside information" all fail. 32 subjects put together across the languages: none.
Seen afterwards: shares open about 1% up after news of a drug study and lose it within three sessions (-1.7% and -2.2% in twenty sessions). No trade.
Weak: bankrupt and bought-up companies have no prices at Yahoo.

## What the five searches say together

Australia, the United States (forms, and items of the 8-K), Hong Kong, the Nordics: about 3.5 million notices, thousands of kinds. **A headline as such never told what a share does after the next opening.** The only kind that did, wherever share sales are frequent, is "a jumpy company sells new shares". What the machine cannot find this way: what a notice means for ANOTHER company, and what is written inside it. That is what the scouts and readers are for.
Script: `score_nordic_headlines.py.txt`.
