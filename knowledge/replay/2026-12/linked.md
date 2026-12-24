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

| | Links | The company itself |
|---|---|---|
| Before 8 December | 4 of 25 (16%) | 35 of 52 (67%) |
| From 8 December | 4 of 7 (57%) | 41 of 63 (65%) |

- The whole gap comes from the days before 8 December, and nine of the 24 failures from two events (the ports, the battery maker). Since then there are only seven cases: too few to say anything.
- The two groups are not measured alike. For the company itself it is enough that the event happens; for a link it must also reach a second company. Without the ideas that came true but were already in the price it is 2 of 32 (6%) against 30 of 115 (26%), p 1.5%: the direction holds, the gap is about 20 points and not 41.
- "Holds for kept ideas" said too much: 3 of 11 against 16 of 24 has p 6.5%.
- Rivals came true in 5 of 9 cases, no different from the company itself; all other links in 3 of 23.
- Hardly any of the 32 gave the size of the link. That a known size helps, and that a tenth is the right limit, is a **precaution, not a finding**.

What follows: the rule stays for suppliers, customers, lenders, landlords and owners, as a precaution. Rivals are taken out of it (from the release after the readers' first run). Counted again on 20 January, with ideas from 8 December on. The sorting is kept in `linked_labels.json` (idea, ticker and day; first sorter, second sorter).
