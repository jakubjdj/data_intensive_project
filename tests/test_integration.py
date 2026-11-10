from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest

from incident_platform import service as svc
from incident_platform.bootstrap import DEMO_PASSWORD
from incident_platform.config import COUNTRIES
from incident_platform.db import connect
from incident_platform.sync import sync_country, sync_once


def new(session):
    return svc.create_incident(session, 'Test request', 'Fictional test description', 'Hardware')


def test_authentication(accounts):
    assert svc.authenticate('FI', 'employee.fi@example.com', DEMO_PASSWORD)
    assert svc.authenticate('FI', 'employee.fi@example.com', 'wrong') is None
    assert svc.authenticate('DE', 'employee.fi@example.com', DEMO_PASSWORD) is None


@pytest.mark.parametrize('country', COUNTRIES)
def test_partitioning_and_ownership(accounts, country):
    account = accounts[country]
    location, incident = new(account['employee'])
    assert location == country
    for shard in COUNTRIES:
        with connect(shard) as conn:
            found = conn.execute('SELECT * FROM incidents WHERE incident_id=%s', (incident,)).fetchone()
            assert bool(found) == (shard == country)
    with pytest.raises(svc.AccessDenied):
        svc.get_incident(account['employee2'], country, incident)
    assert incident not in [r['incident_id'] for r in svc.list_incidents(account['employee2'], country)]
    with pytest.raises(svc.AccessDenied):
        svc.update_incident(account['employee'], country, incident, 0, status='Closed')
    svc.update_incident(account['employee'], country, incident, 0, description='Updated details')


def test_role_and_country_boundaries(accounts):
    _, incident = new(accounts['FI']['employee'])
    for role in ('global','admin'):
        with pytest.raises(svc.AccessDenied):
            svc.get_incident(accounts['FI'][role], 'FI', incident)
        with pytest.raises(svc.AccessDenied):
            svc.update_incident(accounts['FI'][role], 'FI', incident, 0, status='In Progress')
    with pytest.raises(svc.AccessDenied):
        svc.get_incident(accounts['SE']['support'], 'FI', incident)
    with pytest.raises(svc.AccessDenied):
        svc.reporting(accounts['FI']['support'])
    with pytest.raises(svc.AccessDenied):
        svc.admin_users(accounts['FI']['employee'], 'FI')
    with pytest.raises(ValueError):
        svc.update_incident(accounts['FI']['support'], 'FI', incident, 0,
                            assignee_id=accounts['DE']['support'].user_id)


def test_claim_lifecycle_and_history(accounts):
    emp, support = accounts['FI']['employee'], accounts['FI']['support']
    _, incident = new(emp)
    assert svc.claim_incident(support, 'FI', incident, 0) == 1
    with pytest.raises(svc.Conflict):
        svc.claim_incident(accounts['FI']['support2'], 'FI', incident, 0)
    with pytest.raises(ValueError):
        svc.update_incident(support, 'FI', incident, 1, status='Resolved')
    svc.update_incident(support, 'FI', incident, 1, status='Resolved', resolution='Replaced charger', comment='Confirmed working')
    svc.update_incident(support, 'FI', incident, 2, status='Closed')
    row, history = svc.get_incident(emp, 'FI', incident)
    assert row['record_version'] == 3 and row['status'] == 'Closed'
    assert len(history) == 4 and history[-2]['comment'] == 'Confirmed working'


def test_real_concurrent_writers_allow_only_one_commit(accounts):
    _, incident = new(accounts['SE']['employee'])

    def write(role):
        try:
            svc.update_incident(accounts['SE'][role], 'SE', incident, 0, priority='High')
            return 'saved'
        except svc.Conflict:
            return 'conflict'

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(write, ['support','support2']))
    assert sorted(results) == ['conflict','saved']
    row, history = svc.get_incident(accounts['SE']['employee'], 'SE', incident)
    assert row['record_version'] == 1 and len(history) == 2


