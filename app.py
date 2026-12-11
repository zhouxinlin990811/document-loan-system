import json
import os
import re
import secrets
from datetime import timedelta
from pathlib import Path
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
import psycopg
import db

ROOT = Path(__file__).resolve().parent
CSRF_HEADER = 'X-CSRF-Token'


def configuration():
    local = ROOT / '.runtime.json'
    result = json.loads(local.read_text(encoding='utf-8')) if local.exists() else {}
    for key in ('SECRET_KEY', 'DATABASE_URL', 'APP_USERS', 'BIND_ADDRESS', 'PORT'):
        if key in os.environ:
            result[key] = os.environ[key]
    return result


def load_password_hashes(config):
    for key in ('SECRET_KEY', 'DATABASE_URL', 'APP_USERS'):
        if not config.get(key):
            raise RuntimeError(f'{key} is required. See README.md or run setup_local.py.')
    if len(config['SECRET_KEY']) < 32:
        raise RuntimeError('SECRET_KEY must contain at least 32 characters.')
    users = config['APP_USERS']
    if isinstance(users, str):
        users = json.loads(users)
    if not isinstance(users, dict) or not users:
        raise RuntimeError('APP_USERS must be a JSON object of usernames and passwords.')
    for name, password in users.items():
        valid_name = re.fullmatch(r'[A-Za-z0-9._-]{1,64}', name)
        valid_password = isinstance(password, str) and len(password) >= 12
        if not valid_name or not valid_password:
            raise RuntimeError('Invalid username or password; use at least 12 characters for passwords.')
    return {name: generate_password_hash(password) for name, password in users.items()}


def create_app(config=None):
    app = Flask(__name__, static_url_path='/static')
    app.config.update(configuration() if config is None else config)
    password_hashes = load_password_hashes(app.config)
    dummy_hash = generate_password_hash(secrets.token_urlsafe(24))
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      PERMANENT_SESSION_LIFETIME=timedelta(minutes=30), MAX_CONTENT_LENGTH=4096)

    def csrf():
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        return session['csrf']

    @app.before_request
    def protect():
        if request.endpoint == 'static':
            return None
        if request.endpoint != 'login' and 'user' not in session:
            if request.path.startswith('/api/'):
                return jsonify(message='もう一度ログインしてください。'), 401
            return redirect(url_for('login'))
        if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
            value = request.headers.get(CSRF_HEADER) or request.form.get('_csrf')
            if not value or not secrets.compare_digest(str(value), session.get('csrf', '')):
                return jsonify(message='画面を再読み込みしてお試しください。'), 403

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
            "frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
        )
        return response

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method != 'POST':
            return render_template('login.html', csrf=csrf(), notice='')

        name = request.form.get('username', '')
        password = request.form.get('password', '')
        valid = check_password_hash(password_hashes.get(name, dummy_hash), password)
        if name not in password_hashes or not valid:
            notice = 'ユーザー名またはパスワードが正しくありません。'
            return render_template('login.html', csrf=csrf(), notice=notice), 401

        session.clear()
        session['user'] = name
        session.permanent = True
        csrf()
        return redirect('/')

    @app.post('/logout')
    def logout():
        session.clear()
        return redirect('/login')

    @app.get('/')
    def index():
        return render_template('index.html')

    @app.get('/api/session')
    def current_session():
        return jsonify(operator=session['user'], token=csrf(), header=CSRF_HEADER)

    @app.get('/api/loans')
    def list_loans():
        student = request.args.get('student', '')
        active = request.args.get('active', 'true')
        document_type = request.args.get('document_type', '')
        if student and not re.fullmatch(r'[0-9]{1,20}', student):
            raise ValueError('学籍番号は1〜20桁の数字で入力してください。')
        if active not in {'true', 'false'}:
            raise ValueError('表示範囲が正しくありません。')
        if document_type not in {'', 'RESIDENCE_CARD', 'PASSPORT'}:
            raise ValueError('証明書の種類が正しくありません。')
        records = db.loans(
            app.config['DATABASE_URL'], student, active == 'true', document_type
        )
        return jsonify(records)

    @app.post('/api/commands')
    def command():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError('入力内容を確認してください。')
        result = db.execute(app.config['DATABASE_URL'], data.get('command'), session['user'])
        return jsonify(result)

    @app.errorhandler(ValueError)
    def bad_input(error):
        return jsonify(message=str(error)), 400

    @app.errorhandler(db.Conflict)
    def conflict(error):
        return jsonify(message=str(error)), 409

    @app.errorhandler(psycopg.errors.UniqueViolation)
    def duplicate(error):
        return jsonify(message='証明書の状態が変更されました。再読み込みしてお試しください。'), 409

    @app.errorhandler(psycopg.Error)
    def database_error(error):
        app.logger.error('Database request failed (%s)', type(error).__name__)
        return jsonify(message='データベースに接続できないか、処理が混み合っています。しばらくしてからお試しください。'), 503

    @app.cli.command('init-db')
    def initialize():
        db.init_db(app.config['DATABASE_URL'])
        print('Database initialized.')

    return app


if __name__ == '__main__':
    from waitress import serve
    application = create_app()
    host = application.config.get('BIND_ADDRESS', '127.0.0.1')
    port = int(application.config.get('PORT', 8090))
    print(f'Python / PostgreSQL: http://{host}:{port}', flush=True)
    serve(application, host=host, port=port, threads=8)
