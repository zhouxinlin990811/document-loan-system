from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from commands import parse


class Conflict(Exception):
    pass


def connect(url):
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5,
                           options='-c timezone=Asia/Tokyo -c lock_timeout=10000 -c statement_timeout=15000')


def init_db(url):
    with connect(url) as connection:
        connection.execute(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))


def execute(url, raw, operator):
    command = parse(raw)
    with connect(url) as connection:
        connection.execute('INSERT INTO student_lock(student_id) VALUES (%s) ON CONFLICT DO NOTHING',
                           (command.student_id,))
        connection.execute('SELECT student_id FROM student_lock WHERE student_id=%s FOR UPDATE',
                           (command.student_id,))
        active = {row['document_type']: row for row in connection.execute(
            'SELECT * FROM loan WHERE student_id=%s AND returned_at IS NULL', (command.student_id,))}
        documents = command.documents or tuple(active)
        if command.returning:
            if not documents:
                raise Conflict('この学生に貸出中の証明書はありません。')
            if any(document not in active for document in documents):
                raise Conflict('指定した証明書は貸出中ではありません。登録は行われていません。')
            for document in documents:
                connection.execute('UPDATE loan SET returned_at=clock_timestamp(), returned_by=%s WHERE id=%s',
                                   (operator, active[document]['id']))
        else:
            if any(document in active for document in documents):
                raise Conflict('すでに貸出中の証明書が含まれています。登録は行われていません。')
            for document in documents:
                connection.execute('INSERT INTO loan(student_id,document_type,borrowed_by) VALUES (%s,%s,%s)',
                                   (command.student_id, document, operator))
    action = '返却' if command.returning else '貸出'
    return {'message': f'{command.student_id}：{len(documents)}点の{action}を登録しました。',
            'count': len(documents)}


def loans(url, student='', active=True):
    conditions, params = [], []
    if student:
        conditions.append('student_id=%s')
        params.append(student)
    if active:
        conditions.append('returned_at IS NULL')
    where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
    with connect(url) as connection:
        records = connection.execute('SELECT * FROM loan' + where + ' ORDER BY id DESC LIMIT 200', params).fetchall()
    return [{'id': r['id'], 'studentId': r['student_id'], 'documentType': r['document_type'],
             'borrowedAt': r['borrowed_at'].isoformat(), 'borrowedBy': r['borrowed_by'],
             'returnedAt': r['returned_at'].isoformat() if r['returned_at'] else None,
             'returnedBy': r['returned_by']} for r in records]
