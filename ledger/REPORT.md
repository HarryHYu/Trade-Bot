# Desk scorecard (2026-12-01)

Paper ledger: fixed notional per trade, prices from Yahoo closes. Regenerate with `tradebot ledger report`.

## Thesis accuracy (primary measure: was our reason right?)

Thesis right (our stated reason happened and our reasoning held): 5/9 testable (1 still unclear)
- right thesis, price went against us (external factor): 1
- price went our way for the wrong reason (lucky, not counted as right): 1
- manual: 5/9 theses right
  swamped: TBLD.L: Positioning: the driver was public data already priced (+30% run, broker targets ~9p), so the confirming RNS was sold; plus AIM small-cap risk-off.

Everything below is price outcome: evidence for judging theses, not the verdict itself.

## Trades

| id | ticker | side | opened | entry | status | last/exit | return | R | vs benchmark | conv |
|---|---|---|---|---|---|---|---|---|---|---|
| T1 | OSUR | long | 2026-10-27 | 4.17 | closed stop (3.85 close rule and 3.50 stop) | 3.46 | -17.0% | -1.06 | -14.7% | 3 |
| T2 | RIG | long | 2026-10-30 | 6.76 | closed exit_by | 6.23 | -7.8% | -0.75 | -7.4% | 2 |
| T3 | W | long | 2026-10-30 | 118.6 | closed stop (close below 112) / T-1 | 111.3 | -6.1% | - | -5.9% | 2.5 |
| T4 | FIGS | long | 2026-10-30 | 21.44 | closed exit_by | 21.94 | +2.3% | 0.26 | +0.9% | 2 |
| T5 | TBLD.L | long | 2026-10-30 | 12.25 | closed stop | 10.6 | -13.5% | -1.00 | -13.1% | 3 |
| T7 | NVDA | short | 2026-11-27 | 147.3 | open | 156.7 | -6.3% | -0.41 | -4.9% | 4 |
| T8 | CRWV | short | 2026-11-27 | 43.16 | open | 51.03 | -18.2% | -0.76 | -16.8% | 3 |
| T9 | GLXY | short | 2026-11-27 | 11.66 | open | 12.68 | -8.7% | -0.44 | -7.3% | 3 |
| T10 | SMCI | short | 2026-11-27 | 24.24 | open | 25.62 | -5.7% | -0.38 | -4.3% | 3 |
| T11 | CORZ | short | 2026-11-27 | 11.42 | open | 12.63 | -10.6% | -0.58 | -9.1% | 3 |
| T12 | IREN | short | 2026-11-27 | 13.64 | open | 15.78 | -15.7% | -0.65 | -14.3% | 3 |
| T13 | AVGO | short | 2026-11-27 | 323 | open | 341.9 | -5.8% | -0.56 | -4.4% | 3 |
| T14 | SGRO.L | long | 2026-11-30 | 911.4 | open | 921.6 | +1.1% | 0.53 | +0.3% | 3 |

**Closed trades:** 5 | win rate 20% | average return -8.4% | average R -0.64 | profit factor 0.05 | average vs benchmark -8.1% | average hold 7 days

**Paper equity (official record, informal trades excluded):** $9,579 from $10,000 (-4.2%)

**Informal / backdated trades** (8, tagged 'informal', rule-based, hindsight-prone): P&L $-701 on $8,000 notional. Not part of the official record.

## Predictions

Resolved 9: hit rate 5/8 | leaned the right way vs consensus 6/6 | mean Brier 0.490 (0 perfect, 0.25 = coin flip)

