# What a small account really pays (28 December 2026)

The paper account took $1 for every order, everywhere. The price list of Interactive Brokers (interactivebrokers.com.au, read on 28 December 2026, the cheaper of its two plans) says otherwise:

| | least amount for one order | in and out, for a position of $125 | of $800 |
|---|---|---|---|
| New York | $0.35 (and about 0.3 cents a share for the exchange) | 0.6% | 0.1% |
| Tokyo | 80 yen, $0.49 | 0.8% | 0.1% |
| London | 1 pound, $1.28 | 2.0% | 0.3% (and 0.5% tax on the purchase) |
| Frankfurt, Paris | 1.25 euros, $1.33 | 2.1% | 0.3% |
| Singapore | S$2.50, $1.92 | 3.1% | 0.5% |
| Hong Kong | HK$18, $2.30 | 3.7% | 0.6% (and 0.2% tax) |
| Taiwan | NT$80, $2.42 | 3.9% | 0.6% (and 0.3% tax on the sale) |
| Seoul | 4,000 won, $2.80 | 4.5% | 0.7% |
| Sydney | A$5, $3.26 | 5.2% | 0.8% |

The spread comes on top: 0.1% for calm shares, up to 2% for the wildest.

## What follows
1. **In New York we were too strict, abroad far too kind.** The simulator now takes the real amounts.
2. **Most of our trades are $80 to $200.** The yearly numbers of the rules had been counted with 0.6% a trade, whatever the size. Counted again with the amounts above:

| new shares, short, 2018 to 2026 | trades | left at 0.6% a trade | real costs | **left** | a year since 2021 |
|---|---|---|---|---|---|
| very wild (range 40%+), $121 each | 189 | +9.1% | 1.6% | **+8.1%** | +2.8% (before +3.1%) |
| wild (26 to 40%), $80 each | 233 | +3.2% | 1.6% | **+2.2%** | +0.6% (before +0.8%) |

(Borrowing at 100% and 50% a year is inside; hedged with the index; without the limit of eight at a time. A second program with its own list of cases and other holding times gives more for the very wild ones, +13%, and less for the wild ones, about nothing. The lower number is used for the first group; the second is weak either way.)

3. **What a small account needs is a large move in each trade.** Half a per cent on many calm shares is work for somebody with a million. 5% and more on a few is work for us. That is the same thing the hunt for "oh shit" moments looks for.
4. **An opinion (a reader, a card, a note of mine) is only traded when it is still good for 1.5% after its costs** at the size it would get (`min_gain_after_costs_pct` in `config/risk.yaml`). Otherwise it is written down and scored like every rejected idea.

Program: `fees_new_shares.py.txt`.

## What a small account cannot place at all (28 December 2026, 23:15 UTC)

I had missed this until now. In Hong Kong a normal order is a whole number of lots, and each company sets how many shares that is; in Tokyo, Shanghai and Singapore it is 100 shares. The paper account trades single shares there. A real one cannot (parts of a lot are only traded in a side market, without a promise of a price).

One lot in the 63 past cases of the Hong Kong rule, at the price of the day we would have entered: half of them under $672, a quarter over $1,208, the dearest $11,048. The rule puts 1.5% of the account into a trade:

| account | cases that could really have been placed at 1.5% | at up to 8% |
|---|---|---|
| **$10,000** | **5 of 63** | 34 |
| $25,000 | 16 | 57 |
| $50,000 | 34 | 58 |
| $100,000 | 51 | 61 |

The two orders waiting tonight: one lot of Z.AI (2513.HK, 100 shares at HK$380) costs about $4,850, one lot of Xunce (3317.HK, 100 shares at HK$43.14) about $550. The rule gives each about $150. (Corrected at 23:48 UTC: this said $11,400 and $14,900, which was wrong. The table above was checked again and is right.)

**What follows.** The trades stay, because on paper they still answer the question whether the reason is right. But they are now marked as "only on paper" on the page and in the daily message, and Hong Kong counts as nothing in what an account of this size could earn. Taking one lot anyway would mean 7% of the account in half of the cases, five times what the rule allows itself.

Program: `hk_lots.py.txt` (lot sizes of today from the exchange's own list; a company can have changed its lot since).

## When a share may not be sold short at the bid (28 December 2026, 23:20 UTC)

Also missed until now. In the US a share that has fallen 10% below its last close may, for the rest of that day and all of the next, only be sold short **above** the best bid (SEC rule 201). Tokyo has the same with its own wording, and in Hong Kong a short is never allowed below the best offer. The paper account simply sold at the opening price. A company with wild shares that sells new ones has very often just fallen 10%, so this hits our best rule more than any other.

New-share shorts since 2018, 420 cases of the second program, borrowing at 100% a year, costs and hedge inside:

| range 40%+ | cases | sold at the opening price (as counted so far) | sold halfway between the opening price and the day's low | sold at the first close |
|---|---|---|---|---|
| all | 177 | +14.4% | +7.1% | +9.0% |
| banned before the day began | 68 | +13.8% | +6.2% | +7.0% |
| opened 10% lower (banned from the first trade) | 26 | +18.3% | +6.1% | +9.5% |

So **94 of 177 (53%)** start under the ban, and in the calmer group (26 to 40%) 72 of 243 (30%).

Under the ban one would leave an offer at the opening price. In 87 of the 94 the share traded at least 0.5% above its opening price that day, so somebody would have come up to it:

| offer counted as filled when the share trades ... above the opening price | filled | each | the others, sold at the close | together |
|---|---|---|---|---|
| 0.5% | 87 of 94 | +14.0% | +0.6% | **+13.0%** |
| 1% | 84 of 94 | +14.4% | -8.3% | **+11.9%** |
| 2% | 71 of 94 | +12.5% | +2.6% | +10.1% |

For the account, at the sizes in use: +4.2% a year as counted so far, **+3.5%** with such offers, +2.7% if every banned one were left out.

**What follows.** The rule survives, about a sixth smaller. The table above and the yearly table were too kind by about that much for this rule. From this version on the paper account does it the hard way: under a ban (New York, Tokyo; Hong Kong always) a short is filled only when the price is higher than at the look a minute before, and how long it had to wait is written down with the order. If orders wait for days or run away, the real trades will show it.

**What this does not show.** Daily prices only. Whether the share traded above the opening price before it fell, and how many shares would have been sold up there, is not known.

Program: `bid_ban.py.txt`.

**Whole shares.** A short must be a whole number of shares, too. That costs little here: with $10,000 the very wild ones have a middle price of $11 against about $140 a trade, 176 of 177 could be placed, and rounding down leaves 94% of the money at work (+12.4% on the money meant for them instead of +13.3%). In the calmer group ($79 a trade) 237 of 243 and 88%.
