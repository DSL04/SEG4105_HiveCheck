# Testing and Quality Assurance

## 1. Running the checks

Install application and development dependencies in the active virtual environment:

```bash
python -m pip install -r requirements-dev.txt
```

Run the full dynamic test suite and measure coverage for the application:

```bash
python -m pytest -v --cov=src --cov=app --cov-report=term-missing --cov-report=xml
```

Run the separate core/data coverage target defined in the methodology:

```bash
python -m pytest -q --cov=src.core --cov=src.data --cov-fail-under=80
```

Run static analysis against application source. Ruff also checks the tests.

```bash
python -m ruff check app.py src tests
python -m bandit -r app.py src
```

The tests use isolated in-memory or temporary SQLite databases, not the local
application database. Test PDFs are generated and parsed in memory. The app
requires only `requirements.txt`; development tools are not installed in the
Docker runtime image.

## 2. Requirement-to-Test Mapping

| Area | Automated evidence | Expected result |
| --- | --- | --- |
| Strength and contract logic | `test_strength.py`, `test_core.py` | Estimates stay within 0–20; 8 frames passes, below 8 alerts |
| Authentication | `test_core.py`, `test_app.py` | Salted hashes; valid login; invalid credentials and stale accounts rejected |
| Authorization | `test_app.py`, `test_data.py` | Grower sees all hives; each beekeeper sees only owned hives, including exports |
| CSRF | `test_app.py` | Missing and invalid tokens reject writes without changing data |
| Sensor coverage | `test_data.py` | 200 hives, 134,400 readings, every expected 15-minute timestamp over seven days |
| ETL validation | `test_data.py` | Normalize valid inputs; reject invalid timestamps, ranges and nonfinite values |
| Data integrity | `test_data.py` | Foreign keys and uniqueness enforced; invalid batch rolls back |
| Persistence | `test_data.py` | Accounts and readings retained on reopening; reseeding does not duplicate data |
| Dashboard and history | `test_app.py` | Filters, sorting before pagination, branding, history ranges, chart and recent readings render; inaccessible hives return 404 |
| Simulation | `test_app.py`, `test_data.py` | Grower advances each hive by exactly 15 minutes; beekeeper request rejected |
| Compliance reports | `test_core.py`, `test_app.py` | Correct compliance and per-hive history CSV values; range cutoffs, PDF content and ownership verified |
| Health and styles | `test_app.py` | Public health and CSS routes return 200; streamed responses are closed |

## 3. Static Analysis Notes

Bandit exceptions are limited to the documented shared demo password (B105) and
deterministic random number generation for sensor simulation (B311). These
values are not production credentials or cryptographic randomness. Password
salts and CSRF/session tokens use the `secrets` module. These exceptions do not
imply that the classroom application is production-secure.

For the Phase 2 report, record the actual tool outputs, pass/fail counts and
coverage obtained from the final branch. Do not treat the expected results in
this document as observed test results.

## 4. Validation Outside the Prototype

The test suite verifies the simulated data and software behaviour. It cannot
establish the ±0.5-frame field accuracy target, hardware battery life, real
network reporting reliability, production encryption, user training or a 70%
reduction in manual inspections. Those are planned acceptance activities for the
full project.
