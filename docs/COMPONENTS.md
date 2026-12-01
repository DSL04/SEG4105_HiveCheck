# Software Components

HiveCheck demonstrates pollination contract verification for Rideau Valley
Orchards and its three beekeepers using simulated hive observations.

## 1. Component Inventory

| Component | File | Responsibility | Technology |
| --- | --- | --- | --- |
| Application | `app.py` | Configure Flask, initialize the repository and start the server | Flask |
| Presentation | `src/ui/routes.py`, `src/ui/templates/`, `src/ui/static/` | Login, dashboard, detail views, scoped API and downloads | Flask, Jinja2, HTML, CSS, SVG |
| Authentication | `src/core/auth.py` | Salted password hashing and constant-time comparison | hashlib, hmac, secrets |
| Strength | `src/core/strength.py` | Estimate frames and compare them with the eight-frame standard | Python |
| Reports | `src/core/reports.py` | Generate CSV and paginated PDF reports from scoped summaries | csv, ReportLab |
| ETL | `src/data/pipeline.py` | Simulate, validate and transform sensor observations | Python |
| Repository | `src/data/repository.py` | Seed users and hives, persist readings, enforce ownership in queries | SQLite |
| Tests | `tests/` | Unit, data integrity, report and HTTP integration tests | unittest, pytest, pypdf |
| Quality tools | `requirements-dev.txt` | Test coverage, linting and security analysis | pytest-cov, Ruff, Bandit |
| Container | `Dockerfile`, `.dockerignore` | Package the application for repeatable execution | Python 3.12 slim, Docker |

## 2. Interfaces

| Method and route | Access | Output or action |
| --- | --- | --- |
| GET `/health` | Public | JSON health response |
| GET `/assets/style.css` | Public | Dashboard stylesheet |
| GET, POST `/login` | Public | Login form; authenticate with valid CSRF token |
| POST `/logout` | Authenticated | Clear session with valid CSRF token |
| GET `/` | Authenticated | Scoped dashboard, optional `q` and `status` filters, `page` and `per_page` pagination, and `sort` ordering |
| GET `/hives/<hive_id>` | Authenticated, authorized hive | Historical detail with optional `range=all\|24h\|3d`; 404 for missing or inaccessible hive |
| GET `/hives/<hive_id>/history.csv` | Authenticated, authorized hive | Sensor history CSV for the selected `range`; 404 for missing or inaccessible hive |
| GET `/api/hives` | Authenticated | JSON array of authorized hive summaries; 401 without a session |
| GET `/reports/csv`, `/reports/pdf` | Authenticated | Download report of authorized hive summaries |
| POST `/simulate` | Grower only | Advance simulation by 15 minutes; valid CSRF token required |

The ETL input is a five-field observation: hive ID, timestamp, weight in kg,
temperature in Celsius and sound in dB. `validate_reading()` normalizes the
values and adds the estimated frames; `ReadingRepository.ingest()` inserts the
resulting rows. There is no external sensor ingestion endpoint in the prototype.

Configuration: `HIVECHECK_DB` (default `hivecheck.db`), `HIVECHECK_SECRET`
(optional session signing key), `HOST` (default `127.0.0.1`) and `PORT` (default
`5000`).

Dashboard `sort` values: `hive_asc` (default), `hive_desc`, `frames_asc`,
`frames_desc`, `newest`, `oldest`. Ties use ascending hive ID. Unknown sorts
fall back to the default. History `range` defaults to `all`, including unknown
values; `24h` and `3d` use inclusive cutoffs relative to the hive's latest
simulated timestamp. Compliance reports retain their account-wide scope.
