# Car Wash Industry Intelligence Dashboard

A Streamlit dashboard for tracking the US car wash industry: live news, market
signals, competitor moves, and an innovation idea board for efficiency and
profitability.

## What it does

- **📰 Industry News** — live headlines pulled from Google News RSS (no API
  key needed), grouped into Technology & Innovation, Industry Events,
  Marketing & Campaigns, M&A & Business, and Sustainability & Regulation.
- **📊 Market Signals** — curated KPIs (market size, growth, M&A, financing
  trends) plus a revenue trajectory chart.
- **🏢 Competitor Tracker** — quick-fact cards for major chains (Mister Car
  Wash, ZIPS, Take 5/Whistle Express, El Car Wash, Quick Quack, Tommy's
  Express, Autobell, plus equipment/software suppliers) with a live news feed
  per competitor.
- **💡 Innovation Ideas** — an actionable list of ideas (AI churn prediction,
  wallet-pass loyalty, robotic bays, water reclamation as marketing, fleet
  memberships, etc.), filterable by focus area (Efficiency, Profitability,
  Marketing, Sustainability, Growth).
- **🗓️ Weekly/Monthly Digest** — everything above rolled into one
  chronological feed for a quick weekly or monthly read.

## Setup

```bash
pip install -r requirements.txt
streamlit run app.py
```

Then open the local URL Streamlit prints (usually `http://localhost:8501`).

## Keeping it current

Two different update rhythms are built in:

1. **News tabs** refresh automatically — click "🔄 Refresh all news now" in the
   sidebar any time, or just wait (cached for 30 minutes).
2. **Market Signals, Competitor facts, and Innovation Ideas** are hand-curated
   Python dictionaries near the top of `app.py` (`MARKET_SIGNALS`,
   `COMPETITORS`, `INNOVATION_IDEAS`, `REVENUE_TIMELINE`). Update these every
   month or quarter as new earnings, deals, or reports come out — that's what
   keeps the "market signals" and "competitor" views accurate over time.

## Notes & limitations

- News comes from Google News RSS, which is free and unofficial — it can
  occasionally surface a loosely related or duplicate story. Titles link
  straight to the original publisher.
- No API keys, accounts, or paid services are required to run this as-is.
- If you want deeper company financials (e.g., stock data), you could extend
  this with `yfinance`, but note that Mister Car Wash (MCW) was taken private
  and delisted from Nasdaq in May 2026, so there is currently no pure-play
  public car wash stock in the US.