| id | made | subject | question | call | resolve by | status | actual | score |
|---|---|---|---|---|---|---|---|---|
| P1 | 2026-10-27 | RBLX | Q3 bookings $M | 1600-1680 (pt 1640, cons 1630) | 2026-10-29 | resolved | 1697 | hit=False, error_pct=3.48, beat_consensus_call=True |
| P2 | 2026-10-27 | RBLX | Q3 DAU M | 130-140 (pt 134, cons 130.65) | 2026-10-29 | resolved | 138 | hit=True, error_pct=2.99, beat_consensus_call=True |
| P3 | 2026-10-27 | RBLX | Q3 hours B | 32-35 (pt 33.5, cons 32.24) | 2026-10-29 | resolved | 34 | hit=True, error_pct=1.49, beat_consensus_call=True |
| P4 | 2026-10-27 | RBLX | Q4 bookings guide midpoint $M | 1900-2050 (pt 1975, cons 2000) | 2026-10-29 | resolved | 1945 | hit=True, error_pct=-1.52, beat_consensus_call=True |
| P5 | 2026-10-27 | RBLX | Q3 bookings per hour YoY | down | 2026-10-29 | resolved | up | hit=False |
| P6 | 2026-10-27 | OSUR | Q3 revenue $M (called a beat) | 31.0-31.8 (pt 31.4, cons 30.87) | 2026-11-09 | resolved | 30.9 | hit=False, error_pct=-1.59, beat_consensus_call=True |
| P7 | 2026-10-30 | OSUR | Q4 revenue guide midpoint $M | 30-33 (pt 31.5, cons 31.7) | 2026-11-09 | resolved | 31.0 | hit=True, error_pct=-1.59, beat_consensus_call=True |
| P8 | 2026-10-30 | Brent | Oil falls after the midterms (by Nov 6) | down | 2026-11-06 | resolved | down | hit=True |
| P9 | 2026-11-13 | S&P 500 | Closes >=10% below its 2026 closing high (7818.93) by 2027-02-13 | p=0.3 | 2027-02-13 | resolved | 6910.39013671875 | happened=True, brier=0.49 |
| P10 | 2026-11-13 | S&P 500 | Closes >=20% below its 2026 closing high by 2027-11-13 | p=0.25 | 2027-11-13 | open | - | - |
| P11 | 2026-11-13 | S&P 500 | Closes >=30% below its 2026 closing high by 2027-11-13 | p=0.1 | 2027-11-13 | open | - | - |
| P12 | 2026-11-13 | SMH | Below its 2026-11-13 close (486.75) on 2027-05-13 (AI stocks lose or go nowhere) | p=0.55 | 2027-05-13 | open | - | - |
| P13 | 2026-11-13 | BTC | Weekly close below $58,500 before 2027-03-31 (capitulation leg) | p=0.4 | 2027-03-31 | open | - | - |
| P14 | 2026-11-13 | BTC | Above $82,000 on 2026-12-31 | p=0.2 | 2026-12-31 | open | - | - |

## Leads (every idea, traded or not, scored by what the price did since)

Edge = move relative to the benchmark in the direction of our stance (avoid counts as a bet against).

