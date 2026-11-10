# Incident Desk

A working prototype of the IT Incident Management Platform described in
`Data_Intensive_Systems_Report.docx`. Python, Streamlit and Psycopg run against
three independent PostgreSQL databases (FI, SE, DE) and a fourth reporting database.

## Start

Install and start Docker Desktop with Linux containers, then run from this folder:

```powershell
docker compose up -d --build
```

Open **http://localhost:8501**. First startup downloads images, builds the app,
creates schemas and loads fictional demo data. Database volumes preserve changes
across restarts. `docker compose down` stops the project and keeps those volumes.

## Demo accounts

Choose **Finland** as the account home country. Password: **`DemoSupport!2026`**.

| Email | Role | Starting screen |
| --- | --- | --- |
| employee.fi@example.com | Employee | My incidents |
| employee2.fi@example.com | Another employee | My incidents |
| support.fi@example.com | Local IT | Support queue |
| support2.fi@example.com | Another technician | Support queue |
| global.fi@example.com | Global IT | Global overview |
| admin.fi@example.com | Administrator | Administration |

Equivalent accounts exist for Sweden and Germany: replace `.fi` with `.se` or
`.de` and select that account home country. There are 18 sample incidents total.

## Features

- Employees create incidents, view their own incidents and history, and edit their
  descriptions and categories. They cannot change processing fields.
- Support sees its current country's queue, filters status/priority, claims
  unassigned Open incidents, assigns technicians, adds notes, and records resolutions.
- All incident writes check `record_version`; an outdated edit is rejected and
  the draft stays visible until the user explicitly reloads. Incident state and
  its history commit or roll back together.
- Global IT sees reporting data only, with country workload, recurring categories,
  CSV export and per-country freshness warnings after five minutes or a failed sync.
- Administrators create accounts, maintain details, roles, active status and office
  country, maintain office names/addresses, and view administrative audit records.
  They have no incident-content access. Password hashes never appear in these views.
- The separate worker synchronises every 60 seconds even with no browser open.
  It retries failed countries independently, upserts by UUID and increasing version,
  and removes reporting records missing from a successful source snapshot.

## Data and design decisions

`incident_platform/service.py` contains access checks and business operations;
`app.py` contains presentation only. `sql/operational.sql` defines offices, users,
incidents, history and administrative audit. `sql/reporting.sql` contains only the
reporting projection and sync health. Each operational database also constrains its
offices to its own country.

The Word report is authoritative where it differs from the slides: reporting
receives incident UUID, country, category, priority, status, timestamps and version.
It receives **no users, descriptions, titles, support comments, history or attachments**.
Attachments and external notification integrations are outside this prototype.

One office per country is seeded. A user's immutable **home country** identifies
the account database used for login; their **current office country** routes new
incidents and local support access. Moving office never moves old incidents.
Employees select the original incident country to read earlier incidents. When a
user acts in another country, a local identity reference with the same UUID is
created for foreign keys; it cannot authenticate there. Authorisation always reads
the canonical home account, so role changes and deactivation affect existing sessions.
New accounts use unique email addresses within their home country.

Sync reads full snapshots for this small prototype, avoiding commit-order bugs
from timestamp watermarks. Advisory locks serialize overlapping syncs per country;
failed snapshots never trigger deletion reconciliation. This is application-level
replication, not PostgreSQL streaming replication. For large datasets, replace full
scans with a transactional outbox/change feed including deletion tombstones.

## Validate

Run all tests inside Docker:

```powershell
docker compose --profile test run --rm --build test
```

Integration tests create and reset dedicated **`incidents_test`** databases on the
four project servers; demo databases are untouched. Tests verify authentication,
partitioning, employee ownership, role/country restrictions, incident lifecycle,
simultaneous updates, transactional rollback on audit failure, reporting privacy,
idempotency, version protection, deletion propagation, failure isolation, office
transfers and Streamlit user flows.

For local Python development (Python 3.11+):

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
docker compose up -d db-fi db-se db-de db-global
.\.venv\Scripts\python.exe -m incident_platform.bootstrap
```

Run these in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
.\.venv\Scripts\python.exe -m incident_platform.sync
```

To test locally:

```powershell
$env:RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q
```

Without `RUN_DB_TESTS=1`, only the password unit test runs; database/UI tests skip.
The default local PostgreSQL ports are 5433 (FI), 5434 (SE), 5435 (DE), 5436
(reporting). Override `DATABASE_URL_FI`, `_SE`, `_DE` and `_GLOBAL` for another setup.

## Demo walkthrough

1. Sign in as an employee and create a laptop incident. Find it under My incidents.
   Click its Incident ID in the list to open the incident form. Use Back to incidents
   to return to the list with your filters preserved.
2. Sign out, sign in as local support, open and claim the incident, and add a progress note.
3. Open the same incident in two independent support sessions. Save one edit, then
   save the other. The second must show a conflict until it reloads the record.
4. Record a resolution and mark the incident Resolved, then Closed.
5. Sign in as Global IT and wait up to a minute for the worker's next transfer.
   Compare country workloads and inspect last-success timestamps.
6. Sign in as the other employee to show that the first employee's incident is absent.

## Operations

```powershell
docker compose ps
docker compose logs --tail 50 app sync
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/backup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/restore-check.ps1 -Country fi -Backup backups/fi-TIMESTAMP.dump
```

Backup uses PostgreSQL custom-format dumps, transferred without PowerShell binary
redirection. Restore checks create an isolated database and report incident/history
counts, retaining the restored database for inspection. Backups contain personal
data: protect their storage and define retention before using real records.

This is a local coursework prototype with fictional credentials and data. Database
ports and the app bind to loopback on the host. The demo database owner has broad
permissions; production needs separate least-privilege app/sync accounts, managed
secrets, TLS, login throttling, session expiry, password reset, protected backups,
retention procedures and tested recovery objectives. No production RTO, RPO or
regulatory compliance is claimed. An unavailable home database prevents its users
from authenticating; other countries can keep processing their own incidents.
