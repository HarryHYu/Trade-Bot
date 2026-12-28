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

The two orders waiting tonight: one lot of Z.AI (2513.HK) costs about $11,400, one lot of Xunce (3317.HK) about $14,900. Each is more than the whole account.

**What follows.** The trades stay, because on paper they still answer the question whether the reason is right. But they are now marked as "only on paper" on the page and in the daily message, and Hong Kong counts as nothing in what an account of this size could earn. Taking one lot anyway would mean 7% of the account in half of the cases, five times what the rule allows itself.

Program: `hk_lots.py.txt` (lot sizes of today from the exchange's own list; a company can have changed its lot since).