| id | flagged | ticker | stance | acted | ref | now | move | benchmark | edge | idea |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 | 2026-10-27 | RBLX | pass | no | 54.47 | 58.03 | +6.5% | -4.0% | - | Q3 print: engagement beat noticed, no edge on the move |
| L2 | 2026-10-27 | CAPR | pass | no | 6.1 | 1.925 | -68.4% | -4.0% | - | FDA decision Nov 22 priced as a lottery, no probability edge |
| L3 | 2026-10-27 | RAPP | watch_long | no | 27.54 | 27.13 | -1.5% | -4.0% | +2.5% | Cluster insider buying after bipolar Ph2 dip; long-horizon only |
| L4 | 2026-10-27 | PSX | watch_short | no | 268.5 | 250.8 | -6.6% | -4.0% | +2.6% | Refiners price peak cracks as durable while diesel cracks fall |
| L5 | 2026-10-27 | VLO | watch_short | no | 387.3 | 351.4 | -9.3% | -4.0% | +5.3% | Refiners price peak cracks as durable while diesel cracks fall |
| L6 | 2026-10-27 | MPC | watch_short | no | 436 | 379.9 | -12.9% | -4.0% | +8.9% | Refiners price peak cracks as durable while diesel cracks fall |
| L7 | 2026-10-27 | DINO | watch_short | no | 114.2 | 92.17 | -19.3% | -4.0% | +15.3% | Refiners price peak cracks as durable while diesel cracks fall |
| L8 | 2026-10-27 | PBF | watch_short | no | 73.63 | 60.36 | -18.0% | -4.0% | +14.0% | Refiners price peak cracks as durable while diesel cracks fall |
| L9 | 2026-10-27 | CVI | watch_short | no | 57.43 | 31.7 | -44.8% | -4.0% | +40.8% | Refiners price peak cracks as durable while diesel cracks fall |
| L10 | 2026-10-27 | DK | watch_short | no | 70.3 | 56.11 | -20.2% | -4.0% | +16.2% | Refiners price peak cracks as durable while diesel cracks fall |
| L11 | 2026-10-27 | URA | watch_long | no | 35.86 | 30.49 | -15.0% | -4.0% | -11.0% | Uranium term price 19-yr high vs miners -42%; sulfur/acid chain not the trigger yet |
| L12 | 2026-10-27 | MOS | pass | no | 18.79 | 21.48 | +14.3% | -4.0% | - | Sulfur shock losers already priced |
| L13 | 2026-10-27 | 036570.KS | watch_long | no | 1.987e+05 | 1.882e+05 | -5.3% | -7.4% | +2.1% | AION 2 retention better than past NCSoft launches; market prices a fade |
| L14 | 2026-10-27 | ALI=F | watch | no | 3285 | 2822 | -14.1% | -4.0% | - | Aluminium falling despite Gulf supply risk: unexplained |
| L15 | 2026-10-27 | APT | watch_long | no | 5.44 | 6.17 | +13.4% | -4.0% | +17.4% | Ebola outside Africa would re-rate PPE micro-caps (armed playbook) |
| L16 | 2026-10-27 | LAKE | watch_long | no | 9.16 | 9.5 | +3.7% | -4.0% | +7.7% | Ebola PPE playbook |
| L17 | 2026-10-27 | OSUR | long | yes | 4.16 | 3.59 | -13.7% | -4.0% | -9.7% | Ebola rapid test + cash floor + activist |
| L18 | 2026-10-30 | TBLD.L | long | yes | 13 | 9.5 | -26.9% | +0.5% | -27.4% | Probably Stolen Steam record |
| L19 | 2026-10-29 | BRBR | watch_long | no | 9.06 | 16.3 | +79.9% | -4.0% | +83.9% | Whey protein costs easing from June record; needs FY27 cost commentary (Nov 17) |
| L20 | 2026-10-29 | SFD | pass | no | 18.55 | 18.57 | +0.1% | -4.0% | - | Lean hogs at 2020 lows, packer already priced |
| L21 | 2026-11-03 | BZ=F | watch_short | no | 103.6 | 92.02 | -11.2% | -2.0% | +9.1% | Oil falls after the midterms on peace/Hormuz headlines (planned Nov 4 entry) |
| L22 | 2026-10-29 | RIG | long | yes | 6.69 | 5.21 | -22.1% | -4.0% | -18.2% | Oil beta ride, exit by Nov 2 |
| L23 | 2026-10-29 | W | long | yes | 120.1 | 100.4 | -16.4% | -4.0% | -12.4% | Momentum ride, exit by Nov 3 |
| L24 | 2026-10-29 | FIGS | long | yes | 21.56 | 22.86 | +6.0% | -4.0% | +10.0% | Momentum ride, exit by Nov 4 |
| L25 | 2026-10-29 | EL | pass | no | 108.8 | 116.5 | +7.0% | -4.0% | - | Run-up into print, no edge either way |
| L26 | 2026-10-29 | CART | pass | no | 57.11 | 57.17 | +0.1% | -4.0% | - | DoorDash deal spread, not an earnings trade |
| L27 | 2026-10-29 | PLNT | avoid | no | 53.72 | 57 | +6.1% | -4.0% | -10.1% | Rebound fading into print |
| L28 | 2026-10-29 | MRNA | pass | no | 222.8 | 238.5 | +7.1% | -4.0% | - | Cancer vaccine win fully priced |
| L29 | 2026-10-29 | TTWO | avoid | no | 193.4 | 240.8 | +24.5% | -4.0% | -28.5% | Falling into GTA VI launch, no run-up to ride |
| L30 | 2026-10-29 | IREN | avoid | no | 26.25 | 15.78 | -39.9% | -4.0% | +35.9% | AI/miner rebound: wait for earnings/CPI/NVDA |
| L31 | 2026-10-29 | CIFR | avoid | no | 8.1 | 6.87 | -15.2% | -4.0% | +11.2% | AI/miner rebound: wait |
| L32 | 2026-10-29 | COHR | avoid | no | 237.2 | 265.9 | +12.1% | -4.0% | -16.0% | AI optics rebound: wait |
| L33 | 2026-10-29 | SITM | avoid | no | 488.1 | 463.5 | -5.0% | -4.0% | +1.1% | AI rebound: wait |
| L34 | 2026-11-05 | MYR.AX | avoid | no | 0.25 | 0.215 | -14.0% | -0.3% | +13.7% | David Jones collapse: don't chase Myer at 0.25, buy 0.21-0.22 or on closure list |
| L35 | 2026-11-05 | SCG.AX | watch_long | no | 3.61 | 3.69 | +2.2% | -0.3% | +2.5% | DJ closures hand Scentre back cheap space (needs closure list) |
| L36 | 2026-11-05 | ABY.AX | watch_long | no | 0.265 | 0.16 | -39.6% | -0.3% | -39.4% | Prestige beauty share from DJ; tiny cap (needs closure list/AGM) |
| L37 | 2026-11-12 | NVDA | pass | no | 166.2 | 156.7 | -5.7% | -2.4% | - | CEO resignation/Megaspeed: stay out until the Nov 17 print |
| L38 | 2026-11-12 | AMD | avoid | no | 585.3 | 463.7 | -20.8% | -2.4% | +18.4% | Rotation winner already priced after +21% week |
| L39 | 2026-11-12 | GDS | pass | no | 20.05 | 13.62 | -32.1% | -2.4% | - | Possible Megaspeed data-centre link (speculative) |
| L40 | 2026-11-12 | CRCL | watch_long | no | 63.82 | 49.52 | -22.4% | -2.4% | -20.0% | Stablecoin rule effective Jan 18 vs beaten-down issuer |
| L41 | 2026-11-13 | BTC-USD | pass | no | 6.825e+04 | 6.025e+04 | -11.7% | -2.0% | - | No position: long on weekly close > 75k, risk-off < 58.5k |

