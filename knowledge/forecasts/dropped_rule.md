# How the dropped leads will be judged

Written on 29 December 2026, 03:37 UTC, before the first closing price that counts. The list is `follow.json` (273 lines from 224 leads).
Its fingerprint (sha256) is `51a1d784ea602bbc0de734ec8fb5e7821d241f237e6ddb03cb438560a9f2bc9d`. A line that is changed later does not count.

## The one question
Was the class "already moved / widely known" right to be dropped? This is the only question that can lead to a change. All other classes are looked at as well, but only as hints.

## What is compared with what
- **Start:** closing price of 29 December 2026 on the home exchange (the first price after this list was fixed; if the share does not trade that day, its next close). `last_close` in the list is only for information.
- **End:** close of the 20th session after that. This falls between 27 and 29 January 2027, depending on the holidays of the exchange. **Judged on Monday, 1 February 2027.**
- **Result of a line:** the change of the share minus the change of the home index over the same days; for a short with the sign turned. Prices with dividends counted in. Then 1 point off for costs. What a lender of shares would ask is not in it.
- **Index:** US SPY; London ^FTSE; Japan ^N225; Hong Kong ^HSI; mainland China 000001.SS; Korea ^KS11; Taiwan ^TWII; Australia ^AXJO; Canada ^GSPTSE; India ^NSEI; the rest of Europe ^STOXX; Brazil ^BVSP. Other exchanges are shown and not counted.
- **One lead, one vote:** a lead with several shares counts once, with their average. Lines marked `repeats` do not count.
- **What counts:** shares at USD 1 or more and with USD 2 million or more a day on average over the 20 sessions up to 29 December. The others are shown apart: we could not have traded them. A share that is taken over counts with its last price, a share that is halted with its last trade.
- **Compared with luck:** the same names with the same directions, started 30, 50, 70 ... 250 sessions earlier (12 false dates). With the 146 names for which prices were already on disk this gives, before costs: "already moved" from -2.3 to +5.6 percent (about 74 lines, average +1.1), "too small" from -2.9 to +1.1 (about 41 lines). So **+3 percent in January alone would mean nothing for "already moved"**. The false dates are worked out again on 1 February for exactly the lines that count.
- **Second yardstick:** "already moved" against "too small". In the second class the event, by the reader's own words, cannot move the share; it shows what our choice of names does by itself.

## From how many cases on it means something
A single share strays by about 19 points in 20 sessions (measured on the same names), so a class needs **40 leads that count**. With 8 to 12 names the class average strays by 6 points by luck alone.

| class | lines | leads | can it get a verdict from this night? |
|---|---|---|---|
| already moved / widely known | 123 | 104 | yes, if 40 or more are left after the count rule |
| too small for the company | 65 | 50 | yes, if 40 or more are left after the count rule |
| cannot be traded | 29 | 29 | no, whatever comes out; collect more nights |
| not proven | 23 | 18 | no, whatever comes out; collect more nights |
| no date or nothing left to happen | 18 | 13 | no, whatever comes out; collect more nights |
| tie to the company not shown | 14 | 9 | no, whatever comes out; collect more nights |
| other | 1 | 1 | no, whatever comes out; collect more nights |

A class **did well** only if all of this holds:
1. 40 or more leads count;
2. average of +3 percent or more after costs;
3. better than each of the 12 false dates (both before costs);
4. the typical case (median) is above zero;
5. still +1.5 percent or more without the two best leads.

All leads are from one night and live through the same four weeks. So a pass here is a **suspicion**. A live rule changes only when a second list, from other nights, with 40 leads that count, passes points 2 to 5 as well. Both lists are judged the same way.

The class did **badly** if the same marks hold with the sign turned. If it is neither, dropping was harmless: nothing changes, and after three such nights we stop measuring.

## What we would change if a class did well
| class | change |
|---|---|
| already moved, *no price looked at* (41 leads) | "Known" alone is no longer a reason. The reader must write the price on the day before the news and today; dropped only if the share has already made half of the expected move. |
| already moved, *price looked at* (26 leads) | Test going with the move after the news, at half size, on new cases. |
| already moved, *on the desk's own list* (37 leads) | The desk's own refusals are the leak, not the readers. Read those refusals again, reason by reason. |
| too small, *said without a sum* (32 leads) | The sum becomes a must; without it the lead stays open. |
| too small, *with a sum* (18 leads) | Lower the size at which a lead is let through. |
| cannot be traded | Look at our own limits (USD 5 and 20 million a day for shorts, USD 2 million for longs) with real lending costs. |
| not proven | Keep ten searches a night back for second tries only. |
| no date, or tie not shown | Allow such leads as paper trades marked as a guess. |

The three parts of "already moved" are only read to choose between these changes, after the whole class has passed. They cannot pass alone.
If a class did badly, we do not trade the opposite. We write that down as a new idea and test it on new cases.

## Also written down, without a verdict
- The result after 5 sessions.
- How many leads made 15 percent or more in their direction at the end. On false dates it is 15 of 100 lines. Those leads are read again by hand.
- The Pharming case stands in the list twice, once long and once short, because the readers disagreed.

## Weak points, known now
- One reader (Claude) put the leads into classes. Many had two reasons; the second one stands in the list.
- In 185 of 273 lines the direction is my reading of the case, not the lane's words.
- 102 lines have no last close, because none was on disk. For 41 lines I added the ticker from the company name and could not check it. A symbol that does not exist on 29 December is struck out, not replaced.
- Bad news often comes after a fall. The false dates of shorts can therefore look too good, which makes the bar for shorts a little too high.
