# Your job: fill in a form for each company report

Each case (===== c017 =====) is the text of a report in which a US company says it issued or will issue shares, warrants, preferred shares or convertible notes WITHOUT a public offering (8-K item 3.02). Names, dates and years are masked. Do not try to guess the company, and do not say what the share did. Only what the text says counts. "not_said" is a good answer; a guess is not.

For each case write one JSON object on one line into your answer file:

{"id":"c017","kind":"...","buyer":"...","why":"...","price":"...","resale":"...","warrants":"...","notes":"...","pct_new":null,"usd_m":null,"quote":"..."}

kind (the main reason for the new shares; the largest one if there are several):
  cash_equity   shares, pre-funded warrants or warrants sold for money
  cash_convert  convertible notes or convertible preferred shares sold for money
  acquisition   shares given to the sellers of a business or an asset, or to holders in a merger
  debt_swap     shares given for old debt, notes, preferred shares or warrants (exchange, conversion, settlement)
  lender_fee    shares or warrants given to a lender, adviser or supplier on top of something else
  spac_merger   shares issued because a SPAC merger closes, including its private placement
  conversion    holders use an old right (warrants exercised, preferred converted), nothing newly agreed
  staff         shares for staff or managers
  other

buyer:  funds (institutional or accredited investors, named funds, "certain investors", initial purchasers) | strategic (an operating company, a customer, a supplier, a partner, a government) | insiders (founders, directors, parent company, holders with a board seat) | sellers (sellers of the business) | lenders | mixed | not_said

price (of the new shares, or the conversion price, against the market price at the time):  below | at (within about 2%, or "at the market", "Nasdaq minimum price") | above (more than 2% above) | not_said

resale (does the company promise to register the shares for resale by the buyers?):  within_60_days | later | already_registered | no_or_locked (buyers bound for 90 days or longer) | not_said

warrants (does the buyer also get ordinary warrants, not pre-funded ones?):  yes | no
notes:  144a if the securities were sold to initial purchasers under Rule 144A, otherwise ""
pct_new:  new shares, with those from warrants and conversion, in percent of the shares outstanding, only if the text gives both numbers or the percentage; otherwise null
usd_m:  money raised in millions of dollars, if said; otherwise null
quote:  the up to 15 words that decided "kind" and "price"

Read every case yourself, one after the other; no program that sorts by keywords. Write after each 15 cases or so, so that nothing is lost. At the end check with a small Python script that every id of your part is there exactly once and every value is one of the allowed ones. Do not look for any price, do not open other files in the folder, do not use the web.
