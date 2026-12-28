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
| also traded in Shanghai or Shenzhen: the old shares are mainland shares, nothing comes free in Hong Kong | 21 | -1.3% (second program -2.9%) | nothing |
| traded only in Hong Kong | 42 | **+12.4% (t 3.4)**, second program +12.3% (t 3.3) | +13.3% (t 4.3) |

In the second group 16 of 42 lost 10% or more on the very day the shares came free, 10 of them 20% or more. Entering that morning still gave +4.6% (t 1.7), one session later nothing.

Against our own story: from 2012 to 2018, when the old holders could not sell in Hong Kong at all, H shares fell around that day too (+5.2% for the short, 25 cases, t 2.8). So either fear of the date does part of the work, or it is luck.

## Fresh cases, rule narrowed first

H shares traded only in Hong Kong, HK$20 million a day, five sessions. Written down before scoring, for the unlocks since 21 November 2026, which neither program had used: three cases, against other young listings +77%
(Able Digital 2687, fell 83%), +36% (CiDi 3881), -1% (Shanghai Bao 2659). The reader who found the idea had seen CiDi. Three cases prove nothing; from now on every case is written down before it happens.

## What failed

- Other young listings when their six months end: +2.9% in five sessions (41 cases of 2012 to 2018, t 2.4). Asked for: t 2.7 and 60 cases. Same direction, not traded.
- H shares after six months, other listings after twelve: nothing.

## What we do with it

- Xunce (3317.HK) short on paper from 29 December, 1% of the account.
- A small rule in the bot (`hkunlock.py`) for the 131 H shares whose year ends by December 2027. It leaves out companies with mainland shares but writes them down as the comparison group.
- Judged when 30 cases are in, or on 30 September 2027: it stays if the short made 4% or more against other young listings in five sessions and the comparison group made clearly less.
- First cases: Biren 6082 (4 January), Zhipu 2513 and Iluvatar 9903 (8 January), Ribo 6938 (11 January), Busy Ming 1768 (28 January). Three of them are Chinese AI names: one bet, not three.
