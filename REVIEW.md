# Review shift: evaluate, reflect, tune (Claude Code on the Ultra plan)

The server makes its own trading decisions (Haiku scans, Sonnet shortlists, Opus calls, the readers, the rules; ideas of Claude Code
sessions come in through `inbox/`), the simulator trades them, and it records everything. **Evaluation, reflection and tuning happen here**, in Claude Code, from the daily export. Nothing the
server does is "judged" until a review shift looks at it.

## 1. Get the data
```
git fetch origin desk-feed main && git checkout main && git pull
git show origin/desk-feed:feed/README.md          # export time
git show origin/desk-feed:feed/REPORT.md          # scorecard: trades, predictions, ideas, rejected ideas
```
Then read as needed from `origin/desk-feed:feed/`: `theses.json` (Opus calls with their reasoning and diligence),
`trades_bot.json` (fills, exits, reasons), `decisions.json` (Sonnet shortlists and pass-reasons, Opus dismissals, risk blocks,
earnings calls), `REPORT.md`'s live test (only trades that were really made count), `pipeline.json` (funnel and spend by stage), `missions_3d.json` (explorer dossiers),
`knowledge_changes.json` (situation notes the server wrote), raw ledger in `ledger/`. Prices: Yahoo chart API (curl works).
`cards.json` (every find: its boxes, who found it, how far it got, what the two readers answered is in `decisions.json` under `card_read`).
**Cover what we missed:** `before` in `cards.json` says which line of our counts (`config/counted.yaml`) fits. Collect the answers that begin with "none fits:" (only the forms `counted` and `questions` ask for it; since 29 December 2026 finds are read with the short form: then go through `what` of the finds by hand), put the same kinds together, and test the most frequent kind over
past years (rule and mark written before any price is loaded). The result becomes a new line of the table, whatever it says. That is how the strict half grows without narrowing what the scouts look for.
Also read `knowledge/tuning_log.md` (what was changed before and why) so changes are judged, not repeated.

First of all look at the machine itself: `git show origin/desk-raw:raw/status.json` (every 30 minutes) has `health` (what is wrong right now),
`errors_since_start`, `code` (which version runs), `disk_free_gb`, and `opus_queue`.

## 2. Evaluate (be quantitative, then explain the mechanism)
**Success = was our reason right, not did the price go our way.** A thesis whose driver happened and whose reasoning held is a
success even if an external factor (market selloff, positioning, an unrelated deal) moved the price against it: record that
factor with `--external-factor` (it goes to `knowledge/external_factors.md`) and treat it as a weighting/sizing/hedging lesson,
not a thesis failure. A price win for the wrong reason is `lucky` and does not count as right. The headline number is
REPORT's "Thesis accuracy"; price statistics are evidence for judging, never the verdict.
- **Trades:** win rate, average R, vs benchmark; for each closed trade: right thesis/bad timing, wrong thesis, sizing, luck.
- **Every stage separately** (REPORT "By source" and "Rejected ideas"): Haiku discards, Sonnet shortlist vs Sonnet passes,
  Opus theses vs Opus dismissals, risk blocks. Which stage adds value, which throws away winners? Read the rejection reasons
  of the biggest misses.
