"""Streamlit entry point. Run with: streamlit run app.py"""
from datetime import datetime, timezone
from uuid import UUID

import pandas as pd
import psycopg
import streamlit as st

from incident_platform import service as svc
from incident_platform.config import COUNTRIES, CATEGORIES, PRIORITIES, ROLES, STATUSES

st.set_page_config(page_title='Incident Desk', page_icon='🔷', layout='wide')
st.markdown('''<style>
    .block-container {padding-top:2rem; max-width:1400px;}
    [data-testid="stMetric"] {background:white; border:1px solid #e1e7f0;
        border-radius:12px; padding:16px;}
    h1 {letter-spacing:-.04em;} h3 {letter-spacing:-.02em;}
    [data-testid="stSidebar"] {border-right:1px solid #e1e7f0;}
    .stButton button {border-radius:8px;}
    .st-key-incident-list {background:white; border:1px solid #e1e7f0;
        border-radius:8px; padding:8px 16px;}
    .st-key-incident-list [data-testid="stVerticalBlock"] {gap:0;}
    [class*="st-key-incident-row-"] {border-top:1px solid #e1e7f0; padding:6px 0;}
    .st-key-incident-list [data-testid="stMarkdownContainer"] p {font-size:14px;}
    .st-key-incident-list button {font-size:14px; font-weight:600; color:#2563eb;}
    </style>''', unsafe_allow_html=True)


def flash(message):
    st.session_state['flash'] = message
    st.rerun()


def short_id(row):
    return f"{row['office_country']}-{str(row['incident_id'])[:8].upper()}"


def login():
    left, right = st.columns([1, 1], gap='large')
    with left:
        st.caption('IT SERVICES / INCIDENT MANAGEMENT')
        st.title('A clearer path\nto getting help.')
        st.write('Report an IT issue, follow its progress, and keep your team moving.')
        st.info('One service desk. Local support in Finland, Sweden and Germany.')
        st.markdown('**For employees**  ·  Track your incidents and read support updates.\n\n'
                    '**For support**  ·  Take ownership and keep a clear history.\n\n'
                    '**For global IT**  ·  Compare workloads across countries.')
    with right:
        with st.container(border=True):
            st.subheader('Welcome to Incident Desk')
            st.caption('Sign in with your account’s home country. Your office and role come from your profile.')
            with st.form('login'):
                country = st.selectbox('Account home country', list(COUNTRIES), format_func=COUNTRIES.get)
                email = st.text_input('Email', placeholder='employee.fi@example.com')
                password = st.text_input('Password', type='password')
                submitted = st.form_submit_button('Sign in', type='primary', use_container_width=True)
            if submitted:
                session = svc.authenticate(country, email, password)
                if session:
                    st.session_state['session'] = session
                    st.rerun()
                st.error('Sign-in failed. Check your country, email and password.')
        with st.expander('Fictional demo accounts'):
            st.write('Password for all seeded accounts: `DemoSupport!2026`')
            st.code('employee.fi@example.com\nsupport.fi@example.com\nglobal.fi@example.com\nadmin.fi@example.com')
            st.caption('Use .se or .de in place of .fi for the other countries. A second employee and support agent use employee2 and support2.')


def create(session, user):
    st.title('New incident')
    st.write(f"Your incident will go to the {COUNTRIES[user['current_country']]} support team.")
    with st.form('new_incident', clear_on_submit=True):
        title = st.text_input('Subject', max_chars=160, placeholder='A short summary of the problem')
        a, b = st.columns(2)
        category = a.selectbox('Category', CATEGORIES)
        priority = b.selectbox('Priority', PRIORITIES, index=1)
        description = st.text_area('Description', height=180, max_chars=10000,
                                   placeholder='What happened, and how does it affect your work?')
        st.caption('Include the details support needs. Avoid passwords and unnecessary personal information.')
        submitted = st.form_submit_button('Create incident', type='primary')
    if submitted:
        country, incident_id = svc.create_incident(session, title, description, category, priority)
        flash(f'Incident {country}-{str(incident_id)[:8].upper()} created. You can follow it under My incidents.')


