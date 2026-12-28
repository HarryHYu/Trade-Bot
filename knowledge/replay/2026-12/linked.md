# Do ideas about a linked company beat ideas about the company in the headline?

Written on 24 December 2026 before the ideas were sorted. The evaluator's instructions say "Non-obvious links (suppliers, competitors, substitutes, landlords, lenders) beat the headline name." Nobody has checked that.

**How.** Every idea of the ledger that was judged in hindsight or has its ten-session score. Two agents sort them without seeing any outcome, whether we kept the idea, or each other's answers:

- own: the event happens to this company itself (its results, filing, product, bid, debt, lawsuit, management)
- other: the event happens to another company, and this stock is a supplier, customer, lender, landlord, rival, owner or peer
- theme: a commodity, a rule, a rate, a war or a sector-wide shift that reaches this company directly

Only ideas both sorted alike count, one per stock and direction (the first).

**Measured.** (1) Share of ideas whose reason came true, by the hindsight review. (2) Typical result over ten sessions against the market, in the idea's direction. Judged on (1), "other" against "own"; (2) is reported beside it.

**Rule.**
- "other" at least 15 points better, p under 5% (Fisher): the sentence stays.
- "other" at least 15 points worse, p under 5%: the sentence goes, and a linked idea needs the size of the link from a filing before it may be picked.
- anything else: the word "beat" goes. Both kinds are welcome, neither gets a preference.

## Result (24 December 2026)

1,018 ideas, sorted alike 97% of the time. One per stock and direction:

| The event is at | Our reason came true | Shorts, ten sessions against the market | Longs |
|---|---|---|---|
| the company itself | 76 of 115 (66%) | typical +8.1% (112) | +0.7% (42) |
| another company | **8 of 32 (25%)** | -0.4% (23) | +0.1% (4) |
| a theme | 25 of 39 (64%) | +1.6% (20) | -1.5% (18) |

"Other" is 41 points worse than "own", p below 0.1%. It holds for kept ideas (3 of 11 against 16 of 24) and thrown-away ones (5 of 21 against 60 of 91), and for shares above $20 (4 of 14 against 26 of 37). Several ideas belong to one story (the South African ports, the battery maker's
cyberattack): each story counted once, about 8 of 22 (p 2%). **By the rule the sentence goes, and a linked idea needs the size of the link from a filing.**

To be careful with:

- An event at the company itself has usually happened already when we read about it, so that reason comes true more easily. The prices point the same way, but the companies' own shorts are mostly small wild shares; above $20 the difference in price is small (+2.3% against -0.4%, 29 and 11 stocks, shorts and longs together).
- Seen only afterwards, so not a rule: of the eight links that came true, five were direct rivals (Regeneron, Novo Nordisk, SK Hynix, Madrigal, IndiGo); the others were the partner that owns the same drug (Akeso), a landlord with one main tenant (Core Scientific) and a supplier (Bloom Energy). Among lenders, lessors, owners, suppliers and customers about 20 of 23 were wrong. Six of the eight were already in the price.
- Stopped production was over soon (the battery plants after four days, the ports within two weeks), and no damage was found at the companies downstream that we had named.

Two reasons for a link to fail: nobody had looked up how big it is, or the company's own papers ruled it out (Liberty Latin America's debt is without recourse, Exxaro ships through another port, Coinbase was not the lender that called).

Looking for unusual links stays part of the work. Only the free pass is gone. Script: `scripts/score_linked.py`.

## Weaker than it looks (an independent check, the same day)

| | Links to a rival | Other links | The company itself |
|---|---|---|---|
| Reason came true | 5 of 9 | 3 of 23 (13%) | 76 of 115 (66%) |
| Before 8 December | 2 of 6 | 2 of 19 | 35 of 52 |
| From 8 December | 3 of 3 | 1 of 4 | 41 of 63 |
| Without those that were already in the price | 1 of 9 | 1 of 23 (4%) | 30 of 115 (26%) |

