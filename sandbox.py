"""Private sample data for every visitor to the public demo, with no database server.

Vercel runs many copies of the app, and none of them share a disk. So nothing about a
visitor is kept on the server:

  1. Every copy can build exactly the same sample data from a start time.
  2. The visitor's own changes, as a list of changed rows, travel in a signed cookie.
  3. Each request gets an in-memory database: the sample data plus those changes.

Any copy of the app can answer any request, and one visitor never sees another's edits.
"""
import hashlib
import os
import secrets
import sqlite3
import time
from datetime import datetime, timezone

from flask import current_app, g, jsonify, make_response, request
from itsdangerous import BadData, URLSafeSerializer

COOKIE, PIECE, MOST_PIECES = 'sandbox', 3800, 3
STEP, LIFETIME = 1800, 24 * 3600
RELEASE = os.environ.get('VERCEL_DEPLOYMENT_ID', 'local')  # a new release starts everyone afresh


def init_sandbox(app, build, settle=lambda: None):
    """build(path, when) writes the sample data to a file. settle() ends any open transaction."""
    app.extensions['sandbox'] = build, settle
    app.after_request(save)
    app.teardown_request(close)


def connect():
    """A connection to this visitor's data. It lasts for one request."""
    if 'sandbox' not in g:
        g.sandbox = open_copy()
    return sqlite3.connect(g.sandbox['uri'], uri=True, check_same_thread=False)


def fingerprint():
    """Changes whenever the visitor's data does, so it works as a cache key."""
    return hashlib.sha256(read_cookie().encode()).hexdigest()


def signer():
    return URLSafeSerializer(current_app.secret_key, salt='sandbox')


def read_cookie():
    return ''.join(request.cookies.get(f'{COOKIE}{n}', '') for n in range(MOST_PIECES))


def open_copy():
    try:
        release, start, changes = signer().loads(read_cookie())
        known = release == RELEASE and 0 <= time.time() - start < LIFETIME
    except (BadData, ValueError, TypeError):
        known = False
    if not known:
        start, changes = int(time.time() // STEP * STEP), {}

    sample = sample_file(start)
    uri = f'file:{secrets.token_hex(8)}?mode=memory&cache=shared'
    keep = sqlite3.connect(uri, uri=True, check_same_thread=False)  # the data lives while this is open
    source = sqlite3.connect(sample)
    source.backup(keep)
    source.close()
    keep.execute('ATTACH ? AS sample', (sample,))
    apply(keep, changes)
    return dict(uri=uri, keep=keep, start=start, known=known)


def sample_file(start):
    folder = current_app.config['SANDBOX_DIR']
    path = os.path.join(folder, f'sample-{start}.db')
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        for old in os.scandir(folder):
            try:
                if time.time() - old.stat().st_mtime > LIFETIME:
                    os.remove(old.path)
            except FileNotFoundError:
                pass  # another request tidied it first
        # Built under another name first, so nobody ever reads a half-filled file.
        draft = f'{path}.{secrets.token_hex(4)}'
        build, _ = current_app.extensions['sandbox']
        build(draft, datetime.fromtimestamp(start, timezone.utc).replace(tzinfo=None))
        os.replace(draft, path)
    return path


def columns(db, table):
    return [c[1] for c in db.execute(f'PRAGMA main.table_info("{table}")')]


def changed_rows(db):
    """{table: [deleted ids, {id: {column number: value}}, {id: whole new row}]}"""
    changes = {}
    for (table,) in db.execute("SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
        gone = [r[0] for r in db.execute(f'SELECT rowid FROM sample."{table}" EXCEPT SELECT rowid FROM main."{table}"')]
        edited, added = {}, {}
        for rowid, *row in db.execute(f'SELECT rowid, * FROM main."{table}" EXCEPT SELECT rowid, * FROM sample."{table}"').fetchall():
            before = db.execute(f'SELECT * FROM sample."{table}" WHERE rowid = ?', (rowid,)).fetchone()
            if before:
                edited[rowid] = {n: new for n, (old, new) in enumerate(zip(before, row)) if old != new}
            else:
                added[rowid] = row
        if gone or edited or added:
            changes[table] = [gone, edited, added]
    return changes


def apply(db, changes):
    for table, (gone, edited, added) in changes.items():
        names = columns(db, table)
        db.executemany(f'DELETE FROM main."{table}" WHERE rowid = ?', [(i,) for i in gone])
        for rowid, cells in edited.items():
            fields = ', '.join(f'"{names[int(n)]}" = ?' for n in cells)
            db.execute(f'UPDATE main."{table}" SET {fields} WHERE rowid = ?', (*cells.values(), int(rowid)))
        for row in added.values():
            db.execute(f'INSERT INTO main."{table}" VALUES ({", ".join("?" * len(row))})', row)
    db.commit()


def save(response):
    # Some changes come from plain links (book, cancel, delete), and those always end in a redirect.
    changed = request.method not in ('GET', 'HEAD') or response.status_code in (302, 303)
    if 'sandbox' in g and (changed or not g.sandbox['known']):
        current_app.extensions['sandbox'][1]()
        value = signer().dumps([RELEASE, g.sandbox['start'], changed_rows(g.sandbox['keep'])])
        if len(value) > PIECE * MOST_PIECES:
            text = 'This demo copy was full, so it has been reset. Please go back and sign in again.'
            response, value = make_response(jsonify(msg=text) if request.path.startswith('/api/') else text, 413), ''
        write_cookie(response, value)
    return response


def write_cookie(response, value):
    for n in range(MOST_PIECES):
        piece, name = value[n * PIECE:(n + 1) * PIECE], f'{COOKIE}{n}'
        if piece:
            response.set_cookie(name, piece, max_age=LIFETIME, httponly=True, samesite='Lax', secure=current_app.config['SESSION_COOKIE_SECURE'])
        elif name in request.cookies:
            response.delete_cookie(name)


def close(error=None):
    box = g.pop('sandbox', None)
    if box:
        box['keep'].close()
