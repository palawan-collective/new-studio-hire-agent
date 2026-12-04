"""MerQato Studio local and WSGI entry point."""
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import smtplib
import ssl
import sys
from datetime import datetime, timezone
from email.message import EmailMessage
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import boto3
import psycopg
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from flask import Flask, Response, g, jsonify, make_response, request, send_file
from PIL import Image, UnidentifiedImageError
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from psycopg.types.json import Jsonb
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')
app = Flask(__name__, static_folder=None)
PRODUCTION = os.getenv('STUDIO_ENV') != 'development'
ON_VERCEL = os.getenv('VERCEL') == '1'
DATABASE = os.getenv('DATABASE_URL')
POOL = ConnectionPool(DATABASE, kwargs={'connect_timeout': 8, 'row_factory': dict_row, 'autocommit': True},
                      min_size=0, max_size=4, timeout=12, open=False) if DATABASE else None
BUCKET = os.getenv('S3_BUCKET')
LOCAL_MEDIA = ROOT / 'data' / 'objects'
COOKIE = '__Host-studio' if PRODUCTION else 'studio'
PREVIEW_ORIGINS = {
    'https://' + host.strip().rstrip('/')
    for name in ('VERCEL_URL', 'VERCEL_BRANCH_URL')
    if (host := os.getenv(name, ''))
} if ON_VERCEL and os.getenv('VERCEL_ENV') == 'preview' else set()
ORIGIN = os.getenv('PUBLIC_ORIGIN', '').rstrip('/')
if not ORIGIN and PREVIEW_ORIGINS:
    preview_host = os.getenv('VERCEL_URL') or os.getenv('VERCEL_BRANCH_URL')
    ORIGIN = 'https://' + preview_host.strip().rstrip('/')
MAX_MEDIA = min(3_900_000 if ON_VERCEL else 100_000_000, int(os.getenv('MAX_UPLOAD_BYTES', '100000000')))
app.config['MAX_CONTENT_LENGTH'] = max(MAX_MEDIA, 2_000_000)
SEED = json.loads((ROOT / 'migrations' / 'defaults.json').read_text())
CORE_NAV = tuple(SEED['nav'])
CURRENCIES = ('PHP', 'USD', 'EUR')
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))
KINDS = {'projects', 'agents', 'automations', 'integrations', 'models', 'teams', 'guide', 'skills'}
ADMIN_KINDS = {'agents', 'integrations', 'models', 'guide', 'skills'}
ASSETS = {p.name for p in (ROOT / 'assets').glob('*.webp')}
MEDIA_URL = re.compile(r'/api/media/([0-9a-f]{32})\Z')
MIME_TYPES = {'PNG': 'image/png', 'JPEG': 'image/jpeg', 'WEBP': 'image/webp', 'GIF': 'image/gif'}


class StudioError(Exception):
    def __init__(self, message, status=400, code='invalid_request'):
        self.message, self.status, self.code = message, status, code


def connect(url=None):
    if not (url or DATABASE):
        raise StudioError('Database configuration is missing.', 503, 'database_unavailable')
    return psycopg.connect(url or DATABASE, connect_timeout=8, row_factory=dict_row)


def db():
    if 'db' not in g:
        if POOL is None:
            raise StudioError('Database configuration is missing.', 503, 'database_unavailable')
        POOL.open()
        g.db = POOL.getconn()
    return g.db


@app.teardown_appcontext
def close_db(_error):
    if connection := g.pop('db', None):
        POOL.putconn(connection)


@app.errorhandler(StudioError)
def studio_error(error):
    return jsonify(error=error.message, code=error.code), error.status


@app.errorhandler(HTTPException)
def http_error(error):
    return jsonify(error=error.description, code=error.name.lower().replace(' ', '_')), error.code


@app.errorhandler(psycopg.Error)
@app.errorhandler(PoolTimeout)
def database_error(error):
    app.logger.error('Database operation failed (%s).', type(error).__name__)
    return jsonify(error='The workspace database is temporarily unavailable.', code='database_unavailable'), 503


@app.errorhandler(BotoCoreError)
@app.errorhandler(ClientError)
def object_error(error):
    app.logger.error('Object storage operation failed (%s).', type(error).__name__)
    return jsonify(error='The file service is temporarily unavailable.', code='storage_unavailable'), 503


@app.errorhandler(Exception)
def unexpected(error):
    app.logger.error('Request failed (%s).', type(error).__name__)
    return jsonify(error='The request could not be completed.', code='internal_error'), 500


@app.after_request
def headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; img-src 'self' https: data: blob:; "
        "media-src 'self' https: blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    if PRODUCTION:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    if request.path.startswith('/api/') or response.mimetype == 'text/html':
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.before_request
def check_origin():
    if request.method in {'GET', 'HEAD', 'OPTIONS'}:
        return
    if request.headers.get('Sec-Fetch-Site') == 'cross-site':
        raise StudioError('Cross-site requests are denied.', 403, 'forbidden')
    if PRODUCTION and not ORIGIN:
        raise StudioError('Public origin is not configured.', 503, 'configuration_missing')
    allowed = ({None, ORIGIN} if ORIGIN else {None}) | PREVIEW_ORIGINS
    if not PRODUCTION:
        allowed.add(request.host_url.rstrip('/'))
        allowed.add('https://' + request.host)
    if request.headers.get('Origin') not in allowed:
        raise StudioError('The request origin is not allowed.', 403, 'forbidden')


def body():
    if not request.is_json:
        raise StudioError('Send an application/json request.', 415, 'invalid_content_type')
    if request.content_length is None or request.content_length > 2_000_000:
        raise StudioError('JSON requests must be at most 2 MB.', 413, 'request_too_large')
    data = request.get_json()
    if not isinstance(data, dict):
        raise StudioError('Expected a JSON object.')
    return data


def label(value, length=200, required=False):
    if not isinstance(value, str) or len(value) > length or (required and not value.strip()):
        raise StudioError(f'Enter text with up to {length} characters.')
    return value.strip()


def email_address(value):
    value = label(value, 254, True).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
        raise StudioError('Enter a valid email address.')
    return value


