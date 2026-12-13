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

After changing application files, run `docker compose up -d --build app`, reload
the browser and sign in again. Rebuild `sync` too when changing the worker:
`docker compose up -d --build app sync`.

If the page does not open, check `docker compose ps` and
`docker compose logs --tail 50 app init sync`. Docker Desktop must be running;
the app and database ports listed below must be available.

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

For example, Sweden uses `employee.se@example.com` and `support.se@example.com`;
Germany uses `employee.de@example.com` and `support.de@example.com`.
All 18 seeded accounts use the password above unless subsequently changed.

A fresh installation has three offices (Helsinki, Stockholm, Berlin), 18 accounts,
18 incidents and 18 creation-history entries. Each country has these six incidents:

| Subject | Category | Priority | Initial status | Reporter |
| --- | --- | --- | --- | --- |
| Laptop will not start | Hardware | High | Open | employee |
| VPN disconnects during calls | Network | Normal | In Progress | employee |
| Email does not synchronise | Email | Normal | Open | employee |
| New monitor flickers | Hardware | Low | Resolved | employee |
| Unable to access project drive | Access | High | Closed | employee |
| Printer driver fails to install | Software | Normal | Open | employee2 |

Totals change as users create or edit records. Startup adds missing seeded rows
without resetting existing incidents or accounts. All seeded data are fictional.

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
  Global IT can also click **Refresh reporting view** to synchronise immediately;
  a confirmation or country-specific warning shows the outcome.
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

## Source layout and service contracts

| File | Responsibility |
| --- | --- |
| `app.py` | Streamlit login, forms, queues, analytics and administration |
| `incident_platform/service.py` | Authorised operations; docstrings describe inputs, outputs and errors |
| `incident_platform/db.py` | Commit on success, rollback on error, close on exit |
| `incident_platform/security.py` | Password hashing and verification |
| `incident_platform/config.py` | Country/role/field choices and connection configuration |
| `incident_platform/bootstrap.py` | Schema creation and repeatable fictional seed data |
| `incident_platform/sync.py` | Replication and per-country failure handling |
| `sql/operational.sql` | Operational tables, indexes and constraints |
| `sql/reporting.sql` | Reporting projection and synchronisation health |
| `tests/` | Password, database integration and Streamlit UI tests |
| `scripts/` | Backup and isolated restore verification |

The service accepts a `Session(home_country, user_id)` and rechecks its canonical
account on every operation. Query results are dictionary rows. Country arguments
use `FI`, `SE`, `DE`, with `GLOBAL` also accepted for database connections.
`AccessDenied` rejects access, `Conflict` rejects stale drafts, and `ValueError`
rejects invalid fields. Database exceptions propagate to the UI for handling.
Incident/history writes share a transaction; account/office changes and their
administrative audit entries also share a transaction in the target database.

## Alignment with Part 1

| Design or assignment requirement | Implemented behaviour |
| --- | --- |
| Chapter 2: login | Home-country authentication and role-specific starting screen |
| Chapter 2: create an incident | Employee submission into the current office country's database |
| Chapter 2: personal incidents | Own records, category/description editing and activity history |
| Chapter 2: update an incident | Assignment, priority, status, notes and resolution |
| Chapter 2: support queue | Country scope, status/priority filters and claiming |
| Chapter 2: global analytics | Country workload, recurring categories and freshness |
| Separate country databases | Three PostgreSQL services with separate persistent volumes |
| Replication | One-way application-level copies into a fourth PostgreSQL service |
| Concurrency and transactions | Version-checked updates and atomic incident/history commits |

Differences from the mockups: details open on a separate screen rather than beside
the list; IDs use a country prefix and UUID fragment rather than sequential mockup
numbers. Attachments and external notifications are not implemented. The Word
report's reporting allowlist takes precedence over slide wording suggesting that
history is copied. Manual reporting sync is an addition; automatic replication
remains enabled.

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
   Compare country workloads and inspect last-success timestamps. Alternatively,
   click **Refresh reporting view** for immediate sync and a result message.
6. Sign in as the other employee to show that the first employee's incident is absent.

For concurrency, use independent sessions such as a normal browser window and a
private window, signed in as `support.fi@example.com` and `support2.fi@example.com`.
Both must open the same incident before the first saves.

The global dashboard shows counts/charts rather than ticket subjects. Its
**Countries** filter must include the incident's country. The worker and dashboard
each run on a 60-second interval, so automatic visibility can take roughly two
minutes. The refresh button synchronises first, then reads the reporting copy;
it displays a success message or a warning listing countries that did not refresh.

### Part 1 Section 3.5 validation demonstrations

| Scenario | Demonstration |
| --- | --- |
| Valid/invalid login | Try an incorrect password, then valid credentials |
| Country partitioning | Create as each country's employee; show the corresponding local support queue |
| Employee access | Sign in as employee2; the first employee's new incident is absent |
| Local IT access | Show the fixed country and local support workspace |
| Global IT access | Show reporting without incident-edit controls |
| Reporting sync | Create/update locally; show updated global counts after a worker cycle |
| Concurrent edits | Save in one technician session; show conflict and reload in the other |

UI demonstrations show visible behaviour; integration tests also verify database
partitioning, rejected access and transactional consistency directly.

## Submission checklist

- Provide an accessible repository/archive link containing source, SQL,
  `compose.yaml`, `Dockerfile`, `requirements.txt`, tests and this README.
- Verify startup with the documented command. Existing Docker volumes are not
  required: bootstrap creates schemas and fictional demo data.
- Record a video of at most 10 minutes. Suggested allocation: 1 minute for
  architecture/login, 2 for employee creation/reading, 2 for support processing,
  1 for ownership/country restrictions, 2 for concurrent edits, 1 for reporting
  replication, and 1 for test evidence and limitations.
- Update Part 1's draft validation claims using measured results in `VALIDATION.md`.
  Distinguish mockup numbers from actual seeded counts.
- Review externally adapted functions for attribution and follow the course's
  disclosure rules. A dependency list alone does not establish code originality.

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

## Dependencies and references

Python packages are pinned in `requirements.txt`; image tags appear in `Dockerfile`
and `compose.yaml`. The following projects provide framework/tool functionality:

- [Python](https://www.python.org/): application language, standard-library password
  hashing, UUIDs and logging; container runtime Python 3.12.
- [Streamlit](https://docs.streamlit.io/): UI and `AppTest` testing; version 1.51.0.
- [Pandas](https://pandas.pydata.org/docs/): reporting aggregation and CSV export;
  installed through Streamlit's dependencies, not separately pinned.
- [Psycopg](https://www.psycopg.org/psycopg3/docs/): PostgreSQL driver and transaction
  handling; `psycopg[binary]` 3.2.12.
- [PostgreSQL](https://www.postgresql.org/docs/17/): relational storage, constraints,
  transactions and advisory locks; image `postgres:17-alpine`.
- [pytest](https://docs.pytest.org/): automated tests; version 8.4.2.
- [Docker Compose](https://docs.docker.com/compose/): local multi-container deployment.

These are dependency acknowledgements, not a certification of application-code
originality. Any functions adapted from other sources need their own references.