**Directional leads:** 20/30 right vs benchmark | average edge +4.2%
By source:
- manual: 20/30 right vs benchmark, average edge +4.2%
Calls that teach the most (judged by a review shift on signal and reasoning, ranked by surprise x verdict x confidence):
  LUCKY BRBR watch_long (manual, 2026-10-29): +5.4 sigma, signal failed, moved by other_news. Re-rated for a different reason than ours: management did NOT confirm cost relief (FY27 protein inflation guided high single digits, proteins ~70% hedged). Stoc
  SIGNAL_MISSED TTWO avoid (manual, 2026-10-29): -2.9 sigma, signal failed, moved by driver. We avoided because it was drifting lower into earnings/launch, but both catalysts were dated and public and the evidence pointed up (record pre-order trackers, 
  LUCKY CVI watch_short (manual, 2026-10-27): +2.6 sigma, signal played_out, moved by other_news. Our driver happened (cracks fell, refiners de-rated: about the half of the drop it shares with DINO's -24%), but the biggest leg came from a levered, dilutive a
  RIGHT_REASON IREN avoid (manual, 2026-10-29): +1.5 sigma, signal played_out, moved by other_news. 'Wait for confirmation' was right: confirmation never came (unfunded capex gap, slipped ARR target) and even Nvidia's beat did not stop the slide. The bulk of t
  SIGNAL_MISSED ABY.AX watch_long (manual, 2026-11-05): -1.6 sigma, signal failed, moved by other_news. Share-gain thesis failed outright (revenue -8%, no mention of David Jones). Execution risk was visible in the August FY26 report: EBITDA -39%, a new distributio
  RIGHT_REASON DINO watch_short (manual, 2026-10-27): +1.2 sigma, signal played_out, moved by driver. Played out as stated: cracks fell from the peak and the market stopped capitalising peak margins despite a huge Q3 beat; moves tracked peers on sector days with
  LUCKY AMD avoid (manual, 2026-11-12): +1.1 sigma, signal played_out, moved by other_news. 'Already priced' played out for the first leg (-8.8% the next day, -9% by Nov 18), but about two thirds of the fall came from an unforeseeable short-seller repo
  UNLUCKY TBLD.L long (manual, 2026-10-30): -1.6 sigma, signal played_out, moved by other_news. Thesis right: the game was a record hit and the company confirmed it (>1M copies, FY guided ahead). The price was swamped by positioning: the public Steam data 
- acted on: 1/5 right, average edge -11.6%
- not acted on: 19/25 right, average edge +7.4%

## Rejected ideas (paper-tracked so we learn whether rejecting them was right)

Edge here is a bet AGAINST the idea's implied direction: positive = good rejection, negative = we threw away a winner.

- filter: 0/5 rejections right, average +0.0% (negative = we threw away winners)

| id | flagged | ticker | implied | stage | ref | now | move | edge | why rejected | idea |
|---|---|---|---|---|---|---|---|---|---|---|
| L42 | 2026-12-01 | HRTX | long | filter | 0.3036 | 0.3027 | +0.0% | -0.0% | backtest: price below 1 at flag date | HRTX agreed on Nov 8 to sell substantially all assets to CorMedix for $145M cash, 14.58M CRMD shares and royalties/earn- |
| L43 | 2026-12-01 | BZAI | short | filter | 0.1741 | 0.1712 | +0.0% | +0.0% | backtest: price below 1 at flag date | Item 4.02 non-reliance on FY2025 and six unaudited quarters through Q2 2026. Cause is revenue recognition on China custo |
| L44 | 2026-12-01 | VVOS | short | filter | 0.0287 | 0.025 | +0.0% | +0.0% | backtest: price below 1 at flag date | Nasdaq notice that a sub-$0.10 bid triggers suspension with no compliance period. Vivos went from a routine bid-price no |
| L45 | 2026-12-01 | PEN.AX | short | filter | 0.15 | 0.15 | +0.0% | +0.0% | backtest: price below 1 at flag date | Cyber shutdown of Lance since 20 Nov. Company reaffirmed CY2027 guidance on 29 Oct, then said on 25 Nov it cannot assess |
| L46 | 2026-12-01 | VIVK | short | filter | 1.39 | 1.37 | +0.0% | +0.0% | backtest: about $0.10 pre-split at the flag date (history is split-adjusted); untradable micro-cap | Vivakor reverse split dilution |