def identifier(value):
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise StudioError('Invalid identifier.') from None


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def rate_limit(kind, *values, limit=10, seconds=900):
    connection = db()
    with connection.transaction():
        for value in sorted(set(values)):
            if secrets.randbelow(100) == 0:
                connection.execute('DELETE FROM studio.rate_limits WHERE expires_at < now()')
            row = connection.execute(
                """INSERT INTO studio.rate_limits VALUES (%s, 1, now() + make_interval(secs => %s))
                ON CONFLICT (bucket) DO UPDATE SET
                    attempts = CASE WHEN studio.rate_limits.expires_at <= now() THEN 1 ELSE studio.rate_limits.attempts + 1 END,
                    expires_at = CASE WHEN studio.rate_limits.expires_at <= now() THEN EXCLUDED.expires_at ELSE studio.rate_limits.expires_at END
                RETURNING attempts""", (kind + ':' + digest(value), seconds),
            ).fetchone()
            if row['attempts'] > limit:
                raise StudioError('Too many attempts. Try again later.', 429, 'rate_limited')


def network_id():
    if ON_VERCEL:
        return request.headers.get('x-vercel-forwarded-for', request.remote_addr or '').split(',')[0].strip()
    return request.remote_addr or 'unknown'


def account():
    if 'account' not in g:
        token = request.cookies.get(COOKIE, '')
        g.account = None
        if 30 <= len(token) <= 100:
            g.account = db().execute(
                """SELECT a.id, a.email, a.role, a.preferences
                FROM studio.sessions s JOIN studio.accounts a ON a.id=s.account_id
                WHERE s.token=%s AND s.expires_at>now() AND NOT a.disabled""", (digest(token),),
            ).fetchone()
            db().commit()
    return g.account


def require(admin=False):
    def decorator(function):
        @wraps(function)
        def protected(*args, **kwargs):
            user = account()
            if user is None:
                raise StudioError('Sign in to continue.', 401, 'authentication_required')
            if admin and user['role'] != 'admin':
                raise StudioError('Administrator access is required.', 403, 'forbidden')
            return function(*args, **kwargs)
        return protected
    return decorator


def audit(action, target):
    db().execute('INSERT INTO studio.audit(actor_id,action,target) VALUES (%s,%s,%s)',
                 (account()['id'], action, target))


def password(value):
    if not isinstance(value, str) or not 12 <= len(value) <= 128:
        raise StudioError('Use a password with 12 to 128 characters.')
    return generate_password_hash(value)


def secure_cookie():
    return PRODUCTION or request.is_secure or bool(ORIGIN.startswith('https://') and request.headers.get('Origin') == ORIGIN)


def issue_session(user_id):
    token = secrets.token_urlsafe(32)
    db().execute('DELETE FROM studio.sessions WHERE account_id=%s AND expires_at<now()', (user_id,))
    if old_token := request.cookies.get(COOKIE):
        db().execute('DELETE FROM studio.sessions WHERE token=%s', (digest(old_token),))
    db().execute("INSERT INTO studio.sessions VALUES (%s,%s,now()+interval '7 days')", (digest(token), user_id))
    response = jsonify(ok=True)
    response.set_cookie(COOKIE, token, max_age=604800, httponly=True, secure=secure_cookie(), samesite='Lax', path='/')
    return response


@app.get('/api/auth')
def session():
    return jsonify(user=account(), recovery=bool(os.getenv('SMTP_HOST') and ORIGIN))


@app.post('/api/auth')
def authenticate():
    data = body()
    action = data.get('action')
    if action == 'logout':
        with db().transaction():
            if token := request.cookies.get(COOKIE):
                db().execute('DELETE FROM studio.sessions WHERE token=%s', (digest(token),))
        response = jsonify(ok=True)
        response.delete_cookie(COOKIE, path='/', secure=secure_cookie(), httponly=True, samesite='Lax')
        return response
    if action == 'reset':
        rate_limit('reset-ip', network_id(), limit=30)
        reset_token = label(data.get('token', ''), 100, True)
        hashed = password(data.get('password'))
        with db().transaction():
            row = db().execute('DELETE FROM studio.password_resets WHERE token=%s AND expires_at>now() RETURNING account_id',
                               (digest(reset_token),)).fetchone()
            if row is None:
                raise StudioError('This recovery link is invalid or has expired.')
            user_id = row['account_id']
            db().execute('UPDATE studio.accounts SET password=%s WHERE id=%s', (hashed, user_id))
            db().execute('DELETE FROM studio.password_resets WHERE account_id=%s', (user_id,))
            db().execute('DELETE FROM studio.sessions WHERE account_id=%s', (user_id,))
        return jsonify(ok=True)
    if action not in {'login', 'register', 'forgot'}:
        raise StudioError('Choose a supported authentication action.')
    email = email_address(data.get('email', ''))
    rate_limit('auth-ip', network_id(), limit=90)
    rate_limit('auth-email-' + action, email, limit=8)
    if action == 'forgot':
        return request_reset(email)
    if action == 'register':
        hashed = password(data.get('password'))
        with db().transaction():
            row = db().execute(
                'INSERT INTO studio.accounts(id,email,password) VALUES (%s,%s,%s) ON CONFLICT (email) DO NOTHING RETURNING id',
                (uuid4(), email, hashed),
            ).fetchone()
            if not row:
                raise StudioError('An account already exists for this email.', 409, 'account_exists')
            return issue_session(row['id'])
    supplied = data.get('password')
    if not isinstance(supplied, str) or len(supplied) > 128:
        raise StudioError('Invalid email or password.', 401, 'invalid_credentials')
    with db().transaction():
        row = db().execute('SELECT id,password,disabled FROM studio.accounts WHERE email=%s', (email,)).fetchone()
        valid = check_password_hash(row['password'] if row else DUMMY_HASH, supplied)
        if not row or not valid or row['disabled']:
            raise StudioError('Invalid email or password.', 401, 'invalid_credentials')
        return issue_session(row['id'])


def request_reset(email):
    if not os.getenv('SMTP_HOST') or not ORIGIN:
        raise StudioError('Password recovery email is not configured.', 503, 'recovery_unavailable')
    with db().transaction():
        row = db().execute('SELECT id FROM studio.accounts WHERE email=%s AND NOT disabled FOR UPDATE', (email,)).fetchone()
        if row:
            token = secrets.token_urlsafe(32)
            db().execute('DELETE FROM studio.password_resets WHERE account_id=%s', (row['id'],))
            db().execute("INSERT INTO studio.password_resets VALUES (%s,%s,now()+interval '30 minutes')",
                         (digest(token), row['id']))
            message = EmailMessage()
            message['From'] = os.getenv('SMTP_FROM', 'studio@example.invalid')
            message['To'] = email
            message['Subject'] = 'Reset your MerQato Studio password'
            message.set_content(f'Open this link within 30 minutes to reset your password:\n\n{ORIGIN}/#reset={token}\n')
            try:
                with smtplib.SMTP_SSL(os.environ['SMTP_HOST'], int(os.getenv('SMTP_PORT', '465')),
                                      timeout=8, context=ssl.create_default_context()) as mail:
                    if username := os.getenv('SMTP_USERNAME'):
                        mail.login(username, os.environ['SMTP_PASSWORD'])
                    mail.send_message(message)
            except (OSError, smtplib.SMTPException):
                app.logger.warning('Password recovery delivery failed.')
    return jsonify(ok=True)


