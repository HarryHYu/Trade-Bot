# Rehearsal

Runs the bot's own job table through any days with a moved clock, an invented market with the real opening hours and holidays, and invented model answers (random, now and then with holes, errors or a case left out). No network, no keys, no real messages, own database in a temporary folder.

    REHEARSE_START=2026-12-29T06:50 uv run --with time-machine python scripts/rehearsal/run.py 2026-12-29T22:40

Always from the repo's root. `REHEARSE_TMP` chooses the folder, `SEED` other random answers, `REHEARSE_ALLOWANCE` the dollars a day for the models (17 in a normal month; without it the limits hardly ever bind), `REHEARSE_HOLIDAY` (none, null, flat, live) what the price source does on a closed day. A day takes about four minutes.

What to look at: lines with `!!` in `log.txt` that do not say "invented failure" (real errors), the counts at its end, `prompts.json` (what each model really gets to read), `sent.json` (every message). The answers are random, so nothing in it says anything about profit.

Use it before a release that touches orders, the queue, the calendar or a prompt's form.
