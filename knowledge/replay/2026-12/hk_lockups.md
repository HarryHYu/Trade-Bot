# When the twelve-month lock-up ends in Hong Kong

28 December 2026. **Short version:** a company from mainland China lists in Hong Kong with a small slice of its shares. The law freezes all older shares for twelve months. On a day known a year ahead they
come free, often five times as many as trade. The share then falls, if the old shares can really be sold in Hong Kong. That is the first pattern of tonight that passed its test, but only just, and with a choice of ours in it.

## The test

Rule written at 12:07 UTC, first price loaded at 12:08. All H shares listed on the main board by an offer from 2019 to 20 November 2025 (the exchange's yearly listing reports), turnover HK$20 million a day or more.
Short at the opening two sessions before the day, covered at the close of the 20th session, measured against other listings that were 3 to 24 months old. Pass mark: 3%, t 2.7, 40 cases, both halves, false dates clearly lower.

| 63 cases in 30 months | first program | second program, written from the text by somebody who did not see the first |
|---|---|---|
| 5 sessions | +8.7% (t 4.5) | +9.2% (t 4.1) |
| 20 sessions | **+7.8% (t 3.5)** | **+7.2% (t 2.9)** |
| typical case | +4.9% | +6.5% |
| first half, second half | +9.7, +6.0 | +7.8, +6.7 |
| false date 60 sessions before, after | -1.1, -1.5 | -1.0, -0.2 |

**What is weak about it**
- Our first program compared only with young listings that trade HK$5 million a day or more. That was not in the written rule. With that choice and the exit counted as the second program does, 20 sessions give +6.0% (t 2.5): below the mark. The mark was passed by both programs, but not under every reading.
- If every month gets one equal vote: +5.9%, t 1.7.
- Without the five best cases +4.2% (t 2.4); second program +3.5% (t 1.7). A few crashes make most of it. Half the cases are from 2026.
- Borrowing: 58 of the 63 were on the exchange's list of shares that may be sold short (those alone +8.3%). What a lender really asked is unknown. After 1% costs and 20% a year for borrowing +5.2% is left.
- A case that goes wrong goes wrong badly: one in ten stood 25% or more against the short at some close, the worst 42%.

## The split that explains it (seen afterwards, so a hint until new cases confirm it)

| | cases | 20 sessions | 5 sessions |
|---|---|---|---|
| also traded in Shanghai or Shenzhen: the old shares are mainland shares, nothing comes free in Hong Kong | 21 | -1.3% (second program -2.9%) | -0.4% (t -0.2) |
| traded only in Hong Kong | 42 | **+12.4% (t 3.4)**, second program +12.3% (t 3.3) | +13.3% (t 4.3) |

In the second group 16 of 42 lost 10% or more on the very day the shares came free, 10 of them 20% or more. Entering that morning still gave +4.6% (t 1.7), one session later nothing.

Against our own story: from 2012 to 2018, when the old holders could not sell in Hong Kong at all, H shares fell around that day too (+5.2% for the short, 25 cases, t 2.8). So either fear of the date does part of the work, or it is luck.

## Two more checks of the reason, the same day

**Do old shares really come free in these cases? Yes, in all that could be read.** The last monthly share count before the day was opened for the 42 companies that trade only in Hong Kong. 38 could be read: in every one old shares had been
turned into Hong Kong shares at the listing, far more than were sold. Those 38: +14.8% in five sessions (t 4.6). The companies with mainland shares, where nothing comes free: -0.4%.

**On which day does it happen? On the day itself.** The 42 cases day by day against the other young listings: the five weeks before -11% together, spread out, no single day of weight; the two sessions before -1.1 and -1.8%; **the day the shares come
free -9.5% (t 3.6)**; the day after -0.8%, the second -1.4%; then nothing for five weeks. Anything that only had to do with the kind of company would not know the day.
Is it worth going in earlier? The 23 sessions before (day -25 to -3) cost 11.1%, but t is only 2.2 (first half of the cases 1.2), against 14.6% and t 4.7 for the five sessions around the day. Not solid enough: the rule stays as it is. After the second day there is nothing left (+1.3% in five weeks).

**Does it also work when frozen shares are turned into Hong Kong shares later ("full circulation")? No.** Rule written before any price: every paper from January 2018 to 15 November 2026 that names the first trading day of such shares,
short at the first opening after the paper, five sessions. 117 papers name a day; with HK$20 million a day and at least a quarter more shares, 22 cases are left (40 were asked for, so no verdict): -1.0% (t -0.5), after 20 sessions +3.6% (t 1.6),
and at a false date 60 sessions later the short did better (+2.0% and +5.8%). All 53 cases from HK$5 million a day: -0.1%. New shares that may be sold are therefore not enough on their own. What is different at the end of the first year: all old
holders come free on one day, and it is the first chance they have. That is a guess.

## Fresh cases, rule narrowed first

H shares traded only in Hong Kong, HK$20 million a day, five sessions. Written down before scoring, for the unlocks since 21 November 2026, which neither program had used: three cases, against other young listings +77%
(Able Digital 2687, fell 83%), +36% (CiDi 3881), -1% (Shanghai Bao 2659). The reader who found the idea had seen CiDi. Three cases prove nothing; from now on every case is written down before it happens.

## What failed

- Other young listings when their six months end: +2.9% in five sessions (41 cases of 2012 to 2018, t 2.4). Asked for: t 2.7 and 60 cases. Same direction, not traded.
- H shares after six months, other listings after twelve: nothing.

- **Australia, end of escrow** (rule fixed first, 74 cases with shares worth something and A$0.5M traded a day): the short lost 0.5% in 20 sessions (t -0.2), false dates the same. In 64 of the 74 cases the share had already been sold short before the day, so whoever wanted to protect himself could.

- **Japan, 90 and 180 days** (rule fixed first; only listings where the big holders still had 5% or more frozen): day 180 +2.4% for the short before costs, +0.9% after (178 cases, t 1.3); day 90 nothing (98). Most of the lag comes in the two weeks before, not on the day.

## What we do with it

- Xunce (3317.HK) short on paper from 29 December, 1% of the account.
- A small rule in the bot (`hkunlock.py`) for the 131 H shares whose year ends by December 2027. It leaves out companies with mainland shares but writes them down as the comparison group.
- Judged when 30 cases are in, or on 30 September 2027: it stays if the short made 4% or more against other young listings in five sessions and the comparison group made clearly less. The count is made with the test program
  (`score_hk_lockups.py.txt`), not with the desk's ledger, which looks at ten sessions against the Hang Seng.
- First cases: 51World 6651 and OneRobotics 6600 (30 December, taken one session late), Biren 6082 (4 January), Zhipu 2513 and Iluvatar 9903 (8 January), Ribo 6938 (11 January), Busy Ming 1768 (28 January). Three of them are Chinese AI names: one bet, not three.

Scripts: `score_hk_lockups.py.txt`, `score_hk_conversions.py.txt`, `score_asx_escrow.py.txt`, `score_japan_lockups.py.txt`.

## One session late, and after a big fall (28 December 2026, 13:56 UTC)

51World lost 19%, Xunce 20% and OneRobotics 9% on 28 December, two sessions before their day: the opening at which the rule sells. It went live after that opening. Is it still worth it a day later? The same 42 companies:

- Short at the opening **one** session before the day, out after four: 11.9% worse than other young listings (t -4.1), 30 of 42 fell.
- A fall of 8% or more the session before does not use it up: 3 cases, all three fell on (-17, -22, -45%). Before the usual entry: 5 cases, 4 fell on. Few cases, but nothing says "too late".

The bot had looked at both shares and left them; probably nobody lent them that hour. From now on a share refused for want of shares to borrow is asked for again until the opening, and on the next evening too.

## A holder promises beforehand to keep his shares: does it still fall? (28 December, 16:32 UTC)

Question and guess written first (`score_hk_promise.py.txt`): with a promise +5% for the short in five sessions, without one +15%; under five cases nothing is decided. Promises were found in the companies' own headlines of the 45 days before entry.

| the 42 companies that trade only in Hong Kong | cases | five sessions against others | right |
|---|---|---|---|
| a holder, the founder or the managers had promised not to sell | 6 | **+19.2%** | 6 of 6 |
| no such notice | 36 | +12.3% | 69% |

**The guess was wrong: a promise by one holder does not hold the share up.** Six cases are few, all from 2026, but not one of them went the other way. The promise takes one seller away; the many others have the same day. It is rather a sign that the company is afraid of the day.
So a promise ends the trade only if it covers most of the shares that come free. Xunce (3317), whose founder's group promised on 28 December, stays as planned.

**And if it has already fallen before the day?** (16:50 UTC, guess first: half as much is left.) Wrong again: after a fall of 20% or more in the five sessions before, the short earned +24% in the next five, 6 of 6 right (entered one session before the day, as Xunce will be; the 36 others +11%). So Xunce's -20% on 28 December is no reason to bet less.
Entered one session before the day instead of two, all 42 earned +13% before costs, 64% right.