@app.route('/api/preferences', methods=['GET', 'PUT'])
@require()
def preferences():
    if request.method in ('GET', 'HEAD'):
        return jsonify(account()['preferences'])
    data = body()
    if data.get('theme') not in {'dark', 'light'} or data.get('currency') not in CURRENCIES:
        raise StudioError('Choose a supported theme and currency.')
    data = {key: data[key] for key in ('theme', 'currency')}
    with db().transaction():
        db().execute('UPDATE studio.accounts SET preferences=%s WHERE id=%s', (Jsonb(data), account()['id']))
    return jsonify(data)


def site_row(lock=False):
    suffix = ' FOR UPDATE' if lock else ''
    row = db().execute('SELECT revision,payload FROM studio.site WHERE id' + suffix).fetchone()
    if not row:
        raise StudioError('Database migrations have not been applied.', 503, 'migration_required')
    return row


def media_value(value, kind='image'):
    value = label(value, 2048)
    if not value:
        return ''
    if value.removeprefix('/') in {'assets/' + name for name in ASSETS}:
        if kind != 'image':
            raise StudioError('Choose a video upload.')
        return value.removeprefix('/')
    if match := MEDIA_URL.fullmatch(value):
        record = db().execute('SELECT mime FROM studio.media WHERE id=%s AND library',
                              (identifier(match[1]),)).fetchone()
        if not record or not record['mime'].startswith(kind + '/'):
            raise StudioError(f'Choose an uploaded {kind} from the media library.')
        return value
    if not parse_url(value):
        raise StudioError('Use an HTTPS media URL or select an uploaded file.')
    return value


def parse_url(value):
    try:
        url = urlsplit(value)
        if url.scheme == 'https' and url.hostname and not (url.username or url.password) and not re.search(r"[\s'\x22<>\\()]", value):
            return value
    except ValueError:
        pass
    return ''


def status(value, enabled=False):
    value = value or ('free' if enabled else 'coming-soon')
    if value not in ('free', 'paid', 'coming-soon', 'maintenance', 'unpublished', 'disabled'):
        raise StudioError('Choose a supported publication status.')
    return value


def website_data(data):
    result = dict(SEED['website'])
    for key in result:
        if key in data:
            result[key] = label(data[key], 2000)
    if result['font'] not in {'Inter', 'Georgia', 'system-ui', 'Verdana'}:
        raise StudioError('Choose a supported font.')
    result['favicon'] = media_value(result['favicon'])
    if result['contact']:
        result['contact'] = email_address(result['contact'])
    return result


def children(data):
    if not isinstance(data, list) or len(data) > 25:
        raise StudioError('Use up to 25 child tools per application.')
    clean = []
    for child in data:
        if not isinstance(child, dict):
            raise StudioError('Invalid child tool.')
        kind = status(child.get('status'))
        url = label(child.get('url', ''), 2048)
        if (url or kind == 'free') and not parse_url(url):
            raise StudioError('Enter an HTTPS launch URL for the child tool.')
        clean.append(dict(name=label(child.get('name', ''), 120, True),
                          kind=label(child.get('kind', ''), 120),
                          desc=label(child.get('desc', ''), 1000),
                          slug=label(child.get('slug', ''), 80),
                          image=media_value(child.get('image', '')), url=url, status=kind))
    return clean


def validate_site(data):
    try:
        result = {key: label(data[key], limit, True) for key, limit in {'heading': 200, 'subtitle': 500, 'accent': 7}.items()}
        if not re.fullmatch(r'#[0-9A-Fa-f]{6}', result['accent']):
            raise StudioError('Choose a valid accent color.')
        result['logo'] = media_value(data['logo'])
        result['hero'] = media_value(data['hero'])
        if data['currency'] not in CURRENCIES or data['theme'] not in ('dark', 'light'):
            raise StudioError('Invalid default currency or theme.')
        result.update(currency=data['currency'], theme=data['theme'], website=website_data(data.get('website', {})))
        supplied_nav = data['nav']
        if not isinstance(supplied_nav, list) or len(supplied_nav) > 35:
            raise StudioError('Use up to 35 navigation entries.')
        result['nav'] = list(dict.fromkeys([label(n, 60, True) for n in supplied_nav] + list(CORE_NAV)))
        result['navLabels'] = {k: label(v, 60, True) for k, v in data.get('navLabels', {}).items() if k in result['nav']}
        result['sections'] = [{'title': label(x['title'], 160, True), 'body': label(x['body'], 4000)} for x in data['sections']]
        if len(result['sections']) > 40:
            raise StudioError('Use up to 40 website sections.')
        result['categories'] = []
        kinds = set()
        for category in data.get('categories', []):
            key = label(category['id'], 60, True)
            if not re.fullmatch(r'[a-z0-9-]+', key) or key in kinds:
                raise StudioError('Category identifiers must be unique lowercase slugs.')
            kinds.add(key)
            result['categories'].append({'id': key, 'name': label(category['name'], 100, True)})
        result['apps'] = []
        app_ids = set()
        for item in data['apps']:
            key = item['id']
            if type(key) is not int or not 0 < key <= 9_007_199_254_740_991 or key in app_ids:
                raise StudioError('Each application must have a unique ID.')
            app_ids.add(key)
            kind = status(item.get('status'), item.get('enabled') is True)
            url = label(item.get('url', ''), 2048)
            if (url or kind == 'free') and not parse_url(url):
                raise StudioError('Enter an HTTPS launch URL for the application.')
            category = label(item.get('category', ''), 60)
            if category and category not in kinds:
                raise StudioError('Choose a valid category.')
            result['apps'].append(dict(id=key, name=label(item['name'], 120, True),
                desc=label(item.get('desc', ''), 1500), icon=label(item.get('icon', 'Tools'), 60),
                image=media_value(item.get('image', '')), logo=media_value(item.get('logo', '')),
                screenshots=[media_value(v) for v in item.get('screenshots', [])[:8]],
                video=media_value(item.get('video', ''), 'video'),
                instructions=label(item.get('instructions', ''), 5000), url=url,
                status=kind, enabled=kind == 'free', category=category, children=children(item.get('children', [])),
                pricing=prices(item.get('pricing', {}))))
        if len(result['apps']) > 150 or len(kinds) > 50:
            raise StudioError('Catalogue capacity exceeded.')
        result['studioEditors'] = children(data['studioEditors'])
        result['guide'] = SEED['guide']
        plan = data['plan']
        result['plan'] = dict(name=label(plan['name'], 120, True), free=True, **prices(plan),
                              gcashQR=media_value(plan.get('gcashQR', '')),
                              instructions=label(plan.get('instructions', ''), 3000))
        return result
    except (AttributeError, KeyError, TypeError):
        raise StudioError('The platform configuration contains invalid or missing fields.') from None


