"""Short-lived PostgreSQL transactions with dict rows and bounded timeouts."""
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from .config import database_url


@contextmanager
def connect(country):
    """Yield a connection for FI/SE/DE/GLOBAL; commit on success, else roll back.

    Close on exit. Connection/lock/statement timeouts are 4/5/15 seconds; timestamps
    use UTC. Invalid countries raise ValueError; Psycopg connection/query errors
    propagate to the caller. Never retain this connection across UI interactions.
    """
    # Each operation is one short transaction; no connection survives UI editing.
    with psycopg.connect(database_url(country), row_factory=dict_row,
                         connect_timeout=4,
                         options="-c lock_timeout=5000 -c statement_timeout=15000 -c timezone=UTC") as conn:
        yield conn
