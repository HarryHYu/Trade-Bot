# Slow bets (1 January 2027)

## Why there is a lane for them
The desk sold every reader's trade after five sessions and nothing was held over thirty. Each link had to stand in a paper, the effect had to come within six weeks, two readers had to agree, and the market's own rise
was hedged away. A big trend cannot be owned like that. Pop Mart (9992.HK, closes of 2024 to 2026), average of all starting days:

| year | held 5 sessions | held 126 sessions | worst fall from a high |
|---|---|---|---|
| 2024 | +3.4% | +145% | 15% |
| 2025 | +2.0% | +30% | 44% |
| 2026 | -0.4% | -18% | (-57% from the peak of August 2025) |

One share, chosen because it is known to have risen: this shows what holding does to a trend, not that we can find one. Task 136 in December: with our table of "never works" in front of them the readers wanted 2 of 30 later winners,
without it 10 of 30.

## The lane
`src/tradebot/hunch.py`, terms under `hunch` in `config/strategy.yaml`. The stop (30%) and the trail (35% of the best price) are guesses. What decides is written in the diary (slow-bets-first-look).

## Gas on the weather forecast
Rule written before any price was looked at. Forecast of the US weather agency for seven days, heating need weighted by where gas is burned (ftp.cpc.ncep.noaa.gov, one file a day since October 2014, 1,723 winter days), against the
mean of the same days of the ten years before. LEVEL: 15% above normal buy, 15% below bet against. CHANGE: the same with the difference to the forecast of five days before. In at the opening after the forecast's day, one trade at
a time, fund UNG, 0.3% costs. Asked: +2% a trade, t of 2, both halves above zero.

| rule | held | trades | each | t | right | to 2020 | since |
|---|---|---|---|---|---|---|---|
| LEVEL | 1 | 503 | -0.22% | -1.3 | 47% | -0.32% | -0.12% |
| LEVEL | 5 | 145 | -0.20% | -0.3 | 48% | -0.15% | -0.26% |
| LEVEL | 10 | 85 | -0.53% | -0.4 | 46% | -0.79% | -0.31% |
| CHANGE | 1 | 382 | +0.03% | 0.1 | 50% | -0.40% | +0.41% |
| CHANGE | 5 | 129 | +0.11% | 0.1 | 46% | -0.53% | +0.74% |
| CHANGE | 10 | 82 | +0.54% | 0.4 | 48% | -1.02% | +1.95% |

Not passed. Buying on cold lost 0.9 to 1.0% in five sessions, betting against gas on mild days made 0.3 to 1.1%, which is mostly the fund's own decay. Over the very five days in which the forecast changed, price and change went
together only weakly (correlation 0.1). The forecast is in the `weather` list of the scouts' tool all the same, with this result beside it: only together with something else can it be a reason.