def prices(data):
    result = {}
    for currency in CURRENCIES:
        amount = data.get(currency, 0)
        if type(amount) not in (int, float) or not 0 <= amount <= 10_000_000 or round(amount, 2) != amount:
            raise StudioError('Prices must be nonnegative amounts with up to two decimal places.')
        result[currency] = amount
    return result


def public_site(configuration, has_access):
    result = {**configuration, 'nav': [n for n in configuration['nav'] if n != 'Admin']}
    result['plan'] = {'name': configuration['plan']['name'], 'free': True, 'PHP': 0, 'USD': 0, 'EUR': 0}
    def public_editor(editor):
        return {**editor, 'url': editor['url'] if has_access and editor.get('status') == 'free' else ''}
    result['studioEditors'] = [public_editor(c) for c in configuration['studioEditors']
                               if c.get('status') not in ('disabled', 'unpublished')]
    result['apps'] = [{**a, 'enabled': a.get('status') == 'free',
                      'url': a['url'] if has_access and a.get('status') == 'free' else '',
                      'children': [public_editor(c) for c in a.get('children', []) if c.get('status') not in ('disabled', 'unpublished')]}
                     for a in configuration['apps'] if a.get('status') not in ('disabled', 'unpublished')]
    return result


def entitled():
    user = account()
    return bool(user and db().execute("SELECT 1 FROM studio.orders WHERE account_id=%s AND product='launch'",
                                      (user['id'],)).fetchone())


@app.get('/api/health')
def health():
    db().execute('SELECT 1 FROM studio.site LIMIT 1')
    return jsonify(status='ok', database='postgresql', storage='s3' if BUCKET else ('local' if not PRODUCTION else 'unconfigured'))


@app.get('/api/state')
def state():
    user = account()
    row = site_row()
    access = entitled()
    is_admin = user and user['role'] == 'admin'
    return jsonify(**public_site(row['payload'], access), revision=row['revision'], entitled=access,
                   admin=bool(is_admin), maxUpload=MAX_MEDIA)


@app.route('/api/admin/state', methods=['GET', 'PUT'])
@require(admin=True)
def admin_state():
    if request.method in ('GET', 'HEAD'):
        return jsonify(**site_row())
    data = body()
    with db().transaction():
        current = site_row(lock=True)
        if data.get('revision') != current['revision']:
            raise StudioError('Another administrator changed the settings. Reload and try again.', 409, 'revision_conflict')
        payload = validate_site(data.get('payload', {}))
        row = db().execute('UPDATE studio.site SET payload=%s,revision=revision+1 WHERE id RETURNING revision',
                           (Jsonb(payload),)).fetchone()
        audit('update', 'site configuration')
    return jsonify(payload=payload, **row)


@app.get('/api/<any(tools,categories,content,navigation,settings,branding,plans):part>')
def site_part(part):
    configuration = public_site(site_row()['payload'], entitled())
    parts = {'tools': configuration['apps'], 'categories': configuration['categories'],
             'content': configuration['sections'], 'navigation': configuration['nav'],
             'settings': {k: configuration[k] for k in ('currency', 'theme', 'website')},
             'branding': {k: configuration[k] for k in ('heading', 'subtitle', 'hero', 'logo', 'accent')},
             'plans': configuration['plan']}
    return jsonify(parts[part])


@app.post('/api/checkout')
@require()
def checkout():
    data = body()
    currency = data.get('currency', 'PHP')
    if currency not in CURRENCIES:
        raise StudioError('Choose a supported currency.')
    user_id = account()['id']
    with db().transaction():
        row = db().execute(
            """INSERT INTO studio.orders (id,account_id,product,currency,amount) VALUES (%s,%s,'launch',%s,0)
            ON CONFLICT (account_id,product) DO UPDATE SET product=EXCLUDED.product
            RETURNING id,currency,amount,created_at""", (uuid4(), user_id, currency),
        ).fetchone()
    return jsonify(**order_json(row)), 201


def order_json(row):
    return {**row, 'name': 'Studio Launch Plan', 'status': 'free-access', 'amount': 0}


def pagination(limit_default='50'):
    try:
        return max(1, min(100, int(request.args.get('limit', limit_default)))), max(0, min(100_000, int(request.args.get('offset', 0))))
    except ValueError:
        raise StudioError('Limit and offset must be integers.') from None


@app.get('/api/orders')
@require()
def orders():
    limit, offset = pagination()
    rows = db().execute(
        'SELECT id,currency,amount,created_at FROM studio.orders WHERE account_id=%s ORDER BY created_at DESC,id LIMIT %s OFFSET %s',
        (account()['id'], limit, offset),
    )
    return jsonify([order_json(row) for row in rows])


@app.get('/api/payments')
@require()
def payments():
    limit, offset = pagination()
    rows = db().execute(
        """SELECT id,reference,currency,amount,status,created_at,reviewed_at FROM studio.payment_reviews
        WHERE account_id=%s ORDER BY created_at DESC,id LIMIT %s OFFSET %s""",
        (account()['id'], limit, offset),
    ).fetchall()
    return jsonify(enabled=False, status='free_launch', methods=[], records=rows)


@app.post('/api/payments')
@require()
def reject_payment():
    raise StudioError('Paid checkout is disabled during free launch.', 403, 'paid_checkout_disabled')


@app.get('/api/admin/payments')
@require(admin=True)
def review_payments():
    limit, offset = pagination()
    return jsonify(db().execute(
        """SELECT p.id,p.reference,p.currency,p.amount,p.status,p.created_at,p.proof_id,a.email
           FROM studio.payment_reviews p JOIN studio.accounts a ON a.id=p.account_id
           ORDER BY p.created_at DESC,p.id LIMIT %s OFFSET %s""", (limit, offset),
    ).fetchall())


@app.get('/api/admin/payments/<uuid:payment_id>/proof')
@require(admin=True)
def payment_proof(payment_id):
    row = db().execute(
        """SELECT m.* FROM studio.payment_reviews r JOIN studio.media m ON m.id=r.proof_id
           WHERE r.id=%s AND r.account_id=m.owner_id AND NOT m.library""", (payment_id,),
    ).fetchone()
    if not row:
        raise StudioError('No payment proof found.', 404, 'not_found')
    return serve_media(row, as_attachment=True)


