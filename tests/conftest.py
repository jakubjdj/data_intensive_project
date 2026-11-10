"""Integration tests use separate *_test databases, never demo records."""
import os

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from incident_platform.config import COUNTRIES, database_url


@pytest.fixture(scope='session')
def databases():
    if os.getenv('RUN_DB_TESTS') != '1':
        pytest.skip('Set RUN_DB_TESTS=1 with PostgreSQL running to run integration/UI tests.')
    originals = {}
    for country in (*COUNTRIES, 'GLOBAL'):
        key = 'DATABASE_URL_' + country
        originals[key] = os.environ.get(key)
        config = conninfo_to_dict(database_url(country))
        test_name = config['dbname'] if config['dbname'].endswith('_test') else config['dbname'] + '_test'
        with psycopg.connect(database_url(country), autocommit=True, connect_timeout=4) as conn:
            if not conn.execute('SELECT 1 FROM pg_database WHERE datname=%s', (test_name,)).fetchone():
                conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(test_name)))
        config['dbname'] = test_name
        os.environ[key] = make_conninfo(**config)
        # Hard guard before any destructive statement.
        assert conninfo_to_dict(os.environ[key])['dbname'].endswith('_test')
        with psycopg.connect(os.environ[key], connect_timeout=4) as conn:
            conn.execute('DROP SCHEMA public CASCADE')
            conn.execute('CREATE SCHEMA public')
    from incident_platform.bootstrap import bootstrap
    bootstrap()
    yield
    for key, value in originals.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


@pytest.fixture
def accounts(databases):
    from incident_platform.service import authenticate
    from incident_platform.bootstrap import DEMO_PASSWORD
    return {country: {role: authenticate(country, f'{role}.{country.lower()}@example.com', DEMO_PASSWORD)
                     for role in ('employee','employee2','support','support2','global','admin')}
            for country in COUNTRIES}
