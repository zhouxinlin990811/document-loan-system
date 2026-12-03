"""Prepare a localhost-only PostgreSQL demo without a Windows service."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import db

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'local-runtime'
WORK.mkdir(parents=True, exist_ok=True)
CONFIG = ROOT / '.runtime.json'


def run(args):
    # Use a file instead of PIPE: postgres can inherit Windows pipe handles,
    # keeping communicate() blocked even after pg_ctl itself has exited.
    with (WORK / 'postgres-setup.log').open('ab') as log:
        return subprocess.run([str(arg) for arg in args], check=True, stdin=subprocess.DEVNULL,
                              stdout=log, stderr=log,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)


def main():
    candidates = sorted(Path('C:/Program Files/PostgreSQL').glob('*/bin'), reverse=True)
    fallback = str(candidates[0]) if candidates else str(ROOT / 'tools' / 'pgsql' / 'bin')
    tools = Path(os.environ.get('PG_BIN', fallback))
    data = WORK / 'postgres-python-data'
    if not (tools / 'pg_ctl.exe').exists():
        raise SystemExit('Set PG_BIN to the bin directory of your PostgreSQL installation.')
    if CONFIG.exists():
        config = json.loads(CONFIG.read_text(encoding='utf-8'))
    else:
        if (data / 'PG_VERSION').exists():
            raise SystemExit('Existing cluster found without local configuration; preserve it and restore .runtime.json.')
        password = secrets.token_urlsafe(32)
        config = {
            'SECRET_KEY': secrets.token_urlsafe(48),
            'APP_USERS': {'demo': 'SchoolDemo-2026!'},
            'DATABASE_URL': make_conninfo(host='127.0.0.1', port=54329, dbname='document_loan',
                                           user='loan_app', password=secrets.token_urlsafe(32)),
            'TEST_DATABASE_URL': make_conninfo(host='127.0.0.1', port=54329, dbname='document_loan_test',
                                                user='loan_app', password=''),
            'ADMIN_DSN': make_conninfo(host='127.0.0.1', port=54329, dbname='postgres', user='loan_admin', password=password),
            'PORT': 8090, 'BIND_ADDRESS': '127.0.0.1', 'PG_BIN': str(tools),
        }
        from psycopg.conninfo import conninfo_to_dict
        app_password = conninfo_to_dict(config['DATABASE_URL'])['password']
        config['TEST_DATABASE_URL'] = make_conninfo(config['TEST_DATABASE_URL'], password=app_password)
        CONFIG.write_text(json.dumps(config, indent=2), encoding='utf-8')
    if not (data / 'PG_VERSION').exists():
        from psycopg.conninfo import conninfo_to_dict
        pwfile = WORK / 'postgres-init-password.txt'
        pwfile.write_text(conninfo_to_dict(config['ADMIN_DSN'])['password'], encoding='utf-8')
        try:
            run([tools / 'initdb.exe', '-D', data, '-U', 'loan_admin', '--encoding=UTF8',
                 '--locale=C', '--auth=scram-sha-256', '--pwfile', pwfile])
        finally:
            pwfile.unlink(missing_ok=True)
    try:
        with psycopg.connect(config['ADMIN_DSN'], connect_timeout=3):
            running = True
    except psycopg.OperationalError:
        running = False
    if not running:
        run([tools / 'pg_ctl.exe', '-D', data, '-l', WORK / 'postgres-python.log',
             '-o', '-h 127.0.0.1 -p 54329', '-w', 'start'])
    from psycopg.conninfo import conninfo_to_dict
    app_password = conninfo_to_dict(config['DATABASE_URL'])['password']
    with psycopg.connect(config['ADMIN_DSN'], autocommit=True) as connection:
        if not connection.execute("SELECT 1 FROM pg_roles WHERE rolname='loan_app'").fetchone():
            connection.execute(sql.SQL('CREATE ROLE loan_app LOGIN PASSWORD {}').format(sql.Literal(app_password)))
        for name in ('document_loan', 'document_loan_test'):
            if not connection.execute('SELECT 1 FROM pg_database WHERE datname=%s', (name,)).fetchone():
                connection.execute(sql.SQL('CREATE DATABASE {} OWNER loan_app').format(sql.Identifier(name)))
    db.init_db(config['DATABASE_URL'])
    db.init_db(config['TEST_DATABASE_URL'])
    print('PostgreSQL ready (127.0.0.1:54329). Application role has no superuser permissions.')
    print('Start: .venv\\Scripts\\python.exe app.py')
    print('Demo: http://127.0.0.1:8090  /  demo  /  SchoolDemo-2026!')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        # Do not print credentials or full command lines.
        print('PostgreSQL setup command failed:', Path(error.cmd[0]).name, file=sys.stderr)
        print('See local-runtime/postgres-setup.log for details.', file=sys.stderr)
        raise SystemExit(1)
