# Data Model and Pipeline

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ HIVES : owns
    HIVES ||--o{ READINGS : records
    USERS {
        INTEGER id PK
        TEXT username UK
        TEXT name
        TEXT role
        TEXT password_hash
    }
    HIVES {
        TEXT id PK
        INTEGER owner_id FK
    }
    READINGS {
        TEXT hive_id PK, FK
        TEXT taken_at PK
        REAL weight_kg
        REAL temp_c
        REAL sound_db
        REAL frames
    }
```

Each hive belongs to one beekeeper. A beekeeper owns multiple hives; the grower
account has no assigned hives but has global read access. Each hive has multiple
readings, uniquely identified by the pair `(hive_id, taken_at)`.

## 2. Data Dictionary

| Table | Field | SQLite type | Description and constraints |
| --- | --- | --- | --- |
| users | id | INTEGER | Primary key |
| users | username | TEXT | Unique, required login name |
| users | name | TEXT | Required display name |
| users | role | TEXT | Required; `grower` or `beekeeper` |
| users | password_hash | TEXT | Required salted PBKDF2 hash |
| hives | id | TEXT | Required primary key, e.g. H001 |
| hives | owner_id | INTEGER | Required foreign key to users.id |
| readings | hive_id | TEXT | Required foreign key to hives.id; part of primary key |
| readings | taken_at | TEXT | Required ISO 8601 simulated timestamp; part of primary key |
| readings | weight_kg | REAL | Required; 0–100 kg |
| readings | temp_c | REAL | Required; −40 to 60 °C |
| readings | sound_db | REAL | Required; 0–120 dB |
| readings | frames | REAL | Required heuristic estimate; 0–20 frames |

Ownership of hives by beekeeper accounts is established by the demo seed data;
the database role check alone does not enforce that relationship. The prototype
does not expose user or hive registration endpoints.

## 3. Schema-on-Write ETL Pipeline

```mermaid
flowchart TD
    A[Sensor simulator: weight, temperature, sound] --> B[Extract generated rows]
    B --> C[Validate ID, timestamp, finite values and ranges]
    C -->|Valid| D[Normalize fields and calculate frames]
    C -->|Invalid| X[Reject batch]
    D --> E[Load rows in SQLite transaction]
    E -->|Constraint violation| X
    E -->|Commit| F[Readings table]
    F --> G[Account-scoped summaries and history]
    G --> H[Dashboard and alerts]
    G --> I[CSV and PDF compliance reports]
```

The timestamp must be aligned to a 15-minute interval on the simulated clock;
values outside the supported ranges or nonfinite numbers are rejected. Strength
is calculated before insertion, so every stored reading already contains its
normalized fields and derived estimate. The database enforces referential
integrity and prevents duplicate timestamps per hive. This is ETL (schema on
write), not a raw-data ELT design.
