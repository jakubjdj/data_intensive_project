"""Authorised operations. UI roles are never trusted as access checks."""
from dataclasses import dataclass
from uuid import UUID, uuid4

from psycopg import OperationalError
from psycopg.types.json import Jsonb

from .config import COUNTRIES, CATEGORIES, PRIORITIES, ROLES, STATUSES
from .db import connect
from .security import hash_password, verify_password


class AccessDenied(ValueError):
    """The session, role, country or incident ownership forbids an operation."""
    pass


class Conflict(ValueError):
    """The stored version or claim state no longer matches the caller's draft."""
    pass


@dataclass(frozen=True)
class Session:
    """Account identity; permissions are reloaded from home_country on each call."""
    home_country: str
    user_id: UUID


def authenticate(country, email, password):
    """Return a Session for valid active home-country credentials, else None.

    country is FI, SE or DE; email matching ignores case and surrounding space.
    Invalid country codes raise ValueError; database failures propagate.
    """
    with connect(country) as conn:
        user = conn.execute("SELECT * FROM users WHERE lower(email)=lower(%s) AND home_country=%s",
                            (email.strip(), country)).fetchone()
    if not user or not user['active'] or not verify_password(password, user['password_hash']):
        return None
    return Session(country, user['user_id'])


def actor(session, roles=ROLES):
    """Return the canonical user dict for a Session and allowed role names.

    Raise AccessDenied for an invalid session, missing/inactive account or role.
    Re-reading the home account makes permission changes affect existing sessions.
    """
    if not isinstance(session, Session):
        raise AccessDenied("Please sign in.")
    with connect(session.home_country) as conn:
        user = conn.execute("SELECT * FROM users WHERE user_id=%s AND home_country=%s",
                            (session.user_id, session.home_country)).fetchone()
    if not user or not user['active'] or user['role'] not in roles:
        raise AccessDenied("Your account cannot perform this operation.")
    return user


def _choice(value, values, label):
    """Return value if present in values; otherwise raise a labelled ValueError."""
    if value not in values:
        raise ValueError(f"Invalid {label}.")
    return value


def _text(value, label, limit, required=True):
    """Return stripped text within limit; reject invalid/required-empty input."""
    if not isinstance(value, str) or len(value.strip()) > limit or (required and not value.strip()):
        raise ValueError(f"{label} must contain {'1' if required else '0'}–{limit} characters.")
    return value.strip()


def _mirror(conn, user, country):
    """Ensure a local user reference in conn's transaction; return its office UUID."""
    # Immutable UUID references remain valid after an office move. Only the home
    # database authenticates this account; other countries keep FK-only mirrors.
    office = conn.execute("SELECT office_id FROM offices WHERE office_country=%s", (country,)).fetchone()
    conn.execute("""INSERT INTO users
        (user_id,office_id,home_country,current_country,first_name,last_name,email,password_hash,role,active)
        VALUES (%s,%s,%s,%s,%s,%s,%s,'!',%s,%s)
        ON CONFLICT (user_id) DO UPDATE SET
        first_name=EXCLUDED.first_name,last_name=EXCLUDED.last_name,email=EXCLUDED.email,
        current_country=EXCLUDED.current_country,role=EXCLUDED.role,active=EXCLUDED.active
        WHERE users.home_country <> %s""",
        (user['user_id'], office['office_id'], user['home_country'], user['current_country'],
         user['first_name'], user['last_name'], user['email'], user['role'], user['active'], country))
    return office['office_id']