@app.put('/api/admin/payments/<uuid:payment_id>')
@require(admin=True)
def decide_payment(payment_id):
    decision = body().get('status')
    if decision not in ('approved', 'rejected'):
        raise StudioError('Choose approved or rejected.')
    with db().transaction():
        row = db().execute(
            """UPDATE studio.payment_reviews SET status=%s,reviewer_id=%s,reviewed_at=now()
               WHERE id=%s AND status='pending' RETURNING id,status""", (decision, account()['id'], payment_id),
        ).fetchone()
        if not row:
            raise StudioError('There is no pending payment to review.', 409, 'review_conflict')
        audit(decision + ' payment', str(payment_id))
    return jsonify(row)


def item_info(row):
    return {**row['payload'], 'id': str(row['id']), 'created_at': row['created_at']}


def item_payload(data, kind):
    result = {'name': label(data.get('name', ''), 160, True),
              'description': label(data.get('description', ''), 16000),
              'status': 'draft'}
    if kind == 'projects':
        result['folder'] = label(data.get('folder', ''), 100)
    if kind == 'guide':
        result['keys'] = label(data.get('keys', ''), 200)
    if kind in ('agents', 'integrations', 'models'):
        result['status'] = 'unavailable'
        if data.get('url'):
            result['url'] = label(data['url'], 2048)
            if not parse_url(result['url']):
                raise StudioError('Use an HTTPS URL.')
    return result


@app.route('/api/<kind>', methods=['GET', 'POST'])
@app.route('/api/<kind>/<uuid:item_id>', methods=['PUT', 'DELETE'])
def generic_items(kind, item_id=None):
    if kind not in KINDS or kind == 'teams':
        raise StudioError('This API route does not exist.', 404, 'not_found')
    user = account()
    public = kind in ('agents', 'guide')
    if not user and (not public or request.method not in ('GET', 'HEAD')):
        raise StudioError('Sign in to continue.', 401, 'authentication_required')
    admin = user and user['role'] == 'admin'
    if not admin and (kind == 'skills' or kind in ADMIN_KINDS and request.method not in ('GET', 'HEAD')):
        raise StudioError('Administrator access is required.', 403, 'forbidden')
    owner = None if kind in ADMIN_KINDS else user['id']
    if request.method in ('GET', 'HEAD'):
        limit, offset = pagination()
        rows = db().execute(
            """SELECT id,payload,created_at FROM studio.items WHERE kind=%s AND owner_id IS NOT DISTINCT FROM %s
               ORDER BY created_at DESC,id LIMIT %s OFFSET %s""", (kind, owner, limit, offset),
        ).fetchall()
        return jsonify([item_info(row) for row in rows])
    with db().transaction():
        if request.method == 'POST':
            item_id = uuid4()
            row = db().execute('INSERT INTO studio.items(id,kind,owner_id,payload) VALUES (%s,%s,%s,%s) RETURNING id,payload,created_at',
                               (item_id, kind, owner, Jsonb(item_payload(body(), kind)))).fetchone()
        elif request.method == 'PUT':
            row = db().execute(
                'UPDATE studio.items SET payload=%s WHERE id=%s AND kind=%s AND owner_id IS NOT DISTINCT FROM %s RETURNING id,payload,created_at',
                (Jsonb(item_payload(body(), kind)), item_id, kind, owner),
            ).fetchone()
        else:
            row = db().execute('DELETE FROM studio.items WHERE id=%s AND kind=%s AND owner_id IS NOT DISTINCT FROM %s RETURNING id',
                               (item_id, kind, owner)).fetchone()
        if not row:
            raise StudioError('Record not found.', 404, 'not_found')
        if admin and kind in ADMIN_KINDS:
            audit(request.method.lower(), f'{kind}/{item_id}')
    return (jsonify(ok=True) if request.method == 'DELETE' else jsonify(item_info(row))), 201 if request.method == 'POST' else 200


@app.route('/api/teams', methods=['GET', 'POST'])
@require()
def teams():
    user_id = account()['id']
    if request.method == 'POST':
        with db().transaction():
            team_id = uuid4()
            row = db().execute(
                "INSERT INTO studio.items(id,kind,owner_id,payload) VALUES (%s,'teams',%s,%s) RETURNING id,payload,created_at",
                (team_id, user_id, Jsonb(item_payload(body(), 'teams'))),
            ).fetchone()
            db().execute("INSERT INTO studio.team_members VALUES (%s,%s,'manager')", (team_id, user_id))
        return jsonify(**item_info(row), role='owner'), 201
    limit, offset = pagination()
    rows = db().execute(
        """SELECT t.id,t.payload,t.created_at,CASE WHEN t.owner_id=m.account_id THEN 'owner' ELSE m.role END AS role
        FROM studio.items t JOIN studio.team_members m ON m.team_id=t.id WHERE m.account_id=%s
        ORDER BY t.created_at DESC,t.id LIMIT %s OFFSET %s""", (user_id, limit, offset),
    ).fetchall()
    return jsonify([{**item_info(row), 'role': row['role']} for row in rows])


def team_access(team_id, manager=False):
    membership = db().execute(
        """SELECT m.role,t.owner_id FROM studio.team_members m JOIN studio.items t ON t.id=m.team_id
        WHERE m.team_id=%s AND m.account_id=%s""", (team_id, account()['id']),
    ).fetchone()
    if not membership or manager and membership['role'] != 'manager':
        raise StudioError('You do not have permission to manage this team.', 403, 'forbidden')
    return membership


@app.route('/api/teams/<uuid:team_id>', methods=['GET', 'PUT', 'DELETE'])
@require()
def team(team_id):
    with db().transaction():
        membership = team_access(team_id, manager=request.method not in ('GET', 'HEAD'))
        if request.method in ('GET', 'HEAD'):
            members = db().execute(
                """SELECT a.id,a.email,m.role FROM studio.team_members m JOIN studio.accounts a ON a.id=m.account_id
                WHERE m.team_id=%s ORDER BY a.email LIMIT 100""", (team_id,),
            ).fetchall()
            return jsonify(members=members, owner=membership['owner_id'])
        if request.method == 'PUT':
            row = db().execute('UPDATE studio.items SET payload=%s WHERE id=%s RETURNING id,payload,created_at',
                               (Jsonb(item_payload(body(), 'teams')), team_id)).fetchone()
            return jsonify(item_info(row))
        if membership['owner_id'] != account()['id']:
            raise StudioError('Only the team owner can delete the team.', 403, 'forbidden')
        db().execute("DELETE FROM studio.items WHERE id=%s AND kind='teams'", (team_id,))
    return jsonify(ok=True)


