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
