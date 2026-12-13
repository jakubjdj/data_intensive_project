from pathlib import Path

from streamlit.testing.v1 import AppTest

from incident_platform.bootstrap import DEMO_PASSWORD

APP = str(Path(__file__).resolve().parents[1] / 'app.py')


def signin(role):
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.text_input[0].set_value(f'{role}.fi@example.com')
    app.text_input[1].set_value(DEMO_PASSWORD)
    app.button[0].click().run()
    assert not app.exception
    assert not app.error
    return app


def test_employee_support_global_admin_screens(databases):
    employee = signin('employee')
    assert any(t.value == 'My incidents' for t in employee.title)
    employee.sidebar.radio[0].set_value('New incident').run()
    employee.text_input[0].set_value('UI test incident')
    employee.text_area[0].set_value('A fictional issue created through the UI test.')
    next(b for b in employee.button if b.label == 'Create incident').click().run()
    assert not employee.exception and not employee.error and employee.success
    support = signin('support')
    assert any(t.value == 'Support queue' for t in support.title)
    global_app = signin('global')
    assert any(t.value == 'Global overview' for t in global_app.title)
    admin = signin('admin')
    assert any(t.value == 'Administration' for t in admin.title)


def test_invalid_login_stays_on_signin(databases):
    app = AppTest.from_file(APP).run()
    app.text_input[0].set_value('employee.fi@example.com')
    app.text_input[1].set_value('wrong')
    app.button[0].click().run()
    assert app.error and 'Sign-in failed' in app.error[0].value
    assert 'session' not in app.session_state


def test_reporting_refresh_syncs_new_incident(accounts):
    from incident_platform import service as svc
    from incident_platform.sync import sync_once

    sync_once()
    app = signin('global')
    before = int(next(m for m in app.metric if m.label == 'Total incidents').value)
    _, incident_id = svc.create_incident(
        accounts['FI']['employee'], 'Refresh demo', 'New incident awaiting reporting sync.', 'Hardware')
    assert incident_id not in [r['incident_id'] for r in svc.reporting(accounts['FI']['global'])[0]]
    next(b for b in app.button if b.label == 'Refresh reporting view').click().run()
    assert not app.exception and not app.error
    assert any('Reporting updated' in s.value for s in app.success)
    assert int(next(m for m in app.metric if m.label == 'Total incidents').value) == before + 1
    assert incident_id in [r['incident_id'] for r in svc.reporting(accounts['FI']['global'])[0]]


def test_support_save_and_stale_draft_reload(databases):
    first, second = signin('support'), signin('support2')
    first_id = next(b.label for b in first.button if b.label.startswith('FI-'))
    next(b for b in first.button if b.label == first_id).click().run()
    next(b for b in second.button if b.label == first_id).click().run()
    next(s for s in first.selectbox if s.label == 'Priority').set_value('Critical')
    next(b for b in first.button if b.label == 'Save changes').click().run()
    assert not first.exception and not first.error and first.success
    next(s for s in second.selectbox if s.label == 'Priority').set_value('High')
    next(b for b in second.button if b.label == 'Save changes').click().run()
    assert not second.exception
    assert any('another session' in e.value for e in second.error)
    next(b for b in second.button if b.label == 'Reload latest incident').click().run()
    assert not second.exception and not second.error
    assert next(s for s in second.selectbox if s.label == 'Priority').value == 'Critical'


def test_incident_id_opens_form_and_back_restores_filtered_list(databases):
    app = signin('employee')
    assert not app.text_area
    assert not any(b.label == 'Save changes' for b in app.button)
    next(s for s in app.selectbox if s.label == 'Status filter').set_value('Open').run()
    incident_id = next(b.label for b in app.button if b.label.startswith('FI-'))
    next(b for b in app.button if b.label == incident_id).click().run()
    assert not app.exception and not app.error
    assert any(t.value == incident_id for t in app.title)
    assert next(t for t in app.text_input if t.label == 'Incident ID').value == incident_id
    assert next(t for t in app.text_input if t.label == 'Incident ID').disabled
    assert any(b.label == 'Save changes' for b in app.button)
    assert not any(s.label == 'Status filter' for s in app.selectbox)
    next(b for b in app.button if b.label == '← Back to incidents').click().run()
    assert not app.exception and not app.error
    assert not app.text_area
    assert next(s for s in app.selectbox if s.label == 'Status filter').value == 'Open'
    assert any(b.label == incident_id for b in app.button)


def test_admin_can_create_account_through_form(databases):
    from uuid import uuid4
    admin = signin('admin')
    next(t for t in admin.text_input if t.label == 'First name').set_value('New')
    next(t for t in admin.text_input if t.label == 'Last name').set_value('Demo')
    next(t for t in admin.text_input if t.label == 'Email address').set_value(f'{uuid4()}@example.com')
    next(t for t in admin.text_input if t.label.startswith('Initial password')).set_value('CreatedThroughUI!')
    next(b for b in admin.button if b.label == 'Save account').click().run()
    assert not admin.exception and not admin.error and admin.success