@app.post('/api/teams/<uuid:team_id>/invitations')
@require()
def invite(team_id):
    data = body()
    email = email_address(data.get('email', ''))
    role = data.get('role', 'member')
    if role not in ('member', 'manager'):
        raise StudioError('Choose member or manager.')
    rate_limit('team-invite', str(account()['id']), limit=40, seconds=3600)
    raw_token = secrets.token_urlsafe(32)
    with db().transaction():
        team_access(team_id, manager=True)
        accepted = db().execute(
            """SELECT 1 FROM studio.team_members m JOIN studio.accounts a ON a.id=m.account_id
               WHERE m.team_id=%s AND a.email=%s""", (team_id, email),
        ).fetchone()
        if accepted:
            raise StudioError('This account is already a team member.', 409, 'already_member')
        db().execute(
            """INSERT INTO studio.team_invites(id,team_id,email,role,expires_at,token_hash)
            VALUES (%s,%s,%s,%s,now()+interval '7 days',%s)
            ON CONFLICT (team_id,email) DO UPDATE SET id=EXCLUDED.id,role=EXCLUDED.role,
                expires_at=EXCLUDED.expires_at,token_hash=EXCLUDED.token_hash""",
            (uuid4(), team_id, email, role, digest(raw_token)),
        )
    origin = ORIGIN or request.headers.get('Origin') or request.host_url.rstrip('/')
    return jsonify(link=origin + '/#invite=' + raw_token), 201


@app.post('/api/teams/invitations/accept')
@require()
def accept_invite():
    token = label(body().get('token', ''), 100, True)
    user = account()
    with db().transaction():
        invitation = db().execute(
            'DELETE FROM studio.team_invites WHERE token_hash=%s AND email=%s AND expires_at>now() RETURNING team_id,role',
            (digest(token), user['email']),
        ).fetchone()
        if not invitation:
            raise StudioError('The invite has expired or belongs to another email address.', 404, 'invalid_invite')
        db().execute('INSERT INTO studio.team_members VALUES (%s,%s,%s) ON CONFLICT DO NOTHING',
                     (invitation['team_id'], user['id'], invitation['role']))
    return jsonify(ok=True)


@app.route('/api/teams/<uuid:team_id>/members/<uuid:member_id>', methods=['PUT', 'DELETE'])
@require()
def team_member(team_id, member_id):
    with db().transaction():
        membership = team_access(team_id, manager=True)
        if member_id == membership['owner_id']:
            raise StudioError('The owner’s membership cannot be modified.', 403, 'forbidden')
        if request.method == 'DELETE':
            result = db().execute('DELETE FROM studio.team_members WHERE team_id=%s AND account_id=%s', (team_id, member_id))
        else:
            role = body().get('role')
            if role not in ('member', 'manager'):
                raise StudioError('Choose member or manager.')
            result = db().execute('UPDATE studio.team_members SET role=%s WHERE team_id=%s AND account_id=%s', (role, team_id, member_id))
        if not result.rowcount:
            raise StudioError('Member not found.', 404, 'not_found')
    return jsonify(ok=True)


@app.get('/api/roles')
@require(admin=True)
def roles():
    return jsonify(platform=['customer', 'admin'], team=['member', 'manager'])


@app.get('/api/users')
@require(admin=True)
def users():
    limit, offset = pagination()
    return jsonify(db().execute(
        'SELECT id,email,role,disabled,created_at FROM studio.accounts ORDER BY created_at DESC,id LIMIT %s OFFSET %s',
        (limit, offset),
    ).fetchall())


@app.put('/api/users/<uuid:user_id>')
@require(admin=True)
def update_user(user_id):
    data = body()
    role, disabled = data.get('role'), data.get('disabled')
    if role not in ('admin', 'customer') or type(disabled) is not bool:
        raise StudioError('Choose a role and account status.')
    if user_id == account()['id']:
        raise StudioError('Ask another administrator to manage your account.', 409, 'self_modification')
    with db().transaction():
        db().execute('SELECT pg_advisory_xact_lock(284586439)')
        if not db().execute("SELECT 1 FROM studio.accounts WHERE id=%s AND role='admin' AND NOT disabled",
                            (account()['id'],)).fetchone():
            raise StudioError('Your administrator access has changed. Sign in again.', 403, 'forbidden')
        if not db().execute('UPDATE studio.accounts SET role=%s,disabled=%s WHERE id=%s RETURNING id', (role, disabled, user_id)).fetchone():
            raise StudioError('User not found.', 404, 'not_found')
        db().execute('DELETE FROM studio.sessions WHERE account_id=%s', (user_id,))
        audit('update account permissions', str(user_id))
    return jsonify(ok=True)


@app.get('/api/audit')
@require(admin=True)
def audits():
    limit, offset = pagination()
    return jsonify(db().execute(
        'SELECT id,actor_id,action,target,created_at FROM studio.audit ORDER BY id DESC LIMIT %s OFFSET %s', (limit, offset),
    ).fetchall())


def object_store():
    if not BUCKET:
        if PRODUCTION:
            raise StudioError('Object storage is not configured.', 503, 'storage_unavailable')
        return None
    return boto3.client('s3', endpoint_url=os.getenv('S3_ENDPOINT_URL'), region_name=os.getenv('S3_REGION', 'auto'),
                        aws_access_key_id=os.getenv('S3_ACCESS_KEY_ID'), aws_secret_access_key=os.getenv('S3_SECRET_ACCESS_KEY'),
                        config=Config(signature_version='s3v4', connect_timeout=5, read_timeout=20,
                                      s3={'addressing_style': os.getenv('S3_ADDRESSING_STYLE', 'auto')}))


def save_object(store, key, content, mime):
    if store:
        store.put_object(Bucket=BUCKET, Key=key, Body=content, ContentType=mime)
    else:
        LOCAL_MEDIA.mkdir(parents=True, exist_ok=True)
        path = LOCAL_MEDIA / key
        temporary = path.with_suffix('.upload')
        try:
            temporary.write_bytes(content)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def delete_object(store, key):
    if store:
        store.delete_object(Bucket=BUCKET, Key=key)
    else:
        (LOCAL_MEDIA / key).unlink(missing_ok=True)


