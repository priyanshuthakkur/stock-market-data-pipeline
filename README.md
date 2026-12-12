# Stock Market Data Pipeline

[![Daily pipeline run](https://github.com/priyanshuthakkur/stock-market-data-pipeline/actions/workflows/daily-pipeline.yml/badge.svg)](https://github.com/priyanshuthakkur/stock-market-data-pipeline/actions/workflows/daily-pipeline.yml)

A small end-to-end data pipeline: pull daily stock prices from a free REST API
(Yahoo Finance by default, no key needed; Alpha Vantage if a key is set),
clean and structure them with pandas, load them into a SQL database, then
answer questions about the data with SQL and a chart. It runs **automatically
every trading day** on GitHub Actions, so the dataset, chart and stats below
keep themselves up to date.

Built as a portfolio project to practise (and demonstrate) the core stack
behind most Data Analyst / Data Scientist / Data Engineer roles: **REST
APIs, Python, pandas, SQL, and Git** — end to end, not just in isolation.

## Pipeline

```
fetch_data.py ─▶ clean_data.py ─▶ update_history.py ─▶ load_db.py ─▶ analyze.py ─▶ update_readme.py
(REST API)       (pandas clean)   (upsert history)     (SQL load)    (SQL + chart)  (publish stats)
    │                 │                  │                  │              │               │
data/raw/*.json  data/processed/   data/history/      data/market_   outputs/        README.md
                 clean_prices.csv  price_history.csv  data.db        closing_prices.png
```

Each stage reads the previous stage's output and writes its own — the same
pattern used in real data infrastructure, just scaled down to run on a
laptop with no cloud account required.

## Sample output

![Closing price trend](outputs/closing_prices.png)

<!-- PIPELINE-STATS:START -->
_Last automated run: **2026-12-12 11:59 UTC** · 393 rows · 3 symbols · 2026-06-08 to 2026-12-11_

**Latest close**

| symbol | date | close_usd | day_change_pct |
|---|---|---|---|
| AAPL | 2026-12-11 | 338.65 | -0.81 |
| GOOGL | 2026-12-11 | 268.85 | -1.15 |
| MSFT | 2026-12-11 | 439.91 | -0.38 |

**Daily return statistics (full history)**

| symbol | avg_daily_return_pct | best_day_pct | worst_day_pct |
|---|---|---|---|
| AAPL | 0.104 | 5.306 | -7.354 |
| MSFT | 0.078 | 15.507 | -3.982 |
| GOOGL | -0.202 | 7.346 | -12.641 |
<!-- PIPELINE-STATS:END -->

## Automation (GitHub Actions)

[`.github/workflows/daily-pipeline.yml`](.github/workflows/daily-pipeline.yml)
turns the project into a scheduled batch job:

1. **Trigger**: cron at 22:47 UTC, Monday to Friday (after the US market
   close), plus a manual "Run workflow" button.
2. **Test**: runs the pytest suite first, so a broken change never touches the data.
3. **Run**: executes all six pipeline stages. No API key is needed; if the
   optional `ALPHA_VANTAGE_API_KEY` secret is set, it is injected from
   encrypted repository secrets and Alpha Vantage is used instead.
4. **Persist**: `update_history.py` upserts the newest prices into
   `data/history/price_history.csv` on `(date, symbol)`, so the dataset grows
   beyond the API's 100-day window without duplicate days.
5. **Publish**: commits the refreshed history, chart and README stats, and
   skips the commit entirely when there is no new market data.

To run it on your own fork, just enable Actions: no setup is needed.

## Getting started

```bash
# 1. Clone and enter the repo
git clone https://github.com/priyanshuthakkur/stock-market-data-pipeline.git
cd stock-market-data-pipeline

# 2. Set up a virtual environment
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. (Optional) use Alpha Vantage instead of Yahoo Finance
cp .env.example .env
# then edit .env and paste a free key from https://www.alphavantage.co/support/#api-key

# 5. Run the full pipeline
python run_pipeline.py
```

Or run each stage individually:

```bash
python src/fetch_data.py
python src/clean_data.py
python src/update_history.py
python src/load_db.py
python src/analyze.py
python src/update_readme.py
```

Run the tests (no API key needed — they use mock data):

```bash
pip install pytest
pytest
```

## Project structure

```
stock-market-data-pipeline/
├── .github/workflows/
│   └── daily-pipeline.yml  # scheduled run, tests, auto-commit
├── src/
│   ├── fetch_data.py       # REST API ingestion
│   ├── clean_data.py       # pandas cleaning & transformation
│   ├── update_history.py   # incremental upsert into the history file
│   ├── load_db.py          # load into SQLite
│   ├── analyze.py          # SQL analysis + chart export
│   └── update_readme.py    # publishes latest stats to this README
├── tests/
│   ├── test_clean_data.py
│   ├── test_fetch_data.py
│   ├── test_update_history.py
│   └── test_yahoo_source.py
├── data/
│   └── history/            # growing price history (committed); raw/processed/DB gitignored
├── outputs/               # exported charts
├── run_pipeline.py        # runs all four stages in sequence
├── requirements.txt
└── .env.example
```

## Skills demonstrated

| Area | Where |
|---|---|
| REST API integration | `fetch_data.py` — `requests` against Yahoo Finance or Alpha Vantage, with retries and backoff |
| Data cleaning & transformation | `clean_data.py` — pandas, type coercion, derived columns |
| SQL & relational data modelling | `load_db.py`, `analyze.py` — schema design, indexing, aggregate queries |
| Data pipeline design | `run_pipeline.py` — staged, fail-fast orchestration |
| Incremental loading | `update_history.py` — idempotent upsert on a composite key |
| Scheduling & CI/CD | `daily-pipeline.yml` — cron-triggered GitHub Actions, secrets, test gate, auto-commit |
| Testing | `tests/` — pytest with mock API payloads for both sources, retries and the history upsert |
| Version control | commit history — staged, incremental commits rather than one dump |

## Extending this

The fetch → clean → load → analyze pattern here is deliberately generic —
swapping the API and the domain logic is enough to repurpose it. This is
the template for two companion projects: a healthcare version (image/tabular
data, tying into a deep learning dissertation) and a marketing analytics
version (engagement/campaign data with a dashboard layer).

## License

MIT — see [LICENSE](LICENSE).