- The groups are not measured alike. For the company itself it is enough that the event happens; for a link it must also reach a second company. The last line is the fairer one: suppliers, customers, lenders, landlords and owners stay behind (p 2.6%), by about 20 points and not 41.
- Rivals: nine cases show neither a difference nor equality. Too few to tell, so no rule for them.
- Nine of the 24 failures come from two events (the ports, the battery maker), and only seven links have been judged since 8 December.
- "Holds for kept ideas" said too much: 3 of 11 against 16 of 24 has p 6.5%.
- Which links are rivals was sorted once, by a reader who had seen the outcomes.
- Hardly any of the 32 gave the size of the link. That a known size helps, and that a tenth is the right limit, is a **precaution, not a finding**.

## The recount on 20 January, fixed now

- Ideas flagged from 24 December on; those of 8 to 23 December are shown beside them and do not count.
- Two blind sorters, five kinds: own; **rival** (sells to the same customers as the company in the news, and gains or loses because that one does better or worse); **tied** (supplier, customer, lender, landlord, owner or partner of the company in the news); theme; unclear.
- Measured: reason came true and was not already in the price. "tied" against "own", one per stock and direction.
- "tied" at least 15 points worse with p under 5%: the size rule stays. At most 5 points worse with 20 or more cases: it goes. Anything else: it stays as a precaution and is counted again a month later.
- Beside it: how many tied ideas gave a size, and how those did.
- `LEDGER_DIR=<ledger> uv run python scripts/score_linked.py <labels.json> 2026-12-24` counts and applies the rule; `tests/test_score_linked.py` holds it fixed.

The sorting of 24 December is kept in `linked_labels.json` (idea, ticker and day; first sorter, second sorter).

## Does a company gain when its listed rival goes bankrupt? (28 December 2026)

Asked because a scout found the Korean tractor maker TYM, whose rival Daedong is in trouble. Rule and guess (+0.3% in 20 sessions, "fails") were written down before any price was loaded.

- Cases: the SEC papers of October 2017 to November 2026 in which a listed company of some size reports its own bankruptcy (8-K, item 1.03; every paper read, the verdict frozen before scoring). Rivals: the other listed companies with the same four-figure industry code, $5 and $2 million a day or more. Bought at the first opening after the paper, measured against the 40 shares most alike.

| | Cases | 20 sessions | 60 sessions |
|---|---|---|---|
| One to eight rivals in the code (the rule) | 102 | +0.1% (middle -0.7%, t 0.1) | +0.5% (t 0.4) |
| More than eight rivals | | +0.3% | |
| The one rival closest in sales | | +0.7% | |
| Competitors named in the bankrupt company's own reports (second look, chosen after the first result) | 53 | +0.7% (t 0.5) | +4.1% (t 1.6) |

- **Failed.** Asked for: +1%, t 2.7, 40 cases, the same sign in both halves (it was -0.1% before July 2024, +0.9% after).
- The paper comes two days after the court (middle case), and 47 of the 102 had reported a default or a delisting in the 90 days before. The gain, where there is one, is spread over months in which everybody watches the rival die.
- The +4.1% of the named competitors rests on a few cases (Avis after Hertz +37%). Looked at afterwards: a mark for later, not a trade.
- Not in the table: rivals that have since been bought or gone under themselves.
- TYM stays on paper.

Script: `score_rival_court.py.txt`.

## Does the supplier follow when its big customer jumps or falls? (28 December 2026)

The new list of who hangs on whom (`knowledge/who_hangs_on_whom.json`) made this countable: every US company that names a listed customer with its share of sales in a yearly report, 2018 to 2026. Rule and guess were written first. Case: the customer moves 8% or more in one day, measured from that evening, in the direction of the customer, against similar shares.

| Links | Cases | 20 sessions | t |
|---|---|---|---|
| 20% of sales or more | 445 (241 weeks) | +0.65% (middle +0.43) | 0.9 |
| 10 to 20% | 620 | +0.73% | 1.2 |
| 20% or more, supplier had moved less than 2% that day | 233 | +0.44% (middle -0.68) | 0.5 |
| 20% or more, customer fell | 219 | +2.35% | 2.2 |

**Failed.** The last line is not to be trusted: the same measure sixty sessions before the event gives +1.7%, one day later +0.9% is left, without the best five cases +1.4%. On the day itself the supplier moves 2.1% with its customer (t 6.8): the link is real, the market knows it by the evening.

What it means for the desk: a link tells us why something moves, or warns us about something we hold. It is a reason to trade only when the news about the customer is new, is about the orders themselves, and the supplier's share has not moved while the news was readable. Script: `score_customer_moves.py.txt`.
