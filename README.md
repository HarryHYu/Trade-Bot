# Trade-Bot

**[The paper desk right now](https://github.com/HarryHYu/Trade-Bot/tree/desk-page)**: what it holds and why, new ideas, what it threw away and why, what it costs. Renewed every half hour.

Research-driven trading bot. It reads niche sources constantly, finds one clear real-world driver
before it is priced in, interrogates it, sizes and hedges it, asks your phone for approval, trades,
and learns from every outcome.

```
collectors (every 10 min) -> Haiku triage (every 5 min) -> leads
leads -> Opus research with web search (every 30 min) -> thesis with 6 checks -> conviction tier
thesis -> risk engine sizing + hard limits -> proposal -> Telegram Approve/Reject
approved -> Alpaca bracket order (stop + target) -> fills tracked -> post-mortem -> lessons in knowledge/
```

| Piece | File |
|---|---|
| Sources (edit freely) | `config/sources.yaml` |
| Risk limits (code-enforced) | `config/risk.yaml` |
| Collectors | `src/tradebot/collectors.py` |
| Triage, research, thesis, tiers | `src/tradebot/brain.py` |
| Knowledge base (profiles, situations, lessons, type briefings) | `knowledge/`, `src/tradebot/knowledge.py` |
| Claude client, two-key rotation, spend cap | `src/tradebot/llm.py` |
| Broker, sizing, approval gate | `broker.py`, `risk.py`, `execution.py` |
| Phone | `telegram.py` |
| Learning loop | `reflection.py` |

Safety: paper by default. Live needs `ALPACA_PAPER=false` **and** `TRADING_LIVE_CONFIRM=yes`.
Approval mode starts `manual`. `/halt` and `/flatten` work from Telegram at any time.

## Setup

Full walkthrough: [docs/SERVER_SETUP.md](docs/SERVER_SETUP.md)


1. Get keys: two Anthropic Console keys, Alpaca paper keys, a Telegram bot token from BotFather,
   a Reddit "script" app, a YouTube Data API key, a free healthchecks.io URL.
2. Telegram chat ID: message your bot once, then open
   `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `message.chat.id`.
3. Cloud server: Ubuntu 24.04, 2 vCPU / 4 GB (Hetzner, DigitalOcean or Vultr).
4. On the server:
   ```bash
   git clone https://github.com/HarryHYu/Trade-Bot.git && cd Trade-Bot
   bash deploy/install.sh        # creates .env, edit it, then run again
   docker compose -f deploy/docker-compose.yml exec bot tradebot check
   ```

## Trading style: act now

Lots of trades on drivers that are visibly happening now. Buy as the move starts, ride it while the driver and the
trend hold, cut dead money fast. No bets that need an event months away (`config/strategy.yaml`).

- Fast lane: breaking, high-priority leads get a 3-agent check (news verification, priced-in, red team) within
  minutes and enter at small size. (The full 8-specialist review is switched off, see below.)
- Exits are bot-managed every minute: initial stop at 1.5 ATR, stop to breakeven at +0.75R, trailing stop from +1R,
  hard target at 3R or the expected move, a dead-money time stop after 10 trading days for trades not yet up 1R, and
  an immediate exit if the thesis is killed. Winners are never time-stopped.
- Risk: 0.5% of equity per trade, up to 20 positions, 8% max per name. One index position hedges the net exposure of the reader trades (`hedge.py`).
- Three short rules trade without a model: companies from mainland China two sessions before their first year in Hong Kong ends and the old shares may be sold (`hkunlock.py`, evidence `hk_lockups.md`), very volatile stocks that file to issue new shares (`newshares.py`), and stocks that were halted for rising too fast (`scan.py`). A fourth, stocks that doubled within five sessions, is only watched since 24 December 2026: with corrected prices it did not pass its test. Only where the shares can be borrowed. Evidence: `new_shares.md`, `doubled.md` and `halts.md` in `knowledge/replay/2026-12/`.

## Research quality: multi-agent diligence

**Switched off since 29 December 2026** (`full_diligence` in `config/strategy.yaml`): $243 in a month and 44 times "only watch" out of 44. The emergency lane keeps its short check by three.

Any thesis that clears the first pass goes to eight specialists in parallel, each with one narrow brief
and primary-source data tools (SEC filings and XBRL financials, USAspending federal awards, prices,
options) plus web search/fetch:

| Specialist | Checks |
|---|---|
| filings | every filing since last results: 8-K, 10-Q, 13D/13G, Form 4, dilution |
| financial_quality | one-offs behind profits, cash burn, net cash per share, EV |
| product_scope | exact regulator authorisation and its limits |
| buyer_channel | who pays, whether they are allowed to buy, evidence of orders |
| materiality | driver revenue vs company revenue and market cap, with arithmetic |
| competition | who else serves the demand, and threats to the core business |
| priced_in | price reaction at each key date, consensus, implied move, crowding |
| red_team | the strongest case that the thesis is wrong |

Every claim must carry a value and a source URL. A verifier re-opens every source and marks each claim
confirmed, wrong or unverifiable. A judge (Claude Fable 5.1) sets the tier, and hard rules in code cap it:
a failed product_scope, buyer_channel or materiality, or a wrong claim without which the idea falls, means no trade; any other
wrong claim, over 20% unverifiable claims or a red-team fail caps at small; any concern caps at standard.
Run it by hand: `tradebot diligence OSUR "only FDA-EUA Bundibugyo rapid test, activist sale pressure"`.
Budget: `MAX_DILIGENCE_PER_DAY` (default 2). A full run costs roughly $10, so 2 a day is about $600 a month; raise it when the hit rate justifies it.

## Telegram

One bot, one private group. Any normal message is a chat with Claude (Opus 5.5), which can read the
database and knowledge base, check the account, search the web, make charts and send files. Send it
photos, screenshots, PDFs and text files. Rule changes come back as a button to confirm.

1. BotFather: `/newbot`, keep the token. Then `/setprivacy` -> Disable, so it can read group messages.
2. Make a Telegram group, turn on **Topics** in group settings, add the bot and make it admin.
3. Send a message in the group, open `https://api.telegram.org/bot<TOKEN>/getUpdates`, and copy the
   group's `chat.id` (starts with -100) into `TELEGRAM_CHAT_ID`. Put your own `from.id` in
   `TELEGRAM_ALLOWED_USER_IDS`.
4. On first start the bot creates topics: Proposals, Alerts, Brief, Research, Chat.
   Mute the ones you don't need pinging. A DM chat ID also works; everything then lands in the DM.

## Local commands
```bash
uv sync
uv run tradebot check      # verify credentials
uv run tradebot collect    # one collection pass
uv run tradebot triage     # triage pending items
uv run tradebot research   # research the top lead
uv run tradebot brief      # print the daily brief
uv run pytest
```

## Not built yet
Earnings protocol timeline (T-21 to T+1), commodities fast-lane playbooks with armed orders,
options instruments, watch-mode active re-search, browser tool for Claude, collector auto-writing,
shadow-mode parameter testing, web portal, voice notes in chat. The schema already has `Prediction` for earnings.

## Exploration swarm (default mode)
The API does the wide, cheap work; deep research and trade decisions happen in Claude Code sessions on the Ultra plan.
- **Haiku triage** reads every collected item (33+ news searches, RSS, Steam, SEC) and flags drivers, ticker or not.
- **Finding is free.** Of ~12 missions an hour half are *free*: an explorer without any assignment, who gets only a random place to begin and a way of looking
  (`starts` in `config/flow.yaml`) and brings back whatever makes a well-read person say "wait, what?". The other half are angles picked by the **Sonnet director** (events, themes,
  companies, chains, sweeps, and links between two finds that nobody has put together); code strikes out those that go back to a story of the last three days without a new dated fact.
- **Haiku explorers** (6 at a time) run each mission: Bing/Google News, GDELT, page reading with link-following, SEC filings, prices, a few paid web searches, and `whats_moving`
  (`pulse.py`): page views, searches, app and game charts, bets, shortages, disasters, counted at the source. Triage marks what is *odd*, and that is kept whatever it seems to be worth.
- **What happens to a find is strict** (`cards.py`, the boxes and questions are in `config/flow.yaml`): every find goes on a card with the same boxes; code adds price since the news, value, sales,
  filings; an empty box or a made-up web address is sent back once to be looked up, then marked NOT FOUND and the card goes on; if more cards wait than can be read (40 a day), Sonnet compares them side by side and picks; a first reader fills in the form and may have the one fact looked up that would turn his answer round, a second one reads what the first would trade (since 29 December 2026; before, both read everything). It is the same form, word for word as for filings (`cards.form: short`; until 29 December 2026 nine questions and our table of counts came first, and next to nothing got through);
  an answer with a hole is sent back; "no" needs an amount or a date; what is refused is followed on paper. Trades from cards are half the size of the
  tested readers' and together at most 15% of the account. When something goes wrong or is missed: add a box or a question there, never a limit on what
  may be looked at.
- **Sonnet collator** (5x a day) turns flags + dossiers into a ranked to-do list: Telegram Research topic, `data/digests/`,
  and the `desk-feed` branch if `GITHUB_FEED_TOKEN` is set.
- Spend is paced: all monthly key credit (`ANTHROPIC_KEY_CREDITS_USD`, capped by `MONTHLY_SPEND_CAP_USD`) minus `PIPELINE_RESERVE_USD`
  (default 15) is spread evenly over the days left in the month. `PIPELINE_BUDGET_USD_MONTH` overrides it with a fixed number.
  `/missions` shows today's allowance and the latest missions; `/set ENABLED_JOBS ...` and `/pause` switch jobs off.


## Autonomous paper desk (default since 2026-11-28)
Everything runs on the server by itself; the API does all of it and the ledger judges it.

| Stage | Model | Cadence | Output |
|---|---|---|---|
| Collectors | none | every 10 min | items (news searches, RSS, SEC, Steam, Roblox, web pages) |
| Triage | Haiku | every 5 min | flags (drivers, with or without tickers) |
| Director + explorers | Sonnet + Haiku swarm | hourly / continuous | missions and dossiers (facts with sources), half of them without an assignment |
| Cards | code, Haiku for empty boxes, two Opus readers | every 3 min; read after the readers' four runs | every find in the same boxes, the same form, a trade or a refusal with a fact (source "cards") |
| Evaluator | Sonnet | hourly | shortlist of candidates with an angle (also scored as ideas, source "sonnet") |
| Research + diligence | Opus (specialists Sonnet, judge Opus) | every 30 min, 2 at a time, daily cap | theses with tier, probability, move, horizon (scored, source "opus") |
| Earnings protocol | Opus | daily | KPI ranges and reaction calls (scored after the report) |
| Execution | code | every minute | paper trades in the built-in simulator, auto-approved (`PAPER_AUTOTRADE`) with stops, trailing, targets, time stops |
| Ledger | code | on every thesis, fill and exit | `data/ledger/` on the server: trades, predictions (self-resolving from prices), ideas |
| Daily review | code | 08:20 Sydney | Telegram Brief: account, positions, last 24h, scorecard by source, budget, equity chart |
| Export | code | 09:17 Sydney | everything above to the `desk-feed` branch for the review shift |
| Review and tuning | Claude Code (Ultra plan), see REVIEW.md | daily | lessons, config and prompt changes committed to main; the server pulls them |

Spend is paced by `budget.py`: the month's credit (minus `PIPELINE_RESERVE_USD`) is spread over the days left and split
explore 30% / evaluate 7% / research 48% / review 8%. Telegram: `/scorecard`, `/ledger` (full report + chart), `/budget`,
`/missions`, `/positions`, `/pause` (stops every AI job), `/set ENABLED_JOBS ...`.
