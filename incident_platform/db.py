from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from .config import database_url


@contextmanager
def connect(country):
    # Each operation is one short transaction; no connection survives UI editing.
    with psycopg.connect(database_url(country), row_factory=dict_row,
                         connect_timeout=4,
                         options="-c lock_timeout=5000 -c statement_timeout=15000 -c timezone=UTC") as conn:
        yield conn
