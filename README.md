# Supermarket Basket Data Management & AI-Ready Analytics System (MarketPulse)

A modular, object-oriented Python application for ingesting, cleaning, storing, analysing, and visualising supermarket basket transactions (`Supermarket_dataset_PAI.csv`) using SQLite (3NF), custom graph/heap algorithms, and an interactive **Streamlit** dashboard.

## Features
- **Automated ETL & Cleaning (`src/data_loader.py`, `src/data_cleaner.py`):** Validates required columns, parses both `DD-MM-YYYY` and `DD/MM/YYYY` dates into ISO-8601 (`YYYY-MM-DD`), normalises item names, synthesises deterministic `transaction_id` values, and aggregates duplicate rows into `quantity`.
- **3NF SQLite Database & CRUD (`src/database_manager.py`, `src/basket_repository.py`):** Normalised schema (`members`, `items`, `transactions`, `basket_items`) with primary/foreign keys, `CHECK` constraints, B-tree indexes, parameterised CRUD, `EXPLAIN QUERY PLAN` verification, and a read-only SQL query guard.
- **Data Structures & Algorithms (`src/algorithms.py`):** Weighted undirected `ItemCoOccurrenceGraph` (adjacency list + Lift + BFS) and explicit bounded min-heap `TopKHeap` ($O(\deg(v)\log k)$), cross-checked against a SQL self-join.
- **Interactive Dashboard (`streamlit_app.py`):** Five views — **Analytics & KPIs** (4-criteria filter bar, Altair charts, CSV/Excel export), **Cleaned Records**, **Manage Records (CRUD)**, **SQL Query Runner**, and **Co-occurrence Lab** (Community Network + Target Radial graph).
- **Reporting, Logging & Tests (`src/visualiser.py`, `src/exporter.py`, `src/logger.py`, `tests/test_system.py`):** Static Matplotlib PNG exports, multi-sheet Excel reports, activity logging (`outputs/activity.log`), externalised `config.json`, and 8 `unittest` tests.

## Project Structure
```text
supermarket_analytics/
├── .streamlit/config.toml      # Light-mode MarketPulse theme
├── config.json                 # Configurable file/output paths and algorithm thresholds
├── streamlit_app.py            # Streamlit web dashboard entry point
├── Supermarket_dataset_PAI.csv # Source supermarket basket dataset
├── src/
│   ├── algorithms.py           # ItemCoOccurrenceGraph & TopKHeap
│   ├── analytics.py            # KPIs, repeat purchases, basket size, monthly trends
│   ├── basket_repository.py    # Parameterised SQL CRUD, filtering, SQL console guard
│   ├── data_cleaner.py         # Validation, date parsing, normalisation, deduplication
│   ├── data_loader.py          # CSV loader & schema validator
│   ├── database_manager.py     # SQLite 3NF schema, indexes & atomic transactions
│   ├── exporter.py             # CSV & multi-sheet Excel exporter
│   ├── logger.py               # Timestamped activity logger
│   └── visualiser.py           # Matplotlib PNG chart generator
└── tests/
    └── test_system.py          # Automated unittest suite (8 tests)
```

## Setup & Installation
```bash
pip install pandas matplotlib openpyxl streamlit
```

## Running the Application
From inside `supermarket_analytics`:
```bash
streamlit run streamlit_app.py
```
On first launch, click **↻ Refresh** (or **Load & Clean Dataset**) to ingest `Supermarket_dataset_PAI.csv` into `outputs/supermarket.db`.

## Running Unit Tests
```bash
python -m unittest -v tests/test_system.py
```
