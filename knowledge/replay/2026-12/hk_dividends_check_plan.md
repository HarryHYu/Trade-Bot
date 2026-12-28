# Plan of the check (written 28 Dec 2026, 20:03 UTC, before any return is computed by me)
Own loader from the raw files (hkfactory/px, spabroad/px). Nothing imported from hk4/hk5/old/prac.
Base definition: session = day on which 100+ shares have volume. Case = Yahoo dividend on E; yield = dividend / close of E-11, 3% <= y < 25%;
turnover = mean close*volume of the 20 sessions before entry, >= HK$10M; buy open E-10, sell open E; volume > 0 on both days; no other dividend in between; dividend 90% for CNE1, else 100%.
Benchmark 1 (theirs): equal-weighted, all shares over the same turnover on the same days, itself left out.
Benchmark 2 (mine): same days, same turnover floor, shares in the same class of trailing 12-month dividend yield (0, 0-2, 2-4, 4-6, 6-9, 9+ %) that are NOT within E-10..E of an own ex-day of 1%+.
Benchmark 3: the index tracker (2800.HK) if Yahoo gives it: what a real hedge gives. Also no benchmark at all.
Error bars: groups = ISO weeks (theirs) AND calendar months (windows overlap) AND shares.
DOUBTFUL (fixed now; each thrown out alone, then all together):
 a later or nearby split/bonus event (any split event from E-40 on); b any session without volume in E-30..E; c same share has another dividend within 25 sessions either side; d several dividends booked on the same day or amount equal to the one of < 40 sessions earlier;
 e yield more than 2.5 times the median of the share's other dividend yields (possible unit error) or 12%+; f opening on entry or exit more than 8% from the previous close (dividend added back on E); g prices under HK$0.50; h the close of E-1/open of E night move (dividend added back) beyond +-8%;
 i one-day jump >= 15% inside the window; j prices with 5+ equal closes in E-20..E-1.
 Note: f,h,i throw out on the outcome, both signs alike.
Wrong ex-day: 40+ random cases against the notice (ex-date and amount in the PDF); and night drop / dividend, with the largest fall on E-3..E+3 looked up.
Look-ahead: 25+ random 2015-26 cases: find the first notice that gives amount AND ex-date (or book-closure dates); time before the opening of E-10? 2003-14: PDF of random cases if the exchange search gives them; plus result without cases with a 4%+ day in the window (and, fair twin: without 4%+ days in the placebo too).
Fading: by year, 2021-26, 2024-26 with 95% range; excess over own normal minus costs (theirs 0.37-0.5%; mine: stamp duty of the day both ways, fees 0.02%, commission 0.06%, one tick for the spread).
What would make me say no: strict-clean excess over benchmark 2 after costs below +0.3% in 2021-26, or amount/ex-day unknown before entry in more than 15% of the sample, or result only in the night.