def editor(session, country, row, user):
    key = f"edit/{country}/{row['incident_id']}"
    if st.button('Reload latest incident', key='reload_' + key):
        st.session_state.pop(key, None)
        # Clear form values so an explicit reload shows the newest state.
        for field in list(st.session_state):
            if field.startswith(key + '/'):
                del st.session_state[field]
        st.rerun()
    if key not in st.session_state:
        st.session_state[key] = row.copy()
    snapshot = st.session_state[key]
    # The snapshot remains pinned while widgets rerun. Reading a new version on
    # each rerun would silently defeat optimistic conflict detection.
    with st.form(key + '/form'):
        changes = {}
        a, b = st.columns([1, 3])
        a.text_input('Incident ID', short_id(snapshot), disabled=True)
        b.text_input('Subject', snapshot['title'], disabled=True)
        a, b = st.columns(2)
        a.text_input('Reporter', snapshot['reporter'], disabled=True)
        b.text_input('Office', snapshot['office_name'], disabled=True)
        if user['role'] == 'Employee':
            a, b, c = st.columns(3)
            a.text_input('Status', snapshot['status'], disabled=True)
            b.text_input('Priority', snapshot['priority'], disabled=True)
            c.text_input('Assigned to', snapshot['assignee'] or 'Unassigned', disabled=True)
            changes['category'] = st.selectbox('Category', CATEGORIES,
                index=CATEGORIES.index(snapshot['category']), key=key + '/category')
            changes['description'] = st.text_area('Description', value=snapshot['description'],
                max_chars=10000, key=key + '/description')
            if snapshot['resolution']:
                st.text_area('Resolution', snapshot['resolution'], disabled=True)
        else:
            agents = svc.technicians(session, country)
            names = {None: 'Unassigned', **{a['user_id']: a['first_name'] + ' ' + a['last_name'] for a in agents}}
            ids = list(names)
            changes['assignee_id'] = st.selectbox('Assigned to', ids, format_func=names.get,
                index=ids.index(snapshot['assignee_id']) if snapshot['assignee_id'] in ids else 0,
                key=key + '/assignee')
            a, b = st.columns(2)
            changes['status'] = a.selectbox('Status', STATUSES, index=STATUSES.index(snapshot['status']), key=key + '/status')
            changes['priority'] = b.selectbox('Priority', PRIORITIES, index=PRIORITIES.index(snapshot['priority']), key=key + '/priority')
            st.text_input('Category', snapshot['category'], disabled=True)
            st.text_area('Description', snapshot['description'], disabled=True)
            changes['comment'] = st.text_area('Progress note', max_chars=10000, key=key + '/comment')
            changes['resolution'] = st.text_area('Resolution', value=snapshot['resolution'], max_chars=10000, key=key + '/resolution')
        st.caption(f"Created {snapshot['created_at']:%Y-%m-%d %H:%M UTC} · Updated {snapshot['updated_at']:%Y-%m-%d %H:%M UTC} · Version {snapshot['record_version']}")
        saved = st.form_submit_button('Save changes', type='primary')
    if saved:
        svc.update_incident(session, country, snapshot['incident_id'], snapshot['record_version'], **changes)
        st.session_state.pop(key, None)
        for field in list(st.session_state):
            if field.startswith(key + '/'):
                del st.session_state[field]
        flash('Changes saved and added to the incident history.')


def detail(session, country, incident_id, user):
    row, history = svc.get_incident(session, country, incident_id)
    st.title(short_id(row))
    st.subheader(row['title'])
    if user['role'] == 'Local IT' and row['status'] == 'Open' and not row['assignee_id']:
        if st.button('Claim incident', type='primary'):
            svc.claim_incident(session, country, incident_id, row['record_version'])
            st.session_state.pop(f"edit/{country}/{incident_id}", None)
            flash('Incident assigned to you and marked In Progress.')
    edit_tab, history_tab = st.tabs(['Incident details', 'Activity history'])
    with edit_tab:
        editor(session, country, row, user)
    with history_tab:
        for event in reversed(history):
            with st.container(border=True):
                st.markdown(f"**{event['action']}** · {event['actor']}")
                st.caption(f"{event['changed_at']:%Y-%m-%d %H:%M:%S UTC} · {event['old_status'] or '—'} → {event['new_status']}")
                if event['comment']:
                    st.write(event['comment'])
                for field, change in event['changes'].items():
                    st.text(f"{field}: {change['old']} → {change['new']}")


