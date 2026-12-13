"""Single-worker, restart-safe asynchronous reporting replication."""
import logging
import time

from .config import COUNTRIES
from .db import connect

log = logging.getLogger(__name__)
FIELDS = 'incident_id,office_country,category,priority,status,created_at,updated_at,record_version'


def sync_country(country):
    """Copy one FI/SE/DE snapshot to reporting; return True after a committed sync.

    Return False if another transfer holds the country advisory lock. Upsert only
    newer versions and remove reporting rows absent from a successful snapshot.
    Read no personal fields or history. Invalid countries raise ValueError;
    database failures propagate and roll back this country's reporting transaction.
    """
    if country not in COUNTRIES:
        raise ValueError('Unknown country')
    with connect('GLOBAL') as target:
        # Serialises overlapping runs for this country, including deletion
        # reconciliation. Lock is released automatically on commit/rollback.
        locked = target.execute('SELECT pg_try_advisory_xact_lock(%s) AS locked',
                                (list(COUNTRIES).index(country) + 9100,)).fetchone()['locked']
        if not locked:
            return False
        target.execute("""INSERT INTO sync_state(office_country,last_attempt)
            VALUES (%s,clock_timestamp()) ON CONFLICT (office_country)
            DO UPDATE SET last_attempt=EXCLUDED.last_attempt""", (country,))
        # One source statement gives a consistent snapshot; no fragile timestamp
        # watermark can skip a transaction that committed late.
        with connect(country) as source:
            rows = source.execute("""SELECT i.incident_id,o.office_country,i.category,i.priority,
                i.status,i.created_at,i.updated_at,i.record_version
                FROM incidents i JOIN offices o USING(office_id)""").fetchall()
        for row in rows:
            target.execute(f"""INSERT INTO reporting_incidents({FIELDS})
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (incident_id) DO UPDATE SET
                category=EXCLUDED.category,priority=EXCLUDED.priority,status=EXCLUDED.status,
                updated_at=EXCLUDED.updated_at,record_version=EXCLUDED.record_version
                WHERE reporting_incidents.record_version < EXCLUDED.record_version""", tuple(row.values()))
        target.execute("DELETE FROM reporting_incidents WHERE office_country=%s AND NOT (incident_id=ANY(%s::uuid[]))",
                       (country, [row['incident_id'] for row in rows]))
        target.execute("""UPDATE sync_state SET last_success=clock_timestamp(),
            consecutive_failures=0,error=NULL WHERE office_country=%s""", (country,))
    return True


def sync_once():
    """Attempt each country independently; return {country: success_bool}.

    Catch transfer errors, log their class and attempt to record sync health.
    One failed country does not prevent the remaining countries from syncing.
    """
    results = {}
    for country in COUNTRIES:
        try:
            results[country] = sync_country(country)
        except Exception as exc:
            # Error class only: DB exception text can include row content/secrets.
            log.warning('Reporting transfer failed: country=%s error=%s', country, type(exc).__name__)
            results[country] = False
            try:
                with connect('GLOBAL') as conn:
                    conn.execute("""INSERT INTO sync_state(office_country,last_attempt,consecutive_failures,error)
                        VALUES (%s,clock_timestamp(),1,%s) ON CONFLICT (office_country) DO UPDATE
                        SET last_attempt=EXCLUDED.last_attempt,
                        consecutive_failures=sync_state.consecutive_failures+1,error=EXCLUDED.error""",
                        (country, type(exc).__name__))
            except Exception:
                log.warning('Reporting status unavailable: country=%s', country)
    return results


def main():
    """Run reporting cycles approximately every 60 seconds until interrupted."""
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    while True:
        started = time.monotonic()
        sync_once()
        time.sleep(max(1, 60 - (time.monotonic() - started)))


if __name__ == '__main__':
    main()
