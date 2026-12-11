import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
import pytest
from psycopg.conninfo import conninfo_to_dict
from app import create_app
from commands import parse
import db


@pytest.fixture
def url():
    local = Path(__file__).with_name('.runtime.json')
    config = json.loads(local.read_text()) if local.exists() else {}
    value = os.environ.get('TEST_DATABASE_URL') or config.get('TEST_DATABASE_URL')
    if not value:
        pytest.fail('Set TEST_DATABASE_URL to a dedicated PostgreSQL database ending in _test.')
    if not conninfo_to_dict(value).get('dbname', '').endswith('_test'):
        pytest.fail('Refusing to clear a database without the _test suffix.')
    db.init_db(value)
    with db.connect(value) as connection:
        connection.execute('DELETE FROM loan')
        connection.execute('DELETE FROM student_lock')
    return value


@pytest.fixture
def app(url):
    return create_app({'TESTING': True, 'DATABASE_URL': url, 'SECRET_KEY': 'test-only-' * 5,
                       'APP_USERS': {'alice': 'Testing-password-123'}})


@pytest.fixture
def client(app):
    return app.test_client()


def login(client):
    page = client.get('/login')
    assert 'ログイン' in page.text
    with client.session_transaction() as state:
        token = state['csrf']
    response = client.post('/login', data={'username': 'alice', 'password': 'Testing-password-123', '_csrf': token})
    assert response.status_code == 302
    return client.get('/api/session').json['token']


def test_aliases():
    command = parse('００２５０７００１　 在留カード PASSPORT')
    assert command.student_id == '002507001'
    assert len(command.documents) == 2
    assert parse('2507001 パスポート 返却').returning


@pytest.mark.parametrize('raw', [None, '', '2507001', '2507001 passporrt', '2507001 passport 护照',
                                      '2507001 貸出 返却', 'ABC passport', '2' * 201])
def test_invalid_grammar(raw):
    with pytest.raises(ValueError):
        parse(raw)


def test_borrow_return_history(url):
    db.execute(url, '0000001 在留カード passport', 'alice')
    db.execute(url, '0000001 passport 返却', 'bob')
    assert len(db.loans(url, '0000001')) == 1
    assert next(r for r in db.loans(url, '0000001', False) if r['returnedAt'])['returnedBy'] == 'bob'
    db.execute(url, '0000001 返却', 'carol')
    assert db.loans(url, '0000001') == []
    db.execute(url, '0000001 passport', 'alice')
    assert len(db.loans(url, '0000001', False)) == 3


def test_document_filter_combines_with_student_and_status(client, url):
    login(client)
    db.execute(url, '0000001 在留カード passport', 'alice')
    db.execute(url, '0000001 passport 返却', 'alice')
    db.execute(url, '0000002 passport', 'alice')

    query = '/api/loans?student=0000001&document_type=PASSPORT'
    assert client.get(query).json == []
    history = client.get(query + '&active=false').json
    assert [(row['studentId'], row['documentType']) for row in history] == [('0000001', 'PASSPORT')]
    assert history[0]['returnedAt']
    assert client.get('/api/loans?document_type=unknown').status_code == 400


def test_atomic_rejection(url):
    db.execute(url, '2507001 passport', 'alice')
    with pytest.raises(db.Conflict):
        db.execute(url, '2507001 在留カード passport', 'bob')
    with pytest.raises(db.Conflict):
        db.execute(url, '2507001 passport 在留カード 返却', 'bob')
    assert len(db.loans(url, '2507001', False)) == 1
    assert len(db.loans(url, '2507001')) == 1


def test_rollback_after_database_error(url):
    # First insertion succeeds inside the transaction; the second is rejected by PostgreSQL.
    with pytest.raises(Exception):
        with db.connect(url) as connection:
            connection.execute("INSERT INTO student_lock VALUES ('123')")
            connection.execute("INSERT INTO loan(student_id,document_type,borrowed_by) VALUES ('123','PASSPORT','alice')")
            connection.execute("INSERT INTO loan(student_id,document_type,borrowed_by) VALUES ('123','PASSPORT','bob')")
    assert db.loans(url, '123', False) == []


def test_concurrent_borrow(url):
    barrier = Barrier(2)
    def borrow():
        barrier.wait(timeout=5)
        try:
            db.execute(url, '2507001 passport', 'alice')
            return 'ok'
        except db.Conflict:
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(borrow) for _ in range(2)]
        assert sorted(job.result(timeout=20) for job in jobs) == ['conflict', 'ok']
    assert len(db.loans(url, '2507001')) == 1


def test_auth_csrf_and_operator(client, url):
    assert client.get('/api/loans').status_code == 401
    assert client.post('/login', data={'username': 'alice', 'password': 'Testing-password-123'}).status_code == 403
    token = login(client)
    assert client.get('/').status_code == 200
    assert client.post('/api/commands', json={'command': '2507001 passport'}).status_code == 403
    response = client.post('/api/commands', json={'command': '2507001 passport', 'operator': 'forged'},
                           headers={'X-CSRF-Token': token})
    assert response.status_code == 200
    assert '貸出を登録しました' in response.json['message']
    assert db.loans(url, '2507001')[0]['borrowedBy'] == 'alice'
    assert client.post('/logout', headers={'X-CSRF-Token': token}).status_code == 302
    assert client.get('/api/loans').status_code == 401


def test_wrong_password_and_japanese_errors(client):
    client.get('/login')
    with client.session_transaction() as state:
        token = state['csrf']
    result = client.post('/login', data={'username': 'alice', 'password': 'wrong', '_csrf': token})
    assert result.status_code == 401
    assert '正しくありません' in result.text
    token = login(client)
    assert client.get('/api/loans?student=abc').status_code == 400
    result = client.post('/api/commands', json={'command': '2507001 unknown'}, headers={'X-CSRF-Token': token})
    assert result.status_code == 400
    assert '意味を確認できません' in result.json['message']


@pytest.mark.parametrize('raw', [
    '2507001在留カードパスポート', '2507001 在留カード、パスポート',
    '2507001 在留カード/パスポート', '2507001 在留カードとパスポートを借りました',
    '借2507001在留卡和护照', '2507001 passport+在留カード',
    '学籍番号：２５０７００１　在留ｶｰﾄﾞ・ﾊﾟｽﾎﾟｰﾄ',
    '2507001 residence card and passport',
])
def test_flexible_borrow(raw):
    result = parse(raw)
    assert result.student_id == '2507001'
    assert not result.returning
    assert set(result.documents) == {'RESIDENCE_CARD', 'PASSPORT'}


@pytest.mark.parametrize('raw', ['2507001パスポート返却', '学籍番号2507001のパスポートを返しました',
                               '2507001 护照还了', 'passport returned 2507001'])
def test_flexible_partial_return(raw):
    assert parse(raw).returning
    assert parse(raw).documents == ('PASSPORT',)


@pytest.mark.parametrize('raw', ['2507001 全部返却', '2507001都还了', '2507001すべて返しました'])
def test_flexible_all_return(raw):
    assert parse(raw).returning
    assert parse(raw).documents == ()


@pytest.mark.parametrize('raw', ['2507001 パスポートを返却しない', '2507001 passport not returned',
                               '2507001 2507002 passport', '2507001 passport返却 在留カード貸出',
                               '2507001 全部', '2507001 全部 passport 返却',
                               '2507001 パスポート以外を返却'])
def test_ambiguous_or_negative_never_executes(raw):
    with pytest.raises(ValueError):
        parse(raw)