def queue(session, user):
    support = user['role'] == 'Local IT'
    opened = st.session_state.get('open_incident')
    if opened:
        if st.button('← Back to incidents'):
            st.session_state.pop('open_incident', None)
            st.rerun()
        detail(session, opened[0], opened[1], user)
        return
    st.title('Support queue' if support else 'My incidents')
    st.caption('Click an incident ID to open its form.')
    filters = st.session_state.get('incident_filters', {'country':user['current_country'], 'status':'All', 'priority':'All'})
    a, b, c = st.columns(3)
    if support:
        country = user['current_country']
        a.text_input('Country', COUNTRIES[country], disabled=True)
    else:
        country = a.selectbox('Incident country', list(COUNTRIES),
            index=list(COUNTRIES).index(filters['country']), format_func=COUNTRIES.get,
            help='Earlier incidents stay in their original country after an office move.')
    status = b.selectbox('Status filter', ['All', *STATUSES], index=['All', *STATUSES].index(filters['status']))
    priority = c.selectbox('Priority filter', ['All', *PRIORITIES], index=['All', *PRIORITIES].index(filters['priority']))
    st.session_state['incident_filters'] = {'country':country, 'status':status, 'priority':priority}
    rows = svc.list_incidents(session, country, None if status == 'All' else status,
                              None if priority == 'All' else priority)
    st.caption(f"{len(rows)} incidents")
    if not rows:
        st.info('No incidents match this view.')
        return
    widths = [1.2, 3, 1.2, .9, 1.4, 1.4]
    with st.container(key='incident-list'):
        columns = st.columns(widths, vertical_alignment='center')
        for column, label in zip(columns, ['Incident ID', 'Subject', 'Status', 'Priority', 'Assigned to', 'Updated (UTC)']):
            column.markdown(f'**{label}**')
        for row in rows:
            with st.container(key='incident-row-' + str(row['incident_id'])):
                columns = st.columns(widths, vertical_alignment='center')
                if columns[0].button(short_id(row), key='open/' + str(row['incident_id']), type='tertiary'):
                    # A fresh navigation opens the latest saved record. A draft
                    # remains pinned only while that form stays open.
                    edit_key = f"edit/{country}/{row['incident_id']}"
                    for key in list(st.session_state):
                        if key == edit_key or key.startswith(edit_key + '/'):
                            del st.session_state[key]
                    st.session_state['open_incident'] = (country, row['incident_id'])
                    st.rerun()
                for column, value in zip(columns[1:], [row['title'], row['status'], row['priority'],
                        row['assignee'] or 'Unassigned', row['updated_at'].strftime('%Y-%m-%d %H:%M')]):
                    column.write(value)


@st.fragment(run_every='60s')
def analytics(session):
    st.title('Global overview')
    st.caption('Country workloads and recurring issues · Aggregated from the reporting copy')
    if st.button('Refresh reporting view'):
        with st.spinner('Synchronising reporting data…'):
            results = svc.refresh_reporting(session)
        failed = [COUNTRIES[country] for country, ok in results.items() if not ok]
        if failed:
            st.warning('Reporting could not refresh for: ' + ', '.join(failed) + '. Try again shortly.')
        else:
            st.success('Reporting updated from all three countries.')
    rows, states = svc.reporting(session)
    now = datetime.now(timezone.utc)
    by_country = {r['office_country']: r for r in states}
    for country in COUNTRIES:
        state = by_country.get(country)
        last = state['last_success'] if state else None
        stale = not last or (now - last).total_seconds() > 300
        message = f"{COUNTRIES[country]} · Last successful sync: {last:%Y-%m-%d %H:%M:%S UTC}" if last else f'{COUNTRIES[country]} · Not synchronised yet'
        if stale or (state and state['error']):
            st.warning(message + ' · Data may be incomplete or stale.')
        else:
            st.caption(message)
    if not rows:
        st.info('No reporting records yet. The worker synchronises automatically every 60 seconds.')
        return
    frame = pd.DataFrame(rows)
    country_filter = st.multiselect('Countries', list(COUNTRIES), default=list(COUNTRIES), format_func=COUNTRIES.get)
    frame = frame[frame.office_country.isin(country_filter)]
    a, b, c = st.columns(3)
    a.metric('Total incidents', len(frame))
    b.metric('Active workload', int(frame.status.isin(['Open','In Progress']).sum()))
    c.metric('Resolved or closed', int(frame.status.isin(['Resolved','Closed']).sum()))
    if frame.empty:
        return
    a, b = st.columns(2)
    with a:
        st.subheader('Workload by country')
        st.bar_chart(pd.crosstab(frame.office_country, frame.status), color=['#93c5fd','#2563eb','#22c55e','#64748b'][:frame.status.nunique()])
    with b:
        st.subheader('Recurring categories')
        st.bar_chart(frame.groupby('category').size().rename('Incidents'), color='#2563eb')
    st.subheader('Country summary')
    summary = frame.groupby(['office_country','status']).size().unstack(fill_value=0)
    st.dataframe(summary, use_container_width=True)
    st.download_button('Download reporting data', frame.to_csv(index=False).encode(),
                       'incident-report.csv', 'text/csv')


