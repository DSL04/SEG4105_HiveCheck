# System Architecture

## 1. Architectural Style

HiveCheck uses a layered modular monolith: one Flask application with separate
presentation, core logic and data access packages. SQLite stores the prototype's
accounts, hives and time-series readings in one file. This avoids separate
services while keeping the estimator and storage replaceable.

## 2. Component Interaction Diagram

```mermaid
flowchart LR
    Simulator[Simulated sensors] -->|15-minute batches| Pipeline[ETL pipeline]
    Pipeline -->|validated measurements| Strength[Strength estimator]
    Strength -->|estimated frames| Pipeline
    Pipeline -->|normalized rows| Repository[SQLite repository]
    Repository <--> DB[(Users, hives, readings)]
    Browser[Grower / Beekeeper] <-->|HTML, JSON, CSV, PDF| Routes[Flask routes]
    Routes -->|account lookup and scoped queries| Repository
    Routes --> Auth[Password verification]
    Routes -->|contract status| Strength
    Routes -->|authorized summaries| Reports[Report generator]
    Routes -->|grower advances clock| Repository
    Repository -->|requests simulated batch| Simulator
```

## 3. Data Flow and Execution Lifecycle

1. At first startup the repository creates the schema and seeds four demo
   accounts, 200 hives and 134,400 readings. Each hive has 672 readings, one every
   15 minutes over seven simulated days starting May 1, 2027.
2. The ETL pipeline generates weight, temperature and sound values, validates
   identifiers, timestamps and numeric ranges, then computes the estimated number
   of frames. The repository loads normalized rows in a transaction. Invalid or
   duplicate records cause the batch to roll back.
3. Login verifies a salted PBKDF2 password hash. Flask keeps the account ID in a
   signed session cookie. Form submissions require a CSRF token. The repository
   applies the authenticated account's ownership condition to hive summaries and
   history: the grower has access to all hives; a beekeeper has access only to
   their own hives.
4. The dashboard shows the latest estimate and contract status of each visible
   hive. An estimate below eight frames is flagged as ALERT, otherwise OK. The
   dashboard supports sorting before pagination. The detail view shows the
   strength series and the most recent 12 readings in a selected window (all,
   last 24 hours or last three days), ending at the hive's latest simulated reading.
5. CSV and PDF downloads use the same authorized summaries. Reports include
   latest and average strength, reading counts and counts below eight frames for
   the available simulated period. A separate per-hive history CSV exports all
   sensor readings in the selected window under the same ownership rules.
6. The grower can advance the simulated clock by one 15-minute interval. The
   repository inserts one reading per hive. Existing data persists on restart.

## 4. Architecture Decisions

| Decision | Rationale | Trade-off |
| --- | --- | --- |
| Layered monolith | One deployable service is sufficient for the prototype | No independent service scaling |
| SQLite with constraints | Persistent relational storage without a separate database server | Limited concurrent writers |
| Simulated input and heuristic | Demonstrates ingestion and business logic without hardware or labelled training data | Does not validate real-world strength estimation |
| Server-rendered dashboard | Flask and Jinja2 support the required views with no separate frontend build | No continuous live updates |
| Docker | Reproducible application packaging and persistent database volume | Requires Docker to run the container |

## 5. Prototype Boundary

The simulated sensors stand in for the proposed hardware and gateways. The
strength calculation is a fixed heuristic, not a trained model. The dashboard
flags low strength on the next view of the processed reading; it does not send
email or SMS notifications. The classroom application runs locally and is not a
production security or reliability deployment. Field reporting frequency,
accuracy against manual inspections, battery life, encryption in transit and
inspection reduction require separate production validation.