- **Are our ideas better than any other stock of the same kind?** `git show origin/desk-feed:feed/ledger/leads.json > /tmp/leads.json && uv run python scripts/kind_rank.py /tmp/leads.json` (about two minutes).
  50% is chance. Judge every step of the desk (explorers, Sonnet's picks against its rejects, Opus) by this rank, not by "right against the S&P 500", which mostly measures whether small wild stocks fell.
- **Judge the calls that matter** (`uv run tradebot ledger tojudge` against the exported ledger, or REPORT's "TO JUDGE" lines).
  The list is ranked by surprise: the market-adjusted move in units of the stock's own normal volatility (sigma), so a 6%
  move in a utility can outrank a 40% move in a crypto miner. For each one, find out what actually happened and judge the
  call on its signal and reasoning, not the price:
  - did the driver itself happen? (`signal`: played_out / failed / unclear). Before looking anything up, write in the notes WHAT should happen, to WHOM and by WHEN (no date given: ten sessions).
    Only what happened after the idea's day and by that date counts; give source and date. If the idea only repeats news that was out, or names nothing that could happen, write unclear and begin the
    notes with `[no real reason]`. A price move is never proof. Do not look at whether we kept the idea: 383 verdicts were given that way, and they could not be used to compare the two (verdicts.md).
  - what really moved the price? (`cause`: driver / market / other_news / unknown)
  - given what we knew then, was the reasoning (or the reason for rejecting) sound? (`verdict`: reasoning_error,
    signal_missed, right_reason, lucky, unlucky, unrelated)
  **Whatever the verdict (lucky and unrelated included), find the real cause of every big move**: what actually moved it, its
  type, what was observable beforehand and where, and what to look for next time. That goes into the movers bank
  (`knowledge/movers/<driver_type>.md`), which Sonnet, Opus and the explorers read: it is how the desk learns what to hunt for.
  Record it: `uv run tradebot ledger judge L12 signal_missed played_out driver "Rejected as priced in; the Nov 17 report
  confirmed cost relief and the stock re-rated" --confidence 0.6 --actual-driver "Q4 FY26 call guided FY27 protein costs down mid-teens" --driver-type input_cost_shift
  --early-signs "USDA whey prices down 25% from June; peer Simply Good Foods flagged easing in October" --look-for "input cost
  index turning down while the stock still prices peak costs" --by "<model>, REVIEW.md" --source https://...`. Ranking afterwards = surprise x verdict weight x confidence
  ("Calls that teach the most"): a confident call that was wrong for a reason we could have seen ranks highest; a move caused
  by something unrelated ranks near zero. To judge server ideas, first copy the export into a local ledger
  (`mkdir -p /tmp/l && git show origin/desk-feed:feed/ledger/leads.json > /tmp/l/leads.json` etc., then
  `LEDGER_DIR=/tmp/l uv run tradebot ledger judge ...`). Every judgement is also written to `knowledge/judgements.json`;
  commit that file and the server merges it into its live ledger.
- **Calibration:** resolved probability predictions (Brier, hit rate by probability bucket). Are Opus's probabilities and
  expected moves too high or too low? Earnings KPI ranges: hit rate and lean vs consensus.
- **When an idea was wrong, or a big move was missed:** which box or question of `config/flow.yaml` would have caught it? If there is one, why did the answer not? If there is none, add one, with the
  case that put it there in `because`. Tighten what happens to a find, never what may be found. Ideas from cards carry `should`, `by` and `p_happens`: judge those, not the price.
- **Patterns:** cluster errors by security type, tier, direction, horizon, driver kind, market regime. Fewer than ~20 cases
  is a hypothesis, not a finding; say which.
- **Cost:** spend per stage vs what each stage produced.

## 3. Act on it (commit to main; the server pulls within 10 minutes)
Allowed changes, smallest effective change first, one idea per change:
- `knowledge/`: lessons per security (`securities/<T>/lessons.md`), type briefings (`types/<type>/`), `watch.md`, a dated
  note in `knowledge/reviews/YYYY-MM-DD.md`. The server feeds these into Opus's research context, together with its own notes of the same
  kind, which it keeps in `data/notes/` outside the checkout. For a security that has no folder in the repository yet, look first whether
  `feed/knowledge_changes.json` ever showed one: before 24 December 2026 the server wrote into `knowledge/securities/` itself, and a file it
  created there blocks every update when the repository adds one of the same name. Use a new file name (`securities/<T>/review.md`) then.
- `config/strategy.yaml`, `config/risk.yaml` (stops, targets, time stops, tier risk, regime filter), `config/sources.yaml`
  (add or drop sources and news searches). What the owner changed in chat lies in `data/rule_overrides.json` on the server and wins over these files.
- Prompts in `src/tradebot/brain.py` (TRIAGE_SYSTEM, RESEARCH_SYSTEM), `evaluate.py` (EVALUATE_SYSTEM), `explore.py`
  (DIRECTOR_SYSTEM, FREE_SYSTEM, EXPLORER_SYSTEM), `cards.py` (READ_SYSTEM, LOOKUP_SYSTEM; boxes and questions in `config/flow.yaml`), `diligence.py`; tier rules in `brain.tier_for`.
- Budget split in `src/tradebot/budget.py` GROUPS if a stage is starved or wasteful.

Rules: run `uv run pytest -q` before committing any code change; never raise risk limits above risk.yaml's current caps by more
than 25% in one review; never switch to live trading; never touch secrets; record every change in
`knowledge/tuning_log.md` (date, change, evidence, expected effect, how to judge it next time).

## 4. Report
Post nothing to Telegram from here. End with a short summary in the session: what was evaluated, what changed, what to
watch. A deeper weekly review on Saturdays: re-judge the last weeks' changes in `tuning_log.md` and revert what didn't help.

## Scheduled review shift (prompt to paste into a Claude Code scheduled task, daily ~08:40 Sydney)
> You are the daily review shift for an automated paper-trading desk. Attach repo HarryHYu/Trade-Bot with push access and work
> on main. Read REVIEW.md and follow it exactly; the data is on the desk-feed branch (feed/). If there is no export from the
> last 2 days, stop and report that. Evaluate every stage quantitatively, act with the smallest effective changes (tests before
> code commits, log every change in knowledge/tuning_log.md, write knowledge/reviews/YYYY-MM-DD.md; on Saturdays re-judge and
> revert earlier changes), commit, rebase on origin/main and push. Finish with a short summary.
