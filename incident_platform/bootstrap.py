"""Idempotent schema setup and fictional demonstration data."""
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from psycopg import sql

from .config import COUNTRIES, ROLES
from .db import connect
from .security import hash_password
from .sync import sync_once

ROOT = Path(__file__).resolve().parent.parent
DEMO_PASSWORD = 'DemoSupport!2026'


def uid(value):
    """Return a deterministic UUID for a demo key so repeated seeding is safe."""
    return uuid5(NAMESPACE_URL, 'incident-prototype/' + value)


def bootstrap():
    """Create schemas and missing demo rows, then sync reporting; return None.

    Seed three offices, 18 home accounts and 18 incidents plus creation history.
    Existing rows are preserved, including changed passwords and incident states.
    Database/schema errors propagate; reporting failures are handled by sync_once.
    """
    hashed = hash_password(DEMO_PASSWORD)
    for country, city in [('FI','Helsinki'), ('SE','Stockholm'), ('DE','Berlin')]:
        with connect(country) as conn:
            conn.execute((ROOT / 'sql/operational.sql').read_text())
            if not conn.execute("SELECT 1 FROM pg_constraint WHERE conname='operational_country'").fetchone():
                conn.execute(sql.SQL('ALTER TABLE offices ADD CONSTRAINT operational_country CHECK (office_country={})')
                             .format(sql.Literal(country)))
            office_id = uid(country + '/office')
            conn.execute("""INSERT INTO offices VALUES (%s,%s,%s,%s)
                ON CONFLICT DO NOTHING""", (office_id, country, city, f'Demo office, {city}'))
            for index, role in enumerate((*ROLES, 'Employee', 'Local IT')):
                local = ['employee','support','global','admin','employee2','support2'][index]
                conn.execute("""INSERT INTO users(user_id,office_id,home_country,current_country,
                    first_name,last_name,email,password_hash,role)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (uid(country + '/' + local), office_id, country, country, local.title(),
                     'Demo', f'{local}.{country.lower()}@example.com', hashed, role))
            for index, (title, category, priority, status) in enumerate([
                ('Laptop will not start', 'Hardware', 'High', 'Open'),
                ('VPN disconnects during calls', 'Network', 'Normal', 'In Progress'),
                ('Email does not synchronise', 'Email', 'Normal', 'Open'),
                ('New monitor flickers', 'Hardware', 'Low', 'Resolved'),
                ('Unable to access project drive', 'Access', 'High', 'Closed'),
                ('Printer driver fails to install', 'Software', 'Normal', 'Open')]):
                incident_id = uid(f'{country}/incident/{index}')
                reporter = uid(country + ('/employee2' if index == 5 else '/employee'))
                result = conn.execute("""INSERT INTO incidents
                    (incident_id,office_id,reporter_id,assignee_id,title,description,category,priority,status,resolution)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING incident_id""",
                    (incident_id, office_id, reporter, uid(country + '/support') if status != 'Open' else None,
                     title, f'{title}. Fictional demonstration incident from the {city} office.', category,
                     priority, status, 'Replaced equipment or restored access; confirmed with reporter.'
                     if status in ('Resolved','Closed') else '')).fetchone()
                if result:
                    conn.execute("""INSERT INTO history(history_id,incident_id,user_id,action,new_status,comment)
                        VALUES (%s,%s,%s,'Created',%s,'Fictional demonstration record.')""",
                        (uid(f'{country}/history/{index}'), incident_id, reporter, status))
    with connect('GLOBAL') as conn:
        conn.execute((ROOT / 'sql/reporting.sql').read_text())
    sync_once()


if __name__ == '__main__':
    bootstrap()
    print('Schema and fictional demo records ready. See README.md for sign-in accounts.')