def validated_media(content, declared, library, optimize):
    if not library and declared == 'application/pdf' and content.startswith(b'%PDF-') and b'%%EOF' in content[-4096:]:
        return content, declared
    if declared in MIME_TYPES.values():
        try:
            with Image.open(io.BytesIO(content)) as image:
                if MIME_TYPES.get(image.format) != declared or image.width * image.height > 24_000_000:
                    raise StudioError('The image type or dimensions are invalid.')
                image.verify()
            if optimize and declared != 'image/gif':
                with Image.open(io.BytesIO(content)) as image:
                    if not getattr(image, 'is_animated', False):
                        from PIL import ImageOps
                        image = ImageOps.exif_transpose(image)
                        image.thumbnail((1920, 1920))
                        out = io.BytesIO()
                        image.save(out, format='WEBP', quality=86, method=4)
                        if len(out.getbuffer()) < len(content):
                            return out.getvalue(), 'image/webp'
            return content, declared
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
            raise StudioError('The image could not be verified.') from None
    if declared in ('video/mp4', 'video/quicktime') and len(content) > 16 and content[4:8] == b'ftyp':
        box_size = int.from_bytes(content[:4], 'big')
        if 16 <= box_size <= len(content) and (b'moov' in content or b'moof' in content):
            return content, declared
    if declared == 'video/webm' and content.startswith(b'\x1a\x45\xdf\xa3') and b'webm' in content[:256]:
        return content, declared
    raise StudioError('Upload genuine PNG, JPEG, GIF, WebP, MP4, MOV or WebM files, or PDF in your workspace.')


def media_json(row):
    return {'id': row['id'].hex, 'name': row['filename'], 'type': row['mime'], 'size': row['size'],
            'url': '/api/media/' + row['id'].hex}


@app.post('/api/uploads')
@app.post('/api/media')
@app.post('/api/storage')
@require()
def upload():
    user = account()
    library = request.path == '/api/media' or request.args.get('scope') == 'library'
    if library and user['role'] != 'admin':
        raise StudioError('Administrator access is required for the media library.', 403, 'forbidden')
    if request.content_length is None or not 0 < request.content_length <= MAX_MEDIA:
        raise StudioError(f'Choose a file up to {MAX_MEDIA / 1_000_000:g} MB.', 413, 'request_too_large')
    rate_limit('upload', str(user['id']), limit=100, seconds=3600)
    from urllib.parse import unquote
    name = label(unquote(request.headers.get('X-Filename', 'upload')), 200, True)
    if any(ord(c) < 32 or c in '/\\' for c in name):
        raise StudioError('Invalid filename.')
    content, mime = validated_media(request.get_data(), request.mimetype, library, request.args.get('optimize') == '1')
    if mime != request.mimetype:
        name = str(Path(name).with_suffix('.webp'))
    key = uuid4().hex
    store = object_store()
    save_object(store, key, content, mime)
    try:
        with db().transaction():
            row = db().execute(
                """INSERT INTO studio.media(id,owner_id,library,object_key,filename,mime,size) VALUES (%s,%s,%s,%s,%s,%s,%s)
                RETURNING id,filename,mime,size""", (UUID(hex=key), user['id'], library, key, name, mime, len(content)),
            ).fetchone()
            if library:
                audit('upload media', key)
    except Exception:
        delete_object(store, key)
        raise
    return jsonify(media_json(row)), 201


@app.get('/api/media')
@require(admin=True)
def library():
    return media_list(True)


@app.get('/api/storage')
@require()
def storage():
    return media_list(False)


def media_list(library_scope):
    limit, offset = pagination()
    rows = db().execute(
        """SELECT id,filename,mime,size FROM studio.media WHERE library=%s AND (%s OR owner_id=%s)
        ORDER BY created_at DESC,id LIMIT %s OFFSET %s""",
        (library_scope, library_scope, account()['id'], limit, offset),
    ).fetchall()
    return jsonify([media_json(row) for row in rows])


@app.route('/api/media/<string:compact_id>', methods=['GET', 'PUT', 'DELETE'])
@app.route('/api/storage/<string:compact_id>', methods=['GET', 'PUT', 'DELETE'])
def media_item(compact_id):
    file_id = identifier(compact_id)
    read = request.method in ('GET', 'HEAD')
    user = account()
    connection = db()
    row = connection.execute('SELECT * FROM studio.media WHERE id=%s', (file_id,)).fetchone()
    admin = user and user['role'] == 'admin'
    if not row or not row['library'] and (not user or user['id'] != row['owner_id']):
        raise StudioError('File not found.', 404, 'not_found')
    if row['library'] and not admin and (not read or not library_reference(file_id, public=True)):
        raise StudioError('File not found.', 404, 'not_found')
    if read:
        as_attachment = request.args.get('download') == '1' or row['mime'] == 'application/pdf'
        return serve_media(row, as_attachment)
    connection.commit()
    with connection.transaction():
        if row['library']:
            site_row(lock=True)
        if request.method == 'PUT':
            name = label(body().get('name', ''), 200, True)
            if any(ord(c) < 32 or c in '/\\' for c in name):
                raise StudioError('Invalid filename.')
            updated = connection.execute('UPDATE studio.media SET filename=%s WHERE id=%s RETURNING id,filename,mime,size',
                                         (name, file_id)).fetchone()
            if not updated:
                raise StudioError('File not found.', 404, 'not_found')
            if row['library']:
                audit('rename media', str(file_id))
            return jsonify(media_json(updated))
        if row['library'] and library_reference(file_id):
            raise StudioError('Remove this media from the platform content first.', 409, 'media_in_use')
        connection.execute('DELETE FROM studio.media WHERE id=%s', (file_id,))
        if row['library']:
            audit('delete media', str(file_id))
    delete_object(object_store(), row['object_key'])
    return jsonify(ok=True)


def serve_media(row, as_attachment):
    store = object_store()
    if store and not PRODUCTION:
        options = {'Range': request.headers['Range']} if request.headers.get('Range') else {}
        remote = store.get_object(Bucket=BUCKET, Key=row['object_key'], **options)
        stream = remote['Body']
        from werkzeug.http import dump_options_header
        result = Response(stream.iter_chunks(65536), status=remote['ResponseMetadata']['HTTPStatusCode'],
                          mimetype=row['mime'])
        result.call_on_close(stream.close)
        result.headers['Accept-Ranges'] = 'bytes'
        result.headers['Content-Length'] = str(remote['ContentLength'])
        if 'ContentRange' in remote:
            result.headers['Content-Range'] = remote['ContentRange']
        if as_attachment:
            result.headers['Content-Disposition'] = dump_options_header('attachment', {
                'filename': re.sub(r'[^a-zA-Z0-9._ -]', '_', row['filename'])})
        return result
    if store:
        from flask import redirect
        from werkzeug.http import dump_options_header
        params = {'Bucket': BUCKET, 'Key': row['object_key'], 'ResponseContentType': row['mime'],
                  'ResponseContentDisposition': dump_options_header('attachment' if as_attachment else 'inline',
                                                                     {'filename': re.sub(r'[^a-zA-Z0-9._ -]', '_', row['filename'])}),
                  'ResponseCacheControl': 'private, no-store'}
        return redirect(store.generate_presigned_url('get_object', Params=params, ExpiresIn=120))
    return send_file(LOCAL_MEDIA / row['object_key'], mimetype=row['mime'], as_attachment=as_attachment,
                     download_name=row['filename'], conditional=True)


