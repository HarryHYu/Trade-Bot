# Does answering nine fixed questions first make the reading better or worse?

Written before the test was run, 25 December 2026.

**What is compared.** 45 of the 195 batches of the third confirmation test (news, 28 October to 16 December 2026), drawn at random (seed 7). Both old readers have answered
them with the old prompt. One new reader answers them with the prompt and form of `cards.py`: nine questions in a fixed order (`config/flow.yaml`), then the verdict. Same
packets, so the boxes of the card do not play a part here: this tests the questions, not the card.

**Measured** on the same cases, against the average case of the same day, five sessions from the next open:

1. rank correlation between the signed chance and what the stock did,
2. Brier score of the stated chance (did the direction beat the average case of its day?),
3. share of directions right.

New minus the mean of the two old readers, 90% range by resampling days. The difference between the two old readers, who had the same prompt, shows how much of that is noise.

**Decided beforehand.**

- Worse (the whole range on the wrong side for 1 or 2): the questions do not go in front of the verdict. They are asked after it, for the record only.
- Better on both 1 and 2 (whole range on the right side): the questions become a candidate for the tested readers as well, and need a second set of cases first.
- Anything between: the form is used for cards, because it makes every answer complete and checkable, and nobody claims that it finds better trades. The tested readers keep
  their prompt.

## Result (25 December 2026, answers saved in `decisions_flow.json` before scoring)

257 cases answered, 252 with a price to score, 20 days.

| | rank correlation | Brier | direction right | wanted to trade |
|---|---|---|---|---|
| nine questions first | +0.142 | 0.2457 | 58.7% | 40 |
| old form, reader a | +0.118 | 0.2450 | 57.1% | 70 |
| old form, reader b | +0.131 | 0.2450 | 56.7% | 68 |

New minus old: rank correlation +0.028 (90% range -0.039 to +0.100), Brier +0.0007 (-0.0009 to +0.0022, lower is better), right +1.9 points (-1.2 to +4.7).
Both ranges include zero: **in between**. So, as decided beforehand: the form is used for cards because it makes every answer complete and checkable, the tested readers keep their
prompt, and nobody claims that it finds better trades.

Seen on the way, on small numbers and not decided beforehand, so only something to watch: the form wants to trade less often (40 against about 69). The cases it refused as "too small" (52) or
"moved" (28) did nothing (-0.1% and -0.9% in its direction), but those refused as "old" (56), "swamped" (33) or "odds" (27) did about as well as the ones it wanted to trade (+0.9%, +2.5%, +1.5%
against +1.4%, before costs). If that repeats on live cards, those three are poor reasons to refuse. The refusals are followed on paper by kind, so it can be counted.

After the test two independent reviews of the code led to small changes in the form: "unproven" (nobody close to it confirms it) is one more reason to refuse, the text says that
NOT FOUND can also mean that nobody got to look, and the fact behind a "no" has to be an amount or a date (the digits in "8-K" or "S&P 500" used to pass). The questions and their order are as tested.

## Live, fixed before the first card was read

- **At 100 scored cards** (about two weeks at 24 a day): do the directions beat the average idea read the same day (`scoreboard.card_lines`)? Finds without an assignment, finds on Sonnet's
  assignments and ideas passed on by Sonnet or Opus are counted apart. Under 50 cases a group is a hint, nothing more.
- **The owner's measure:** did what we said would happen happen (`should`, `by`, `p_happens` in the ledger), whatever the price did? Judged by hand in the review sessions from the day named.
  Compared with the stated chance: of ten claims at 60% about six should come true.
- **Free against assigned:** share of missions that bring a find at all, share of finds on a story the desk had already, surprise as the finder sees it against the readers' answer to `unseen`.
  If at the end of January the free ones bring no more new stories than the assigned ones, `free_share` goes down; if they bring more and are no worse, it goes up.
- **Which boxes stay empty, which questions are sent back most:** `cards_24h` in the status, `holes` in `card_read`. A box that is empty on most cards is asked for wrongly or cannot be known: rewrite it.

## The table of what we counted, in front of the readers (28 December 2026)

`config/counted.yaml`: 118 lines, one for each kind of event this desk ever counted, with number of cases, what the share did and how sure that is. The readers and the research model get it below their instructions; the question `before` asks which line fits.
The scouts do not get it: they are to find what nobody has counted.

Tested on old finds of November and December, readers and judges blind to prices and to each other:

| | first try, 160 finds | second try, 130 other finds, table corrected |
|---|---|---|
| lines quoted that fit the event (each quote; each different pair) | 85%; 79% | **96%; 93%** |
| two readers quote the same line | 96% | 98% |
| do the answers foresee the price better than without the table? | 0.234 and 0.225 against 0.217 and 0.215 (rank correlation): no difference one could rely on | not measured |

Mark for the second try, written before: 85% both ways and 70% the same line. Passed, so it goes in. **It does no harm; that it helps is not proven.** What it does do: 57% of the finds in the second try got the line "an ordinary report in a calm share: nothing", which is what ten thousand cases say.

Seen on the way: a third of the finds of November and December said that the content of the report "is not visible". Since 24 December every report is opened. One gap was left and is closed now: when a press release was attached, the report's own text was dropped,
and with it the terms. Example of the day: XPLR Infrastructure's exhibit was a voting agreement; that the whole company is being bought stood only in the report.
