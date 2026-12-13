# Prototype validation

## Latest execution: 29 November 2026

Executed against real PostgreSQL 17 databases using the supplied Docker Compose
environment. Python 3.12 runs inside the application/test containers.

```powershell
docker compose --profile test run --rm --build test
```

Result: **18 passed in 16.58 seconds**, exit code 0. Three Streamlit/NumPy
deprecation warnings did not affect the result. This is a functional test run,
not a performance benchmark.

The session fixture creates/resets dedicated `incidents_test` databases on all
four project servers. It guards the database-name suffix before resetting schemas.
Tests use these databases rather than demo incident records. The Compose command
also runs the normal, non-resetting bootstrap as a startup dependency. Do not run
multiple test suites against the same test databases simultaneously.

Verified scenarios:

- Correct/incorrect authentication and rejection of a wrong home country.
- Country fragmentation across FI, SE and DE.
- Employee ownership, allowed edits and rejection of processing-field edits.
- Support country restrictions; Global IT and administrator content restrictions.
- Rejection of a cross-country assignee.
- Claiming, resolution requirements, closure and chronological history.
- Two simultaneous PostgreSQL writers: exactly one succeeds at a given version.
- A deliberate history-insert failure rolls back incident state and version.
- Reporting allowlist, duplicate-safe retries, version regression protection and
  deletion reconciliation.
- A failed country transfer leaves other countries operational, records the
  failure and recovers on retry.
- Administrator office transfers retain access to old incidents and route new
  ones correctly; disabling the account blocks its existing session.
- Streamlit sign-in for all roles, incident creation, invalid login, support save,
  stale-draft rejection/reload and account creation.
- Incident-ID navigation opens the form; returning preserves list filters.
- Global IT's refresh button copies a newly created, previously unsynchronised
  incident and increases the displayed total without waiting for the worker.

The six UI tests use Streamlit's `AppTest`; they do not constitute a manual visual
review in every browser. Tests do not establish production security, legal
compliance, load capacity or recovery-time guarantees.

## Running-app checks: 29 November 2026

Before the manual refresh change, a read-only comparison found all operational
incidents present in reporting with matching versions: FI 12, SE 6, DE 6. All
three country sync states showed a recent success and no errors. These counts
reflect that session's activity; a fresh installation seeds 18 incidents.

After the refresh change passed the suite, the app container was rebuilt and
restarted. Its `/_stcore/health` endpoint returned `ok`. The refresh behaviour was
verified by the UI test above; health alone does not verify UI behaviour.

## Earlier backup exercise: 9 November 2026

The earlier validation record reports that `scripts/backup.ps1` exported FI, SE
and DE. `scripts/restore-check.ps1` restored the Finnish dump into a new isolated
database and verified **6 incidents and 6 history entries**, retaining the restored
database for inspection. This exercise was not repeated in the latest test run.
It is a functional restore exercise, not an RTO/RPO measurement or production
disaster-recovery certification.

The earlier suite result was **16 passed**. The latest 18-test result supersedes
that count; it includes incident navigation and immediate reporting refresh tests.