@app.post('/api/media/<string:compact_id>/replacement')
@require(admin=True)
def replace_media(compact_id):
    file_id = identifier(compact_id)
    if request.content_length is None or not 0 < request.content_length <= MAX_MEDIA:
        raise StudioError(f'Choose a file up to {MAX_MEDIA / 1_000_000:g} MB.', 413, 'request_too_large')
    rate_limit('upload', str(account()['id']), limit=100, seconds=3600)
    content, mime = validated_media(request.get_data(), request.mimetype, True, False)
    store = object_store()
    key = uuid4().hex
    save_object(store, key, content, mime)
    try:
        with db().transaction():
            site_row(lock=True)
            row = db().execute('SELECT * FROM studio.media WHERE id=%s AND library FOR UPDATE', (file_id,)).fetchone()
            if not row:
                raise StudioError('File not found.', 404, 'not_found')
            if mime != row['mime']:
                raise StudioError('The replacement must use the same media format.')
            updated = db().execute(
                'UPDATE studio.media SET object_key=%s,size=%s WHERE id=%s RETURNING id,filename,mime,size',
                (key, len(content), file_id),
            ).fetchone()
            audit('replace media', str(file_id))
    except Exception:
        delete_object(store, key)
        raise
    try:
        delete_object(store, row['object_key'])
    except (OSError, BotoCoreError, ClientError):
        app.logger.warning('Unable to clean up a superseded storage object.')
    return jsonify(media_json(updated))


@app.get('/api/admin/orders')
@require(admin=True)
def admin_orders():
    limit, offset = pagination()
    rows = db().execute(
        """SELECT o.id,o.currency,o.amount,o.created_at,a.email
        FROM studio.orders o JOIN studio.accounts a ON a.id=o.account_id
        ORDER BY o.created_at DESC,o.id LIMIT %s OFFSET %s""", (limit, offset),
    ).fetchall()
    return jsonify([order_json(row) for row in rows])


def library_reference(file_id, public=False):
    configuration = site_row()['payload']
    if public:
        configuration = public_site(configuration, False)
    return ('"/api/media/' + file_id.hex + '"') in json.dumps(configuration, ensure_ascii=True)


@app.get('/')
def index():
    from html import escape
    template = (ROOT / 'index.html').read_text()
    try:
        site = site_row()['payload'].get('website', {})
    except (StudioError, psycopg.Error):
        site = {}
    title = escape(site.get('title') or 'MerQato Studio')
    description = escape(site.get('description') or 'Your tropical creative workspace')
    return Response(template.replace('<title>MerQato Studio</title>', f'<title>{title}</title>')
                    .replace('content="Your tropical creative workspace"', f'content="{description}"'), mimetype='text/html')


@app.get('/studio.js')
def frontend():
    return send_file(ROOT / 'studio.js', max_age=0)


@app.get('/downloads/<name>')
def download(name):
    directory = os.getenv('STUDIO_DOWNLOAD_DIR')
    if PRODUCTION or not directory or name not in {'MerQato-Studio-Source.zip', 'TEST-RESULTS.md'}:
        raise StudioError('Download not found.', 404, 'not_found')
    path = Path(directory) / name
    if not path.is_file():
        raise StudioError('Download not found.', 404, 'not_found')
    return send_file(path, as_attachment=True)


@app.get('/assets/<name>')
def asset(name):
    if name not in ASSETS:
        raise StudioError('Asset not found.', 404, 'not_found')
    return send_file(ROOT / 'assets' / name, max_age=3600)


def migrate():
    with connect(os.getenv('DATABASE_URL_UNPOOLED') or DATABASE) as connection:
        connection.execute('SELECT pg_advisory_xact_lock(284586438)')
        for migration in sorted((ROOT / 'migrations').glob('*.sql')):
            connection.execute(migration.read_text())
        legacy = connection.execute("SELECT to_regclass('public.records') AS records").fetchone()['records']
        seed = SEED
        if legacy:
            old = connection.execute("SELECT payload FROM public.records WHERE kind='state' AND id='main'").fetchone()
            if old:
                configured = json.loads(old['payload'])
                keys = ('heading', 'subtitle', 'accent', 'currency', 'theme', 'sections')
                seed = {**SEED, **{k: configured[k] for k in keys if k in configured}}
        connection.execute('INSERT INTO studio.site(payload) VALUES (%s) ON CONFLICT (id) DO NOTHING', (Jsonb(seed),))
        from uuid import NAMESPACE_URL, uuid5
        for path in sorted((ROOT / 'studio-guide').glob('**/*.md')):
            name = path.parent.name if path.name == 'SKILL.md' else path.stem
            info = {'name': name, 'description': path.read_text(), 'status': 'draft'}
            connection.execute(
                "INSERT INTO studio.items (id,kind,payload) VALUES (%s,'skills',%s) ON CONFLICT (id) DO NOTHING",
                (uuid5(NAMESPACE_URL, 'merqato-studio/guide/' + name), Jsonb(info)),
            )
    print('Studio schema and seed are ready.')


def bootstrap_admin():
    from getpass import getpass
    email = email_address(os.getenv('STUDIO_ADMIN_EMAIL') or input('Administrator email: '))
    hashed = password(os.getenv('STUDIO_ADMIN_PASSWORD') or getpass('Administrator password: '))
    with connect() as connection:
        row = connection.execute(
            "INSERT INTO studio.accounts(id,email,password,role) VALUES (%s,%s,%s,'admin') ON CONFLICT (email) DO NOTHING RETURNING id",
            (uuid4(), email, hashed),
        ).fetchone()
        if not row:
            raise SystemExit('This email already exists. Use another administrator to update its role.')
    print('Administrator created.')


if __name__ == '__main__':
    if sys.argv[1:] == ['migrate']:
        migrate()
    elif sys.argv[1:] == ['admin']:
        bootstrap_admin()
    else:
        app.run(host=os.getenv('BIND_HOST', '127.0.0.1'), port=int(os.getenv('PORT', '8781')))