def administration(session):
    st.title('Administration')
    st.caption('Manage accounts and offices. Changes are recorded in the administrative audit log.')
    home = st.selectbox('Account home country / database', list(COUNTRIES), format_func=COUNTRIES.get)
    accounts_tab, offices_tab, audit_tab = st.tabs(['User accounts', 'Office details', 'Audit log'])
    with accounts_tab:
        users = svc.admin_users(session, home)
        st.dataframe(pd.DataFrame(users), hide_index=True, use_container_width=True)
        options = ['New account', *[str(u['user_id']) for u in users]]
        names = {str(u['user_id']): u['email'] for u in users}
        selected = st.selectbox('Account to maintain', options, format_func=lambda k: names.get(k,k))
        existing = next((u for u in users if str(u['user_id']) == selected), None)
        data = existing or {'first_name':'','last_name':'','email':'','role':'Employee','current_country':home,'active':True}
        # Version is pinned to the form, just like incident drafts.
        key = 'admin/' + home + '/' + selected
        if st.button('Reload account', key=key + '/reload'):
            for k in list(st.session_state):
                if k.startswith(key):
                    del st.session_state[k]
            st.rerun()
        if key not in st.session_state:
            st.session_state[key] = data.copy()
        data = st.session_state[key]
        with st.form(key + '/form'):
            a, b = st.columns(2)
            first = a.text_input('First name', data['first_name'], key=key+'/first')
            last = b.text_input('Last name', data['last_name'], key=key+'/last')
            email = st.text_input('Email address', data['email'], key=key+'/email')
            role = st.selectbox('Role', ROLES, index=ROLES.index(data['role']), key=key+'/role')
            country = st.selectbox('Current office country', list(COUNTRIES),
                index=list(COUNTRIES).index(data['current_country']), format_func=COUNTRIES.get, key=key+'/country')
            active = st.checkbox('Account active', data['active'], key=key+'/active')
            password = st.text_input('Initial password (minimum 10 characters)', type='password', key=key+'/password') if not existing else None
            saved = st.form_submit_button('Save account', type='primary')
        if saved:
            svc.save_user(session, home, {'first_name':first,'last_name':last,'email':email,'role':role,
                'current_country':country,'active':active}, UUID(selected) if existing else None,
                data.get('record_version'), password)
            for k in list(st.session_state):
                if k.startswith(key):
                    del st.session_state[k]
            flash('Account saved. The home country used for sign-in stays the same after an office move.')
    with offices_tab:
        for office in svc.offices(session, home):
            with st.form('office/' + str(office['office_id'])):
                name = st.text_input('Office name', office['office_name'])
                address = st.text_input('Office address', office['address'])
                if st.form_submit_button('Save office'):
                    svc.save_office(session, home, office['office_id'], name, address)
                    flash('Office details saved.')
    with audit_tab:
        st.dataframe(pd.DataFrame(svc.audit_log(session, home)), hide_index=True, use_container_width=True)


def main():
    session = st.session_state.get('session')
    if not session:
        login()
        return
    user = svc.actor(session)
    with st.sidebar:
        st.title('🔷 Incident Desk')
        st.caption('LOCAL SUPPORT. GLOBAL VISIBILITY.')
        st.divider()
        st.write(user['first_name'] + ' ' + user['last_name'])
        st.caption(f"{user['role']} · {COUNTRIES[user['current_country']]}")
        pages = {'Employee':['My incidents','New incident'], 'Local IT':['Support queue'],
                 'Global IT':['Global overview'], 'Administrator':['Administration']}[user['role']]
        page = st.radio('Workspace', pages, on_change=lambda: st.session_state.pop('open_incident', None))
        st.divider()
        if st.button('Sign out', use_container_width=True):
            st.session_state.clear()
            st.rerun()
        st.caption('Course prototype · Fictional demonstration data')
    if 'flash' in st.session_state:
        st.success(st.session_state.pop('flash'))
    if page == 'New incident':
        create(session, user)
    elif page in ('My incidents','Support queue'):
        queue(session, user)
    elif page == 'Global overview':
        analytics(session)
    else:
        administration(session)


try:
    main()
except svc.Conflict as exc:
    st.error(str(exc))
    st.info('Your draft has been kept. Use “Reload latest incident” or “Reload account” to fetch the new version.')
except (svc.AccessDenied, ValueError) as exc:
    st.error(str(exc))
except psycopg.errors.UniqueViolation:
    st.error('This email is already used by an account in that country.')
except (psycopg.errors.DeadlockDetected, psycopg.errors.LockNotAvailable):
    st.error('Another transaction blocked this operation. No changes were saved. Reload and retry.')
except psycopg.Error:
    st.error('A required database is unavailable, or the operation could not be saved. No partial changes were committed. Please retry.')
