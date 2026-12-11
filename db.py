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
    student_id = command.student_id
    with connect(url) as connection:
        # Keep the check and all writes for one student in the same transaction.
        connection.execute(
            'INSERT INTO student_lock(student_id) VALUES (%s) ON CONFLICT DO NOTHING',
            (student_id,),
        )
        connection.execute(
            'SELECT student_id FROM student_lock WHERE student_id=%s FOR UPDATE',
            (student_id,),
        )
        active_rows = connection.execute(
            'SELECT id, document_type FROM loan WHERE student_id=%s AND returned_at IS NULL',
            (student_id,),
        )
        active_ids = {row['document_type']: row['id'] for row in active_rows}
        documents = command.documents

        if command.returning:
            # A return command with no document names returns every active loan.
            documents = documents or tuple(active_ids)
            if not documents:
                raise Conflict('この学生に貸出中の証明書はありません。')
            if any(document not in active_ids for document in documents):
                raise Conflict('指定した証明書は貸出中ではありません。登録は行われていません。')
            for document in documents:
                connection.execute(
                    'UPDATE loan SET returned_at=clock_timestamp(), returned_by=%s WHERE id=%s',
                    (operator, active_ids[document]),
                )
        else:
            if any(document in active_ids for document in documents):
                raise Conflict('すでに貸出中の証明書が含まれています。登録は行われていません。')
            for document in documents:
                connection.execute(
                    'INSERT INTO loan(student_id,document_type,borrowed_by) VALUES (%s,%s,%s)',
                    (student_id, document, operator),
                )
    action = '返却' if command.returning else '貸出'
    return {'message': f'{student_id}：{len(documents)}点の{action}を登録しました。',
            'count': len(documents)}


def loans(url, student='', active=True, document_type=''):
    conditions, params = [], []
    if student:
        conditions.append('student_id=%s')
        params.append(student)
    if active:
        conditions.append('returned_at IS NULL')
    if document_type:
        conditions.append('document_type=%s')
        params.append(document_type)
    query = 'SELECT * FROM loan'
    if conditions:
        query += ' WHERE ' + ' AND '.join(conditions)
    query += ' ORDER BY id DESC LIMIT 200'
    with connect(url) as connection:
        records = connection.execute(query, params).fetchall()

    loans = []
    for row in records:
        returned_at = row['returned_at']
        loans.append({
            'id': row['id'],
            'studentId': row['student_id'],
            'documentType': row['document_type'],
            'borrowedAt': row['borrowed_at'].isoformat(),
            'borrowedBy': row['borrowed_by'],
            'returnedAt': returned_at.isoformat() if returned_at else None,
            'returnedBy': row['returned_by'],
        })
    return loans
