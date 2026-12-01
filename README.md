# HiveCheck

Hive monitoring and pollination contract verification prototype for SEG4105.

## Run locally

```bash
python -m pip install -r requirements.txt
python app.py
```
OR

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```


Open http://localhost:5000. The first launch creates `hivecheck.db` with 200 hives,
three beekeepers and seven simulated days of readings at 15-minute intervals.
The database persists between launches.

## Demo accounts

| Username | Access |
| --- | --- |
| `grower` | All hives; advance the simulated clock |
| `beekeeper_a` | Beekeeper A's hives |
| `beekeeper_b` | Beekeeper B's hives |
| `beekeeper_c` | Beekeeper C's hives |

All four local demo accounts use `HiveCheck2027!` as their password. These are
not production credentials. Run locally or on an isolated demonstration network.

The dashboard flags every hive below eight estimated frames. Search and status
filters apply before pagination; choose 25 (default), 50 or 100 rows per page.
Sort by hive ID, estimated frames (lowest/highest first), or latest reading time.
Sorting applies before pagination and is preserved when changing pages.
Summary cards, CSV/PDF compliance exports and the API cover all hives visible to the account.
Open a hive to view its sensor history, or download the account's compliance data
as CSV or PDF.
On a hive detail page, choose all readings, the last 24 hours, or the last three
days. Windows end at that hive's latest simulated reading and include the cutoff.
The chart and recent-readings table use the selected range; **Download history
CSV** exports every reading in that range, oldest first, with sensor values,
estimated frames and status. Downloads respect the same account ownership rules.
The grower's simulation button generates the next 15-minute batch of readings.

The sensor data and strength estimator are simulated; they do not establish the
accuracy, battery life or network reliability of real sensors. Reports describe
the available simulated period rather than a completed real pollination season.

## Configuration

- `HIVECHECK_DB`: database file path (default `hivecheck.db`). Use a new path if
  an old Lab 8 database exists.
- `HIVECHECK_SECRET`: optional session signing key; otherwise generated at startup.
- `PORT`: web server port (default `5000`).
- `HOST`: web server bind address (default `127.0.0.1`).

## Docker

Build the current source instead of pulling the old Lab 8 image:

```bash
docker build -t hivecheck .
docker run --rm -p 127.0.0.1:8080:5000 -v hivecheck-data:/data -e HIVECHECK_DB=/data/hivecheck.db -e HOST=0.0.0.0 hivecheck
```

Open http://localhost:8080. The named volume preserves the simulated database.

## Documentation
- [Software Components](docs/COMPONENTS.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Development Methodology](docs/METHODOLOGY.md)
- [Data Model and ETL Pipeline](docs/DATA_MODEL.md)
- [Testing and Quality Assurance](docs/TESTING.md)

## Development checks

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -v --cov=src --cov=app --cov-report=term-missing
python -m ruff check app.py src tests
python -m bandit -r app.py src
```

See the testing guide for the core/data coverage target and requirement mapping.
