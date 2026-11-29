# Development Methodology

## 1. Software Development Lifecycle (SDLC)

The proposed full HiveCheck project uses Agile Scrum with two-week sprints,
planned against the fixed milestones: requirements by December 18, 2026,
software and model by March 26, 2027, pilot by April 16, 2027, and go-live by
April 30, 2027. Reviews and retrospectives are intended to provide feedback on
scope, quality and risk before the next sprint.

For the classroom prototype, development builds on the Lab 8 implementation.
The remaining changes are grouped into two pull requests: prototype functionality
followed by testing, documentation and finalization.

## 2. Version Control and Branching

GitHub Flow is used: feature branches start from `main` and return to `main`
through pull requests. Commits describe the changes using conventional prefixes
such as `feat:`, `fix:`, `docs:` and `test:`. The original Lab 8 repository is
retained separately from the Phase 2 fork.

## 3. Definition of Done

- Code runs locally without known functional regressions.
- Unit and integration tests pass and relevant static analysis findings are reviewed.
- README and technical documentation reflect the implemented functionality.
- Changes are reviewed through a pull request before merging.

## 4. Quality Assurance

The prototype uses automated tests for the estimator, ETL validation, database
constraints, persistence, ownership, login, CSRF protection, dashboard, simulation
and report generation. pytest-cov measures line coverage; the target is at least
80% for `src/core` and `src/data`. Ruff checks common Python code defects and
Bandit checks security-sensitive patterns. See [Testing](TESTING.md) for commands
and the requirement-to-test mapping.

The proposed field pilot is a separate validation activity. Real sensor
performance, model accuracy against manual inspections, battery life and
inspection reduction cannot be demonstrated by the simulated dataset.
