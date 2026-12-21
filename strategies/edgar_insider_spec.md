# EDGAR Form 4 insider purchases → forward excess (exploratory probe 2026-12-19)

Data: sec.gov submissions + Form 4 XML for 10 tickers 2015+ (collector data/collect_edgar_form4.py
→ data/edgar/form4_transactions.parquet). FREE, no key; rate ≤10 req/s; UA set.

Event: (symbol, filing_date) with ≥1 transaction code P (open-market purchase).
Basis: the Form 4 becomes public at filing; enter next session's OPEN after filing_date.
Forward: close of session +5/+10/+20 after entry; excess vs SPY over same span; 2 bp cost.
Variant: cluster = ≥2 distinct insiders buying within 10 calendar days.
Control: code S (sales) events; random-day baseline (SPY excess ~0).
Report: n, mean excess %, t, win%, H1/H2 by filing half.