def test_history_failure_rolls_back_incident_update(accounts):
    _, incident = new(accounts['DE']['employee'])
    with connect('DE') as conn:
        conn.execute("""CREATE OR REPLACE FUNCTION reject_test_history() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN IF NEW.comment = 'FAIL_TEST' THEN RAISE EXCEPTION 'test failure'; END IF; RETURN NEW; END $$""")
        conn.execute('CREATE TRIGGER test_history_failure BEFORE INSERT ON history FOR EACH ROW EXECUTE FUNCTION reject_test_history()')
    try:
        with pytest.raises(psycopg.Error):
            svc.update_incident(accounts['DE']['support'], 'DE', incident, 0, priority='Critical', comment='FAIL_TEST')
        row, history = svc.get_incident(accounts['DE']['employee'], 'DE', incident)
        assert row['record_version'] == 0 and row['priority'] == 'Normal' and len(history) == 1
    finally:
        with connect('DE') as conn:
            conn.execute('DROP TRIGGER test_history_failure ON history')
            conn.execute('DROP FUNCTION reject_test_history()')


def test_reporting_projection_idempotency_versions_and_deletions(accounts):
    _, incident = new(accounts['FI']['employee'])
    assert sync_country('FI')
    rows, state = svc.reporting(accounts['FI']['global'])
    first = next(r for r in rows if r['incident_id'] == incident)
    assert set(first) == {'incident_id','office_country','category','priority','status','created_at','updated_at','record_version'}
    assert next(s for s in state if s['office_country'] == 'FI')['last_success']
    assert sync_country('FI')
    with connect('GLOBAL') as conn:
        conn.execute('UPDATE reporting_incidents SET record_version=100 WHERE incident_id=%s', (incident,))
    assert sync_country('FI')
    with connect('GLOBAL') as conn:
        assert conn.execute('SELECT record_version FROM reporting_incidents WHERE incident_id=%s', (incident,)).fetchone()['record_version'] == 100
        assert conn.execute('SELECT count(*) AS n FROM reporting_incidents WHERE incident_id=%s', (incident,)).fetchone()['n'] == 1
    with connect('FI') as conn:
        conn.execute('DELETE FROM incidents WHERE incident_id=%s', (incident,))
    sync_country('FI')
    rows, _ = svc.reporting(accounts['FI']['global'])
    assert incident not in [r['incident_id'] for r in rows]


def test_country_failure_isolated_and_retried(accounts, monkeypatch):
    with monkeypatch.context() as context:
        context.setenv('DATABASE_URL_DE', 'postgresql://incident:prototype@127.0.0.1:1/unavailable')
        result = sync_once()
        assert result == {'FI':True,'SE':True,'DE':False}
        _, states = svc.reporting(accounts['FI']['global'])
        assert next(s for s in states if s['office_country'] == 'DE')['consecutive_failures'] == 1
        _, incident = new(accounts['SE']['employee'])
        svc.claim_incident(accounts['SE']['support'], 'SE', incident, 0)
    assert sync_country('DE')


def test_admin_move_keeps_old_incidents_and_routes_new_ones(accounts):
    admin = accounts['FI']['admin']
    data = {'first_name':'Transfer','last_name':'Demo','email':f'{uuid4()}@example.com',
            'role':'Employee','current_country':'FI','active':True}
    user_id = svc.save_user(admin, 'FI', data, password='TransferPassword!')
    employee = svc.authenticate('FI', data['email'], 'TransferPassword!')
    _, old_incident = new(employee)
    data['current_country'] = 'SE'
    svc.save_user(admin, 'FI', data, user_id, 0)
    assert svc.get_incident(employee, 'FI', old_incident)[0]['reporter_id'] == user_id
    country, new_incident = new(employee)
    assert country == 'SE'
    svc.update_incident(employee, 'FI', old_incident, 0, category='Network')
    svc.update_incident(employee, 'SE', new_incident, 0, description='Moved office request')
    assert len([a for a in svc.audit_log(admin, 'FI') if a['entity_id'] == user_id]) == 2
    data['active'] = False
    svc.save_user(admin, 'FI', data, user_id, 1)
    with pytest.raises(svc.AccessDenied):
        svc.get_incident(employee, 'FI', old_incident)
