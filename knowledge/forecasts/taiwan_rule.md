# Rule for the December 2026 field (locked 2026-12-29T03:53:10Z)

**Not for scouts.** Nobody who forecasts may see this file, BASELINES.md, results.json, arrays.npz or field.json.

## Question
For each of 100 Taiwanese listed companies: are its December 2026 sales above its November 2026 sales?
Equal counts as no.

## Who forecasts
| Name | Sees |
|---|---|
| Blind model | sheet_blind_0..3 only, no tools |
| Model with numbers | sheet_data_0..3 only, no tools |
| Scout | sheet_data_0..3 plus ten minutes of digging per company, with sources and times noted |
| Baseline | `baseline_chance` in field.json, already fixed |

- The same model runs all three. Each sheet goes to a fresh run; no run sees two kinds of sheet.
- One chance per company, 0.02 to 0.98. A missing answer is scored as 0.50.
- All forecasts are saved with a hash before **31 December 2026, 16:00 UTC** (midnight in Taipei), because the first
  companies may report from 1 January. Later or changed forecasts do not count.

## Answers, 12 January 2027
- Reports are due by the 10th, which is a Sunday, so some may arrive on the 11th.
- Official source: https://openapi.twse.com.tw/v1/opendata/t187ap05_L. Use it once 資料年月 reads 11512.
  Yes if 營業收入-當月營收 (December) > 營業收入-上月營收 (November). Both numbers come from that one file, so a
  restated November counts.
- That file can lag: the November edition is dated 17 December. If it still shows 11511 on 12 January, score
  provisionally from FinMind (TaiwanStockMonthRevenue, 100 requests, inside its hourly quota) and make it final
  when the official file changes. The official file wins.
- A company without a December number by 25 January is dropped for everyone. No other company may be dropped.

## Score
Brier = mean of (chance - answer)^2, answer 1 or 0. Lower is better.
Compare in pairs: for each company d = (Brier of the reference) - (Brier of the forecaster).
Gain = mean of d. Standard error = standard deviation of d / 10 (for 100 companies).

1. **Main test:** scout against baseline.
2. Second: scout against model with numbers (does digging add anything?).
3. Third: model with numbers against baseline; blind model against baseline.

## What counts
- **Main test passes** if the gain is at least 0.02 **and** at least 2 standard errors.
- Tests 2 and 3 need at least 0.02 and 2.4 standard errors, because there are three of them.
- The same limits with a minus sign mean clearly worse. Anything between is "not shown", which is not "no skill".

## Noise to expect
Past scores: 50% for everyone 0.250, baseline 0.21 to 0.23. A scout therefore needs about **0.19 to 0.21** to pass.

| Typical distance of the scout from the baseline | Gain if the scout is right | Standard error | Chance to pass if right | Loss if it knows nothing |
|---|---|---|---|---|
| 10 points | 0.010 | 0.009 | 12% | 0.010 |
| 15 points | 0.021 | 0.012 | 40% | 0.021 |
| 20 points | 0.035 | 0.015 | 62% | 0.036 |
| 25 points | 0.050 | 0.018 | 79% | 0.050 |
| 30 points | 0.066 | 0.019 | 92% | not run |

(Simulated around the baseline chances; a scout that knows nothing passed in fewer than 1 of 1,000 runs.)
So 100 companies show a large edge, not a small one. A real edge of 10 points will usually be missed.

**One December is one draw.** The share of companies that rise swings from 41% to 67% between years, and the table
leaves that out. A forecaster who is merely high in a good December looks skilled. So also report the *levelled* score:
add one constant to each forecaster's log-odds until its mean chance equals the actual share of yes, then compare
again. If the main test passes raw but the levelled gain is zero or less, say "called the month, not the companies".

Also report, without a pass mark: each Brier by sheet, and hits among calls above 0.70 or below 0.30.

## Locked files (sha256)
```
307c2ccd7050d62f0d5729818e68ddc02289bbeaba09d38ab785e8d20b368e7a  field.json
0d774921d64d40e0fa60665040df547b40b0d6465e116f4c679935e28ab629e4  sheet_blind_0.txt
7bfc43e2d1d25875b7add59ac2ce003617ccd889ea8de37facf0e5f494fb62a0  sheet_blind_1.txt
bc601a59b735c11339c0411a0b7d86d5174ce0142b7db2a8d3b531493ca34ad0  sheet_blind_2.txt
cc39eb5079f2fc5882cc97b88e8823ebfb1c13c8af2805af93cd98c2dfd5750d  sheet_blind_3.txt
6318008f35841001e418c29eceaf75bb27c1ff7d0782b9117c93eabd09e352e4  sheet_data_0.txt
e9036154033003fbe2b4c60a7d04a08c8fa2432b51d1aeba3b6dbdfa6ac3c7f6  sheet_data_1.txt
5bf9db73cf9b7369f42d24ea3fac665716be6400269288438325098c892bb251  sheet_data_2.txt
d59b0171bae71bc85abe3d847e6cc69226fd7409d2c2e1c459ab265dd895de89  sheet_data_3.txt
```
