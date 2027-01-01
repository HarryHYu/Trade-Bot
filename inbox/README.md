# Inbox: how the Claude Code sessions trade

Since 24 December 2026 the Claude Code sessions (Ultra plan) are the desk's main brain: they look for things that are happening, dig, decide, and put
the result here. The bot on the server reads every new `*.json` within about a quarter of an hour, opens the idea, posts it to Telegram Research, places
the paper order under the normal risk limits, and keeps the score of these ideas apart from its own (`source: claude_code`). A file name is read once.

Sessions write ONLY in this folder. One file per decision, `YYYYMMDD-HHMM-TICKER.json`, and always a scan note `YYYYMMDD-HHMM-scan.md`: what was
looked at, what was chosen, what was thrown away and why. No idea is a good result too.

## Open an idea

```json
{
  "ticker": "OSUR",
  "security_type": "diagnostics",
  "direction": "long",
  "driver": "One sentence: what is happening now",
  "mechanism": "How it reaches the stock, with numbers",
  "probability": 0.55,
  "expected_move_pct": 20,
  "horizon_days": 14,
  "tier": "small",
  "entry_limit": 4.10,
  "time_stop_days": 7,
  "exits": {"stop_pct": 9, "target_r_min": 2},
  "triggers": [{"kind": "price", "direction": "long", "op": "close_above", "level": 4.4, "description": "...", "expires_days": 10}],
  "checks": [{"name": "real_and_size", "verdict": "pass", "reasoning": "..."}],
  "catalysts": ["Q3 report 2026-11-04"],
  "kill_criteria": ["..."],
  "monitor": ["news search query", "https://status-page"],
  "diligence": {"filings_reviewed": "...", "earnings_quality": "...", "product_scope": "...",
                "buyer_channel": "...", "materiality": "...", "competition": "...",
                "consensus_and_guidance": "...", "unverified": []},
  "sources": ["https://..."],
  "summary": "Short note for the owner, in plain words"
}
```

- `tier`: watch (no order), small, standard, big. It can only be lowered here: small unless `unverified` is empty; watch when a check says "fail" or when
  `probability x move - (1 - probability) x move / 2` is under 3.
- The six check names: real_and_size, noticed, transmission, reversal, override, reaction. Verdicts: pass, concern, fail.
- `entry_limit` (optional): the worst price to get in at, in the stock's own currency. The order waits for it, five days at most.
- `not_before`, `enter_by` (optional, in every kind of file): the moment from which the file counts and the last one at which it does, with their time zone
  (`"2026-12-29T05:05Z"`). For ideas that start on a known day, and for an ending set in advance (`{"close": ..., "not_before": ...}`). The bot looks every five minutes.
- `time_stop_days` (optional, sessions, 1 to 30; 10 if left out): when an idea that has not moved is closed.
- `max_borrow_fee_pct` (optional, shorts): the most a loan of the shares may cost, in % a year. If it costs more when the order is about to go out, there is no trade. For ideas that only pay while borrowing is cheap (fund offers: 10).
- `rule` (optional): `hk_unlock`, `new_shares`, `halted`, `insiders`, `special_dividend` or `fund_rights` (the last two with `time_stop_days`), when the idea is one more case of that tested rule which the bot missed. It then gets the rule's stop, size, borrowing limit and days (unless you give `time_stop_days`) instead of the small size of an opinion, and the index filter does not halve it. Your own `exits` still win. `insiders` and `special_dividend` are longs, the others are shorts: the other way round is refused. `hk_unlock`: count Hong Kong's holidays into `time_stop_days` (every weekday is one), as the rule itself does; everywhere else only days on which the share trades count.
- `exits` (optional): any of stop_pct, stop_atr_mult, breakeven_at_r, trail_activate_r, trail_atr_mult, target_r_min, max_position_pct; otherwise config/strategy.yaml.
- `triggers` (optional, up to six): for a watch idea. A price trigger opens the trade (small) by itself; an event trigger (`"kind": "event", "keywords": ["...", "..."]`)
  sends the idea to Opus for a quick check. New triggers replace all older ones on the same stock.

## End an idea

```json
{"close": "APLD", "reason": "why, in one or two sentences"}
```

Drops every open idea on that stock, whoever had it: a position is closed as soon as its market is open, a waiting order and its triggers lapse.

## What was looked at and thrown away

```json
{"rejected": [{"ticker": "HUBG", "direction": "short", "idea": "what it was", "reason": "why not"}]}
```

One file a round, `YYYYMMDD-HHMM-rejected.json`. They are followed on paper like the ideas we kept, so that we see whether the choosing helps.
`direction` is the way the idea would have been traded.

## Read the bot's waiting finds for it

The bot makes about 160 finds a day and reads up to 40. All that wait are on the branch `desk-raw`, `raw/waiting.json`, new every half hour. Whoever reads one here adds `"card": 412` (its `id`)
to the line under `rejected`, or to the idea that came of it: the find then counts as read, and the bot's readers spend their money on another one.
Finds that are no idea at all (no amount, no day, wrong company) need no direction and are not followed on paper: `{"read": [{"card": 412, "why": "no amount for this company, known since June"}]}`.

## Try a file before pushing it

`PYTHONPATH=src python scripts/check_inbox.py` reads all files into an empty throw-away database and says what the bot would make of each.

The short page and the daily message explain each trade in everyday words. The smallest model writes them a few minutes after a trade is made; better ones can be handed over: `{"plain": [{"ticker": "FLO", "why": "one sentence a
14-year-old understands", "right_if": "what will be seen", "counted": "id of the fitting line in config/counted.yaml, or empty", "agrees": true, "old": "the one number that says most"}]}`. Whether that kind of reason worked before is not written by anybody, the table says it.

An open idea that only names a share price as its proof can be given a better one, before the day: `{"promise": [{"ticker": "FLO", "should": "what somebody will see if the reason is right, not the price",
"by": "2027-01-20", "p": 0.35}]}`. It is shown on the page, and on its day the daily report asks whether it happened.

Something seen by hand goes into the notebook of the slow bets (`src/tradebot/hunch.py`), and the one who makes them finds it there the next day: `{"notebook": [{"thing": "Labubu dolls", "day": "2027-01-02",
"number": "12 shops in Sydney sold out", "source": "https://...", "company": "Pop Mart", "ticker": "9992.HK"}]}`. The number may have 160 characters; source, company and ticker may be empty. SEEN or READ at its end says whether the page was opened.
