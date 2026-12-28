# Hong Kong: the two weeks before a large dividend

28 December 2026. In short: a Hong Kong share that is about to pay a dividend of 3% or more of its price rises more than the others in the ten sessions before the day on which a buyer no longer gets it. Counted in 2015 to 2026, then confirmed in 2003 to 2014, years nobody had looked at.

## How it was found
We had asked something else: do one-time dividends lift a share in Australia and Hong Kong as they do in the US? Australia: +2.2%, but only 33 cases (40 were asked for): failed. Hong Kong, notices that speak of a special dividend: +1.6% (t 1.5): failed.
But every large dividend did it there, usual or not, so the rule was written anew and tried on old years.

## The count
Buy at the opening ten sessions before the day, sell at the opening of that day, dividend counted (90% of it for mainland companies: that is what a holder gets). Against the average of all shares with at least HK$10M a day.

| | cases | against the others | after costs | t | years below zero |
|---|---|---|---|---|---|
| 2003 to 2014 (rule and pass mark written before) | 609 | +3.0% | +2.6% | 9 | 0 of 13 |
| 2015 to 2026 (dividend announced before the purchase) | 1,804 | +1.4% | +1.1% | 7.6 | |
| of these since 2021 | 1,144 | +1.1% | +0.7% | | |
| the same shares ten sessions a month earlier | | +1.1% / +0.6% | | | |

By size, after costs (old / new years): 3-4% +2.1 / +1.0; 4-5% +2.0 / +1.0; 5-6.5% +2.5 / +0.5; 6.5-8% +5.2 / +1.7; 8% and more +7.0 / +2.1. Bought later: eight sessions before +1.2%, six +1.0%, four +0.9% (new years, before costs). A stop between 10 and 20% changes nothing.
With eight places, the largest dividend first: 76 trades a year, +2.2% of the account a year at 2.5% each, worst year +0.5% against the Hong Kong market and -1.9% without a hedge.

## Why
Who wants the payment has to buy before a day everybody can see, and the exchange makes companies name it about ten business days ahead. More than half of the gain falls in the last night: the price drops by only 80 to 90% of the dividend, because mainland holders pay 10 to 20% tax on it and value it less.
In the US there is no such run (1,309 cases, 0.0%), in the Nordic countries none either.

## Elsewhere: no
The same trade, marks written before (+1.2%, t 3.5, both halves above zero, and better than the same shares a month earlier):

| | cases | ten sessions up to the day | |
|---|---|---|---|
| Australia, all | 615 | +1.9% (t 6) | looks good, but: |
| Australia, already announced at the purchase | 294 | +0.7% (t 2) | failed |
| Australia, not yet announced | 321 | +3.0% | that is the news of the dividend, nobody can buy it |
| Nordic countries | 558 | +0.9% (t 3.4), since 2021 +0.3% | failed |
| Japan | 1,251 | +0.1% | nothing |
| Taiwan | 3,309 | -0.2% | nothing |
| rest of Europe | 1,825 | +0.7%, since 2021 +0.3% | failed |

Australia taught us to split the cases by whether the dividend was known. Large ones there (6% and more, 38 announced cases, +3.4%) may be worth another look in some years; the tax credit that Australian holders get with a dividend would explain them.
In the five sessions after the day shares lag nearly everywhere: Australia -1.2% (t -4.7), Europe -0.4% (t -4.5), Nordic countries -0.5%, Japan -0.5%, Taiwan -0.3%.

## Weak points
- Only shares that still trade. Part of that is taken out by comparing with others in the same table and with the same share a month earlier.
- 2003 to 2014 we have no notices, so some dividends may not have been announced yet at the purchase. Checked in two other ways, with a mark written before: full-year dividends (day in May to July, known since March or April) +2.5% (354 cases, t 6; asked: +1.5%);
  bought only six sessions before, when the exchange's 14 days of notice had begun, +2.6% (615 cases, t 10; asked: +1%).
- It has become weaker, about half since 2021.
- Two in three cases fall into May and June: then eight places are full, and all of them stand in one market.
- Real accounts cannot buy such small amounts: Hong Kong sells in lots of often US$500 to 3,000. The paper account can.

## An independent check (28 December 2026, 20:55 UTC): trade it smaller
Somebody who had not seen my programs counted everything again, with a plan written first (`hk_dividends_check_plan.md`).
- **The numbers are right:** 1,801 cases +1.42% (mine: 1,804, +1.43%), older years 617 cases +3.03% (mine: 609, +3.0%). 69 of 70 days drawn by lot stand in a notice of the company; in 66 of 70 the day was public before the purchase.
- **It is not simply "good shares":** others with the same yield on the same days do not rise. But the same shares lead by about 0.5% in any ten sessions, and that has to be taken off.
- **It has faded.** After costs (0.52% in and out) and after that usual lead: +1.2 to +1.4% in 2015 to 2020, **-0.2% to +0.5% since 2021**. By year after costs: 2015 +1.9, +1.2, +0.9, +1.0, +1.7, 2020 +1.8, +0.9, -0.1, 0.0, +1.1, 0.0, 2026 +1.5.
- **Everything hangs on the opening.** On the day itself the share opens too high and falls 0.8% until 10:30. Sold at the close of that day, or at the last close before, nothing is left (-0.1% since 2021).
- One trade swings by 7.7%, and since two in three fall into May and June there are only about six independent seasons since 2021.

**And then the fees.** An order in Hong Kong costs at least HK$18 ($2.30) with a cheap broker (price list of Interactive Brokers, read on 28 December 2026). For a position of $124 that is 3.7% in and out, for one of $800 still 0.6%, and 0.2% tax comes on top.
For an account of $10,000 nothing is left. So the rule only **writes its cases down** (`trade: false`); looked at again on 15 July 2027.

## In the bot
`src/tradebot/hkdividends.py`, block `hk_dividend` in `config/strategy.yaml`. Days and amounts come from the exchange's own daily list, "Dividends & Other Entitlements" (www3.hkexnews.hk/reports/doe/eent.htm). The paper account takes 10% off every Hong Kong dividend.
Judged at 40 closed trades: it stays with +0.5% or more after costs against all Hong Kong shares.
Programs: `hk_dividends_old.py.txt` (2003 to 2014), `hk_dividends_practical.py.txt` (both spans), rules as written before: `hk_dividends_rule.md`; other countries: `dividends_elsewhere.py.txt`.