def create_incident(session, title, description, category, priority="Normal"):
    """Create an employee incident and history atomically; return (country, UUID).

    Route to the employee's current country. Require a title (1-160 characters),
    description (1-10000), and configured category/priority. The initial status is
    Open and version is 0. Raise AccessDenied or ValueError for invalid requests.
    """
    user = actor(session, ("Employee",))
    title = _text(title, "Title", 160)
    description = _text(description, "Description", 10000)
    _choice(category, CATEGORIES, "category")
    _choice(priority, PRIORITIES, "priority")
    country = user['current_country']
    incident_id = uuid4()
    with connect(country) as conn:
        office_id = _mirror(conn, user, country)
        conn.execute("""INSERT INTO incidents
            (incident_id,office_id,reporter_id,title,description,category,priority)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (incident_id, office_id, user['user_id'], title, description, category, priority))
        conn.execute("""INSERT INTO history(history_id,incident_id,user_id,action,new_status)
            VALUES (%s,%s,%s,'Created','Open')""", (uuid4(), incident_id, user['user_id']))
    return country, incident_id


INCIDENT_SELECT = """SELECT i.*, o.office_country, o.office_name,
    r.first_name || ' ' || r.last_name AS reporter,
    a.first_name || ' ' || a.last_name AS assignee
    FROM incidents i JOIN offices o USING(office_id)
    JOIN users r ON r.user_id=i.reporter_id LEFT JOIN users a ON a.user_id=i.assignee_id"""


def _scope(user, country):
    """Validate country and reject Local IT access outside its current country."""
    _choice(country, COUNTRIES, "country")
    if user['role'] == 'Local IT' and user['current_country'] != country:
        raise AccessDenied("Support access is limited to your current country.")


def list_incidents(session, country, status=None, priority=None):
    """Return visible incident dicts, newest update first, with optional filters.

    Employees see their own records in the requested country; Local IT sees its
    current country's queue. Filters use configured status/priority values.
    Raise AccessDenied for forbidden access or ValueError for invalid filters.
    """
    user = actor(session, ("Employee", "Local IT"))
    _scope(user, country)
    clauses, args = ["TRUE"], []
    if user['role'] == 'Employee':
        clauses.append("i.reporter_id=%s")
        args.append(user['user_id'])
    if status:
        clauses.append("i.status=%s")
        args.append(_choice(status, STATUSES, 'status'))
    if priority:
        clauses.append("i.priority=%s")
        args.append(_choice(priority, PRIORITIES, 'priority'))
    with connect(country) as conn:
        return conn.execute(INCIDENT_SELECT + " WHERE " + " AND ".join(clauses) +
                            " ORDER BY i.updated_at DESC", args).fetchall()


def _read(conn, user, incident_id):
    """Return an incident dict; raise AccessDenied if missing or not owned."""
    row = conn.execute(INCIDENT_SELECT + " WHERE i.incident_id=%s", (incident_id,)).fetchone()
    if not row or (user['role'] == 'Employee' and row['reporter_id'] != user['user_id']):
        raise AccessDenied("Incident not available to this account.")
    return row


def get_incident(session, country, incident_id):
    """Return (incident dict, chronological history list) for an incident UUID.

    Enforce employee ownership and Local IT country access; raise AccessDenied
    when the incident is missing or unavailable to the caller.
    """
    user = actor(session, ("Employee", "Local IT"))
    _scope(user, country)
    with connect(country) as conn:
        row = _read(conn, user, incident_id)
        history = conn.execute("""SELECT h.*, u.first_name || ' ' || u.last_name AS actor
            FROM history h JOIN users u ON u.user_id=h.user_id
            WHERE incident_id=%s ORDER BY changed_at,history_id""", (incident_id,)).fetchall()
    return row, history


def technicians(session, country):
    """Return active canonical Local IT identities assigned to country.

    Require Local IT access to that country. Unavailable foreign home databases
    are skipped; an unavailable database for country propagates its error.
    """
    user = actor(session, ("Local IT",))
    _scope(user, country)
    results = []
    # Canonical identities rather than potentially old mirror rows.
    for home in COUNTRIES:
        try:
            with connect(home) as conn:
                results.extend(conn.execute("""SELECT user_id,first_name,last_name,home_country
                    FROM users WHERE home_country=%s AND current_country=%s
                    AND role='Local IT' AND active ORDER BY first_name""", (home, country)).fetchall())
        except OperationalError:
            if home == country:
                raise
    return results


def update_incident(session, country, incident_id, expected_version, **changes):
    """Save allowed fields and history atomically; return the new integer version.

    expected_version is the version originally read by the caller. Employees may
    change description/category; Local IT may change priority, status, assignee_id,
    resolution and comment. comment becomes a history note. Resolved/Closed needs
    a nonempty resolution; assignees must be active technicians in this country.

    Raise Conflict for stale versions, AccessDenied for forbidden access/fields,
    or ValueError for invalid values. Database failures roll back both writes.
    """
    user = actor(session, ("Employee", "Local IT"))
    _scope(user, country)
    allowed = {'description', 'category'} if user['role'] == 'Employee' else {
        'priority', 'status', 'assignee_id', 'resolution', 'comment'}
    if not changes or set(changes) - allowed:
        raise AccessDenied("These incident fields cannot be changed by your account.")
    changes = dict(changes)
    for field, values in [('category', CATEGORIES), ('priority', PRIORITIES), ('status', STATUSES)]:
        if field in changes:
            _choice(changes[field], values, field)
    for field in ('description', 'resolution', 'comment'):
        if field in changes:
            changes[field] = _text(changes[field], field.title(), 10000, field == 'description')
    assignee = None
    if changes.get('assignee_id') is not None:
        for candidate in technicians(session, country):
            if str(candidate['user_id']) == str(changes['assignee_id']):
                assignee = actor(Session(candidate['home_country'], candidate['user_id']), ('Local IT',))
                break
        if not assignee:
            raise ValueError("Assign to an active support agent in this country.")
    comment = changes.pop('comment', '')
    with connect(country) as conn:
        previous = _read(conn, user, incident_id)
        if previous['record_version'] != expected_version:
            raise Conflict("This incident changed in another session. Reload before saving.")
        if changes.get('status', previous['status']) in ('Resolved', 'Closed') and not changes.get(
                'resolution', previous['resolution']).strip():
            raise ValueError("Record a resolution before resolving or closing an incident.")
        _mirror(conn, user, country)
        if assignee:
            _mirror(conn, assignee, country)
        # Names come exclusively from the allowlist above, values stay parameterised.
        assignments = [f"{field}=%s" for field in changes]
        assignments.extend(["record_version=record_version+1", "updated_at=clock_timestamp()"])
        updated = conn.execute("UPDATE incidents SET " + ','.join(assignments) +
            " WHERE incident_id=%s AND record_version=%s RETURNING record_version",
            (*changes.values(), incident_id, expected_version)).fetchone()
        if not updated:
            raise Conflict("This incident changed in another session. Reload before saving.")
        diff = {k: {'old': str(previous[k]), 'new': str(v)} for k, v in changes.items() if previous[k] != v}
        conn.execute("""INSERT INTO history
            (history_id,incident_id,user_id,action,old_status,new_status,comment,changes)
            VALUES (%s,%s,%s,'Updated',%s,%s,%s,%s)""", (uuid4(), incident_id, user['user_id'],
            previous['status'], changes.get('status', previous['status']), comment, Jsonb(diff)))
    return updated['record_version']


def claim_incident(session, country, incident_id, expected_version):
    """Assign an unassigned Open incident to Local IT; return its new version.

    Set status to In Progress and record history through update_incident.
    Raise Conflict if already claimed, no longer Open, or the version is stale.
    """
    user = actor(session, ('Local IT',))
    row, _ = get_incident(session, country, incident_id)
    if row['assignee_id'] or row['status'] != 'Open':
        raise Conflict("Only unassigned, open incidents can be claimed. Reload the queue.")
    return update_incident(session, country, incident_id, expected_version,
                           assignee_id=user['user_id'], status='In Progress', comment='Claimed incident.')


def refresh_reporting(session):
    """For Global IT, sync now and return {country: success_bool} for FI/SE/DE.

    A failed or already-running country transfer returns False. Raise AccessDenied
    for other roles. This copies reporting fields without editing source incidents.
    """
    actor(session, ('Global IT',))
    from .sync import sync_once
    return sync_once()


def reporting(session):
    """For Global IT, return (reporting row list, per-country sync-state list).

    Read only the reporting database; this call does not start synchronisation.
    Raise AccessDenied for other roles. Source titles/personal details are absent.
    """
    actor(session, ('Global IT',))
    with connect('GLOBAL') as conn:
        rows = conn.execute("SELECT * FROM reporting_incidents ORDER BY created_at DESC").fetchall()
        state = conn.execute("SELECT * FROM sync_state ORDER BY office_country").fetchall()
    return rows, state


def admin_users(session, country):
    """For administrators, list canonical accounts in country without hashes.

    Return user dicts ordered by email, excluding foreign identity mirrors.
    """
    actor(session, ('Administrator',))
    with connect(country) as conn:
        return conn.execute("""SELECT user_id,first_name,last_name,email,role,home_country,
            current_country,active,record_version FROM users WHERE home_country=%s
            ORDER BY email""", (country,)).fetchall()


def save_user(session, home, data, user_id=None, expected_version=None, password=None):
    """Create/update a home account with an audit entry; return its user UUID.

    Require an administrator Session and data containing exactly first_name,
    last_name, email, role, current_country and active. New accounts require an
    initial password of at least 10 characters. Updates require user_id and the
    originally read expected_version; password is ignored for existing accounts.

    home stays immutable when current_country changes. Raise Conflict for stale
    updates, ValueError for invalid input, or AccessDenied for a forbidden role.
    Duplicate email raises a database UniqueViolation. Account and audit commit
    together; administrators cannot disable or demote their own account.
    """
    admin = actor(session, ('Administrator',))
    _choice(home, COUNTRIES, 'home country')
    allowed = {'first_name', 'last_name', 'email', 'role', 'current_country', 'active'}
    if set(data) != allowed:
        raise ValueError("Provide the account details, role, office country and active flag.")
    data = dict(data)
    for field in ('first_name', 'last_name', 'email'):
        data[field] = _text(data[field], field, 254)
    data['email'] = data['email'].lower()
    if '@' not in data['email']:
        raise ValueError("Provide a valid email address.")
    _choice(data['role'], ROLES, 'role')
    _choice(data['current_country'], COUNTRIES, 'office country')
    if type(data['active']) is not bool:
        raise ValueError("Active must be a boolean.")
    if user_id == admin['user_id'] and (not data['active'] or data['role'] != 'Administrator'):
        raise ValueError("You cannot disable or demote your own administrator account.")
    with connect(home) as conn:
        if user_id:
            previous = conn.execute("SELECT * FROM users WHERE user_id=%s AND home_country=%s",
                                    (user_id, home)).fetchone()
            if not previous:
                raise ValueError("Account not found.")
            # Changing identity email after mirrors exist would create ambiguous
            # local references; mirrors use UUIDs and are refreshed on demand.
            result = conn.execute("""UPDATE users SET first_name=%s,last_name=%s,email=%s,
                role=%s,current_country=%s,active=%s,record_version=record_version+1
                WHERE user_id=%s AND record_version=%s RETURNING user_id""",
                (*[data[k] for k in ('first_name','last_name','email','role','current_country','active')],
                 user_id, expected_version)).fetchone()
            if not result:
                raise Conflict("Account changed. Reload before saving.")
        else:
            user_id = uuid4()
            hashed = hash_password(password or '')
            office = conn.execute("SELECT office_id FROM offices WHERE office_country=%s", (home,)).fetchone()
            conn.execute("""INSERT INTO users(user_id,office_id,home_country,current_country,
                first_name,last_name,email,role,active,password_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (user_id, office['office_id'], home, data['current_country'], data['first_name'],
                 data['last_name'], data['email'], data['role'], data['active'], hashed))
        conn.execute("""INSERT INTO admin_audit(audit_id,actor_id,action,entity_id,changes)
            VALUES (%s,%s,%s,%s,%s)""", (uuid4(), admin['user_id'], 'Updated user' if expected_version is not None
            else 'Created user', user_id, Jsonb(data)))
    return user_id


def offices(session, country):
    """For administrators, return office dicts from country ordered by name."""
    actor(session, ('Administrator',))
    with connect(country) as conn:
        return conn.execute("SELECT * FROM offices ORDER BY office_name").fetchall()


def save_office(session, country, office_id, name, address):
    """Update an office UUID's details and audit atomically; return None.

    Require administrator access, a 1-200 character name and an optional address
    up to 500 characters. Raise ValueError for invalid input or a missing office.
    """
    admin = actor(session, ('Administrator',))
    name, address = _text(name, 'Office name', 200), _text(address, 'Address', 500, False)
    with connect(country) as conn:
        if not conn.execute("UPDATE offices SET office_name=%s,address=%s WHERE office_id=%s RETURNING office_id",
                            (name, address, office_id)).fetchone():
            raise ValueError("Office not found.")
        conn.execute("""INSERT INTO admin_audit(audit_id,actor_id,action,entity_id,changes)
            VALUES (%s,%s,'Updated office',%s,%s)""", (uuid4(), admin['user_id'], office_id,
            Jsonb({'office_name': name, 'address': address})))


def audit_log(session, country):
    """For administrators, return up to 100 audit dicts, newest first."""
    actor(session, ('Administrator',))
    with connect(country) as conn:
        return conn.execute("SELECT * FROM admin_audit ORDER BY changed_at DESC LIMIT 100").fetchall()
