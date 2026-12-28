# Shares before a large dividend in 13 more markets (28 December 2026)

After Hong Kong the same question everywhere else: does a share rise in the ten sessions before it goes without a dividend of 3% or more of its price? Rule and marks were written before any price was loaded (`dividends_asia_rule.md`): +1.5% against the others, t 4, 100 cases, both halves above +0.5%, 0.7 better than the same shares a month earlier, and still +1% when bought only five sessions before. My guess: only Indonesia passes. It was wrong.

| 2010 to 2026 | cases | ten sessions | t | the same shares a month earlier | bought five sessions before | |
|---|---|---|---|---|---|---|
| Indonesia | 115 | +4.0% | 5.7 | +1.1% | +2.3% | passed |
| India | 361 | +3.8% | 11.9 | -0.5% | +2.3% | passed |
| Brazil | 164 | +3.0% | 5.3 | +0.9% | +2.7% | passed |
| Saudi Arabia | 381 | +2.4% | 9.0 | +0.2% | +1.7% | passed |
| Turkey | 170 | +2.4% | 4.1 | -0.1% | +1.8% | passed |
| Thailand | 180 | +2.2% | 5.1 | +0.1% | +1.1% | passed |
| Gulf | 612 | +2.2% | 9.6 | +0.4% | +1.6% | passed |
| Singapore | 223 | +1.7% | 5.5 | 0.0% | +1.6% | passed |
| Vietnam | 68 | +3.1% | 3.5 | +0.0% | +2.4% | failed (too few) |
| Malaysia | 95 | +2.5% | 3.6 | -0.3% | +1.4% | failed (too few) |
| Poland | 204 | +1.2% | 3.2 | +0.5% | +1.0% | failed |
| South Africa | 264 | +1.2% | 3.7 | +0.1% | +1.5% | failed |
| China | 632 | +0.8% | 2.8 | -0.2% | +1.0% | failed |

Only shares that are large today (list of the world's 11,000 largest companies), so all numbers are too good by some amount.

## The catch: was the dividend known?
If a company names its dividend inside those ten sessions, the rise is the news, and nobody could have bought it. In Australia that was nearly all of it: +0.7% when the dividend was known at the purchase, +3.0% when it was not. (In Hong Kong all 1,804 cases were known.) **Singapore's exchange gives the day of the notice for every dividend since 1992** (api.sgx.com), so there it can be checked, with new marks written first:

| Singapore | cases | ten sessions | t | the same shares at seven other times |
|---|---|---|---|---|
| announced before the purchase, 2010 to 2026 | 238 | **+1.7%** | 4.5 | +0.7% |
| of these since 2021 | 108 | +1.5% | 2.4 | +0.7% |
| of these shares that were not in the first look | 129 | +1.3% | 2.7 | |
| announced before the purchase, 2000 to 2009 (never looked at) | 53 | +3.9% | 4.9 | -0.4% |
| announced only after the purchase | 114 | +3.1% | 6.4 | |
| sold at the last close with the dividend instead of the next opening, 2010 to 2026 | 238 | +1.0% | 3.0 | |

All marks passed but one: 2000 to 2009 has 53 cases where I had asked for 100. So the effect is real, and not only in Hong Kong. But one dividend in three (114 of 352) was announced only after the purchase, and those shares rose nearly twice as much (+3.1% against +1.7%). In the other markets we cannot tell the two apart yet, so their numbers are too high by an unknown amount.

## Why there is no trade
- **Fees:** an order in Singapore costs at least S$2.50. In and out that is 1.5% for a position of $250 and 0.5% for $800, plus the spread (`fees.md`). Of +1.5% nothing much is left, about 15 times a year.
- **India, Brazil, Indonesia, Saudi Arabia** look up to twice as good, but the days of the notices are still missing. Without them it is not known how much of it is the news.
- It goes into the readers' table as a fact: a share there has the wind behind it in the two weeks before a large dividend, and against it in the week after (Gulf -1.9%, India -1.7%, Saudi Arabia -1.4%, Singapore -1.2%, Thailand -0.9%; Turkey, Indonesia and Brazil nothing solid).

## Looked for afterwards: where the days of the notices are written (28 December 2026, evening)
| Country | Where a program can read them | Day of the notice | How far back |
|---|---|---|---|
| Turkey | kap.org.tr, the official notices | to the second | 2010 (each notice has to be opened) |
| Saudi Arabia | english.mubasher.info, amounts from argaam.com | yes | 2015 |
| Emirates, Kuwait, Qatar, Oman | the same pages; Oman's amounts from msx.om | yes, no amounts but in Oman | short |
| India | groww.in, one page a share | yes | 2025 |
| Thailand | aio.panphol.com | day of the board's decision | only the last dividend of each share |
| Brazil | the state's list of filings (dados.cvm.gov.br) | roughly | 2003 |
| Indonesia | nothing that lets programs in | | |

In the few rows read, more than two weeks before the day: Thailand 60%, Emirates 75%, Kuwait and Oman 93%, Saudi Arabia 51%, India 29%. So in India and Saudi Arabia, the two best of the first look, most of the rise was probably the news.

**Left there on purpose.** The broker's price list has none of these countries, and where it has one the smallest fee is $2 to $3 an order: +1.5% on a position of $125 is $1.90. A finer answer would change nothing we do. Worth another look with positions of $1,000 and more.

Programs: `dividends_asia.py.txt`, `dividends_singapore.py.txt`.
