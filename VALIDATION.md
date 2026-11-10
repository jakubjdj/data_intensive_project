# Prototype validation — 9 November 2026

Executed against real PostgreSQL 17 databases using the supplied Docker Compose
environment. Python 3.12 runs inside the application/test containers.

Command: `docker compose --profile test run --rm --build test`

Result: **16 passed**. Database tests use isolated `incidents_test` databases;
normal demonstration data remain separate. One dependency deprecation warning
from Streamlit/NumPy did not affect the result.

Verified scenarios:

- Correct and incorrect authentication, and rejection of a wrong home country.
- Country fragmentation across FI, SE and DE.
- Employee ownership, allowed edits and rejection of processing-field edits.
- Support country restrictions; Global IT and administrator content restrictions.
- Rejection of a cross-country assignee.
- Claim, resolution requirements, closure and chronological history.
- Two simultaneous PostgreSQL writers: exactly one succeeds at a given version.
- A deliberate history-insert failure rolls back the incident change and version.
- Reporting allowlist, duplicate-safe retries, version regression protection and
  deletion reconciliation.
- A failed country transfer leaves other countries operational, records the
  failure and recovers on retry.
- Administrator office transfers retain access to old incidents and route new
  ones correctly; disabling the account blocks its existing session.
- Streamlit sign-in for all roles, request creation, invalid login, support save,
  stale-draft rejection/reload and account creation.

UI revision: the incident list uses clickable incident IDs to open a separate
form view. The five UI tests passed locally against PostgreSQL after this change,
including return navigation with preserved filters and stale-edit rejection/reload.

Backup verification: `scripts/backup.ps1` successfully exported FI, SE and DE.
`scripts/restore-check.ps1` restored the Finnish dump into a newly created isolated
database and verified **6 incidents and 6 history entries**. The restored database
was retained for inspection. This is a functional restore exercise, not an RTO/RPO
measurement or a production disaster-recovery certification.
