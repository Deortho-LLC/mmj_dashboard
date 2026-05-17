#!/usr/bin/env python3
"""
MMJ Dashboard — Florida Medical Marijuana Patient Portal Dashboard
Runs on localhost:5050 only. Nothing leaves the local machine.
"""

import os
import json
import threading
import logging
import re
import requests
from datetime import datetime
from pathlib import Path
from typing import Optional

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, jsonify
)
from cryptography.fernet import Fernet

# ── Config ─────────────────────────────────────────────────────────────────────

OMMU_BASE_API = 'https://mmuregistry.flhealth.gov/wapi/api'
OMMU_LOGIN_URL = 'https://mmuregistry.flhealth.gov/Public/LogIn'
OMMU_UA = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
           '(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36')

BASE_DIR   = Path(__file__).parent
DATA_DIR   = BASE_DIR / 'data'
CREDS_FILE  = DATA_DIR / 'creds.enc'
KEY_FILE    = DATA_DIR / 'local.key'
CACHE_FILE  = DATA_DIR / 'cache.json'
VISITS_FILE = DATA_DIR / 'visits.json'

app = Flask(__name__)
app.secret_key = os.urandom(24)

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger(__name__)

# ── Global state (single-user local app) ───────────────────────────────────────

_lock   = threading.Lock()
_status = {
    'running': False,
    'message': 'Click Refresh to load latest data.',
    'last_run': None,
}
_data = {
    'limits': {
        'Flower':       {'used': 0.0, 'total': 2.5,  'unit': 'oz'},
        'Edibles':      {'used': 0,   'total': 200,   'unit': 'mg'},
        'Tinctures':    {'used': 0,   'total': 800,   'unit': 'mg'},
        'Concentrates': {'used': 0.0, 'total': 1.0,   'unit': 'g'},
    },
    'card':       {'expiration': None, 'days_remaining': None, 'number': None},
    'purchases':  [],
    'dispensaries': [],
    'deals':      [],
}

# ── Credential helpers ─────────────────────────────────────────────────────────

def _ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _get_key() -> bytes:
    _ensure_data_dir()
    if KEY_FILE.exists():
        return KEY_FILE.read_bytes()
    key = Fernet.generate_key()
    KEY_FILE.write_bytes(key)
    os.chmod(KEY_FILE, 0o600)
    return key


def save_creds(username: str, password: str):
    fernet    = Fernet(_get_key())
    payload   = json.dumps({'username': username, 'password': password}).encode()
    encrypted = fernet.encrypt(payload)
    _ensure_data_dir()
    CREDS_FILE.write_bytes(encrypted)
    os.chmod(CREDS_FILE, 0o600)


def load_creds() -> Optional[dict]:
    if not CREDS_FILE.exists() or not KEY_FILE.exists():
        return None
    try:
        return json.loads(Fernet(KEY_FILE.read_bytes()).decrypt(CREDS_FILE.read_bytes()))
    except Exception:
        return None

# ── Cache helpers ──────────────────────────────────────────────────────────────

def _save_cache(data: dict):
    try:
        _ensure_data_dir()
        CACHE_FILE.write_text(json.dumps(data, default=str))
    except Exception as e:
        log.warning(f'Cache save failed: {e}')


def _load_cache() -> Optional[dict]:
    try:
        if CACHE_FILE.exists():
            return json.loads(CACHE_FILE.read_text())
    except Exception as e:
        log.warning(f'Cache load failed: {e}')
    return None

# ── Status helper ──────────────────────────────────────────────────────────────

def _set_status(running: bool, message: str):
    with _lock:
        _status['running'] = running
        _status['message'] = message
        if not running:
            _status['last_run'] = datetime.now().isoformat()

# ── Dispensary registry ────────────────────────────────────────────────────────

DISPENSARIES = {
    'Trulieve':    'https://www.trulieve.com/deals?state=florida',
    'Surterra':    'https://www.surterra.com/specials',
    'Curaleaf':    'https://curaleaf.com/shop/florida/specials',
    'Liberty':     'https://www.libertyhealthsciences.com/specials?state=fl',
    'Fluent':      'https://getfluent.com/florida/deals',
    'MUV':         'https://www.muv.com/specials',
    'AltMed':      'https://altmedflorida.com/specials',
    'Cookies':     'https://cookiescannabis.com/stores/florida',
    'Jungle Boys': 'https://jungleboysdispensary.com/deals',
}

# Legacy alias used by deal scraper (all 9)
DISPENSARY_URLS = dict(DISPENSARIES)

# Age-gate / state-selection cookies injected before loading any deals page
_AGE_GATE_COOKIES = [
    # Trulieve
    {'name': 'ageVerified',   'value': 'true', 'domain': '.trulieve.com',               'path': '/'},
    {'name': 'state',         'value': 'FL',   'domain': '.trulieve.com',               'path': '/'},
    # Surterra
    {'name': 'ageVerified',   'value': 'true', 'domain': '.surterra.com',               'path': '/'},
    {'name': 'selectedState', 'value': 'FL',   'domain': '.surterra.com',               'path': '/'},
    # Curaleaf
    {'name': 'ageVerified',   'value': 'true', 'domain': '.curaleaf.com',               'path': '/'},
    {'name': 'userState',     'value': 'FL',   'domain': '.curaleaf.com',               'path': '/'},
    # Liberty
    {'name': 'ageVerified',   'value': 'true', 'domain': '.libertyhealthsciences.com',  'path': '/'},
    {'name': 'state',         'value': 'FL',   'domain': '.libertyhealthsciences.com',  'path': '/'},
    # Fluent
    {'name': 'ageVerified',   'value': 'true', 'domain': '.getfluent.com',              'path': '/'},
    {'name': 'state',         'value': 'FL',   'domain': '.getfluent.com',              'path': '/'},
    # MUV
    {'name': 'ageVerified',   'value': 'true', 'domain': '.muv.com',                   'path': '/'},
    {'name': 'state',         'value': 'FL',   'domain': '.muv.com',                   'path': '/'},
    # AltMed
    {'name': 'ageVerified',   'value': 'true', 'domain': '.altmedflorida.com',          'path': '/'},
    # Cookies Cannabis
    {'name': 'ageVerified',   'value': 'true', 'domain': '.cookiescannabis.com',        'path': '/'},
    {'name': 'state',         'value': 'FL',   'domain': '.cookiescannabis.com',        'path': '/'},
    # Jungle Boys
    {'name': 'ageVerified',   'value': 'true', 'domain': '.jungleboysdispensary.com',  'path': '/'},
    {'name': 'state',         'value': 'FL',   'domain': '.jungleboysdispensary.com',  'path': '/'},
]

# ── Visit log helpers ──────────────────────────────────────────────────────────

def _load_visits() -> dict:
    try:
        if VISITS_FILE.exists():
            return json.loads(VISITS_FILE.read_text())
    except Exception:
        pass
    return {}


def _save_visit(dispensary: str) -> dict:
    """Record a check-in and return the updated entry for that dispensary."""
    visits = _load_visits()
    now    = datetime.now()
    entry  = {'date': now.strftime('%Y-%m-%d'),
               'time': now.strftime('%I:%M %p'),
               'iso':  now.isoformat()}
    visits.setdefault(dispensary, []).insert(0, entry)
    visits[dispensary] = visits[dispensary][:50]       # keep last 50 per dispensary
    _ensure_data_dir()
    VISITS_FILE.write_text(json.dumps(visits, indent=2))
    return entry

# ── OMMU API client ────────────────────────────────────────────────────────────

def _ommu_login(username: str, password: str) -> requests.Session:
    """
    Log in to the OMMU portal via form POST and return an authenticated session.
    Playwright handles the login page in-browser (for reCAPTCHA); once the auth
    cookie is in hand we switch to plain requests for all API calls.
    """
    from playwright.sync_api import sync_playwright
    from bs4 import BeautifulSoup

    _set_status(True, 'Logging in to OMMU portal…')

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
        ctx = browser.new_context(user_agent=OMMU_UA)
        pg  = ctx.new_page()

        pg.goto(OMMU_LOGIN_URL, timeout=30_000)
        pg.wait_for_load_state('networkidle', timeout=20_000)
        pg.fill('#LoginId', username, timeout=5_000)
        pg.fill('#password', password, timeout=5_000)
        pg.wait_for_timeout(5_000)   # let reCAPTCHA initialise
        pg.click('#login-submit', timeout=5_000)

        try:
            pg.wait_for_url(lambda u: 'LogIn' not in u and 'login' not in u.lower(),
                            timeout=30_000)
        except Exception:
            pass
        pg.wait_for_load_state('networkidle', timeout=20_000)

        current_url = pg.url
        log.info(f'URL after login: {current_url}')

        if 'LogIn' in current_url or 'login' in current_url.lower():
            (DATA_DIR / 'debug_login_failed.html').write_text(pg.content(), encoding='utf-8')
            browser.close()
            raise Exception(f'Login failed — still on login page: {current_url}')

        pw_cookies = ctx.cookies()
        browser.close()

    sess = requests.Session()
    sess.headers.update({
        'User-Agent': OMMU_UA,
        'Accept': 'application/json, text/plain, */*',
        'Referer': 'https://mmuregistry.flhealth.gov/',
        'X-Requested-With': 'XMLHttpRequest',
    })
    for c in pw_cookies:
        sess.cookies.set(c['name'], c['value'], domain=c['domain'].lstrip('.'))

    log.info('OMMU login successful; switching to direct API calls')
    return sess


def _fetch_ommu_data(sess: requests.Session) -> dict:
    """Call OMMU API endpoints and return responses keyed by URL."""

    def api_get(path: str):
        url  = f'{OMMU_BASE_API}/{path}'
        resp = sess.get(url, timeout=15)
        resp.raise_for_status()
        body = resp.json()
        log.info(f'API {resp.status_code}: {path}')
        return url, body

    responses: dict = {}

    url, body = api_get('Security/CurrentUser')
    responses[url] = body

    patient_id = (body.get('data') or {}).get('patientIdEncrypted')
    if not patient_id:
        raise Exception('patientIdEncrypted missing from Security/CurrentUser')
    log.info(f'patientIdEncrypted: {patient_id[:20]}…')

    for path in [
        'Application/patient',
        f'Patient/{patient_id}/false',
        f'Patient/{patient_id}/OrderRouteInformation',
        f'Patient/{patient_id}/Orders?skip=0&take=10&sortValue=orderStatus&sortOrder=asc',
    ]:
        url, body = api_get(path)
        responses[url] = body

    return responses


# ── OMMU Scraper ───────────────────────────────────────────────────────────────

def scrape_all(username: str, password: str):
    global _data
    _set_status(True, 'Starting…')

    try:
        from playwright.sync_api import sync_playwright

        # ── OMMU patient data via direct API ────────────────────────────────
        sess         = _ommu_login(username, password)
        _set_status(True, 'Fetching patient data…')
        api_responses = _fetch_ommu_data(sess)

        (DATA_DIR / 'debug_api.json').write_text(
            json.dumps(api_responses, indent=2, default=str), encoding='utf-8')
        log.info(f'Saved {len(api_responses)} API responses')

        parsed = {
            'limits': {}, 'card': {'expiration': None, 'days_remaining': None, 'number': None},
            'purchases': [], 'dispensaries': [], 'deals': [],
        }
        _merge_api_data(parsed, api_responses)

        # ── Dispensary deals (still requires Playwright) ─────────────────
        _set_status(True, 'Fetching dispensary deals…')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(user_agent=OMMU_UA, viewport={'width': 1280, 'height': 800})
            parsed['deals'] = _scrape_deals(ctx)
            browser.close()

        with _lock:
            _data.update(parsed)

        _save_cache(_data)
        now = datetime.now()
        _set_status(False, f'Updated {now.strftime("%I:%M %p")} on {now.strftime("%b %d")}')

    except ImportError:
        _set_status(False, 'Playwright not installed — run setup.sh first.')
    except Exception as e:
        log.exception('Scrape failed')
        _set_status(False, f'Error: {str(e)[:150]}')


def _parse_amount_str(s: str):
    """Parse '10,736 mg' or '0.227 oz' → (float, unit_str)."""
    if not s:
        return 0.0, 'mg'
    s = str(s).strip()
    m = re.match(r'^([\d,]+\.?\d*)\s*(.*)$', s)
    if m:
        try:
            return float(m.group(1).replace(',', '')), m.group(2).strip()
        except ValueError:
            pass
    return 0.0, 'mg'


def _merge_api_data(parsed: dict, api_responses: dict):
    """
    Parse structured data from captured mmuregistry.flhealth.gov API responses.
    Field names discovered from real portal API calls.
    """
    ROUTE_ICONS = {
        'Smoking': '🚬', 'Inhalation': '💨', 'Edibles': '🍬',
        'Oral': '💧', 'Sublingual': '🫦', 'Topical': '🧴',
    }

    for url, body in api_responses.items():
        if not isinstance(body, dict):
            continue
        data = body.get('data')
        if data is None:
            continue

        # ── Card expiration (/wapi/api/Application/patient) ──────────────
        if '/Application/patient' in url and isinstance(data, dict):
            exp_raw = data.get('expirationDate')
            if exp_raw:
                try:
                    exp = datetime.strptime(str(exp_raw)[:19], '%Y-%m-%dT%H:%M:%S')
                    parsed['card']['expiration']    = exp.strftime('%B %-d, %Y')
                    parsed['card']['days_remaining'] = (exp - datetime.now()).days
                    log.info(f'Card expiration: {parsed["card"]["expiration"]}')
                except ValueError:
                    pass

        # ── Patient profile (/wapi/api/Patient/{id}/false or /true) ──────
        if '/Patient/' in url and isinstance(data, dict) and 'cardIdNumber' in data:
            parsed['card']['number'] = data.get('cardIdNumber')
            log.info(f'Card ID: {parsed["card"]["number"]}')

        # ── Purchase limits (/wapi/api/Patient/{id}/OrderRouteInformation) ─
        if 'OrderRouteInformation' in url and isinstance(data, list):
            parsed['limits'] = {}
            for route_obj in data:
                route = route_obj.get('route', 'Unknown')
                icon  = ROUTE_ICONS.get(route, '🌿')

                # Prefer Medical Marijuana; fall back to Low-THC; then smoking
                for product_key in ('medicalMarijuana', 'lowTHC', 'smoking'):
                    info = route_obj.get(product_key)
                    if not info:
                        continue
                    total_str = info.get('totalAmountOrdered', '0')
                    disp_str  = info.get('dispensableAmount',  '0')
                    total, unit = _parse_amount_str(total_str)
                    disp, _     = _parse_amount_str(disp_str)
                    if total > 0:
                        parsed['limits'][route] = {
                            'used':  round(total - disp, 4),
                            'total': total,
                            'unit':  unit,
                            'icon':  icon,
                            'dispensable': disp,
                        }
                        log.info(f'Limit {route}: {disp} / {total} {unit} remaining')
                        break

        # ── Prescription order history (/wapi/api/Patient/{id}/Orders) ──
        if '/Orders' in url and isinstance(data, dict) and 'orders' in data:
            orders = data['orders']
            parsed['purchases'] = []
            parsed['order_total'] = data.get('totalCount', len(orders))
            for o in orders[:20]:
                start = o.get('startDate', '')[:10]
                end   = o.get('endDate',   '')[:10]
                parsed['purchases'].append({
                    'Order Type': o.get('orderType', ''),
                    'Status':     o.get('orderStatus', ''),
                    'Start':      start,
                    'End':        end,
                    'Days':       str(o.get('days', '')),
                    'Physician':  o.get('physicianName', ''),
                })
            log.info(f'Order history: {len(parsed["purchases"])} of {parsed["order_total"]} orders')


def _scrape_deals(ctx) -> list:
    from bs4 import BeautifulSoup
    deals = []

    for name, url in DISPENSARY_URLS.items():
        try:
            pg = ctx.new_page()
            pg.goto(url, timeout=15_000)
            pg.wait_for_load_state('networkidle', timeout=10_000)
            soup = BeautifulSoup(pg.content(), 'html.parser')
            pg.close()

            found = []
            for sel in [
                '[class*="deal-card"]', '[class*="promo-card"]',
                '[class*="deal-item"]', '[class*="deal"]',
                '[class*="promo"]',     '[class*="offer"]',
                '[class*="coupon"]',    '[class*="discount"]',
            ]:
                items = soup.select(sel)
                if items:
                    for item in items[:4]:
                        t = item.get_text(' ', strip=True)[:200]
                        if len(t) > 15:
                            found.append(t)
                    if found:
                        break

            if not found:
                keywords = ('% off', 'save', 'free', 'deal', 'special', 'bogo', 'discount')
                for tag in soup.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'li'])[:60]:
                    t = tag.get_text(strip=True)
                    if len(t) > 20 and any(kw in t.lower() for kw in keywords):
                        found.append(t[:200])
                        if len(found) >= 3:
                            break

            if found:
                for t in found:
                    deals.append({'dispensary': name, 'deal': t, 'url': url})
            else:
                deals.append({'dispensary': name, 'deal': 'Visit site for current deals.', 'url': url})

        except Exception as e:
            log.warning(f'Deals scrape failed for {name}: {e}')
            deals.append({'dispensary': name, 'deal': 'Unable to load deals.', 'url': url})

    return deals

# ── Flask routes ───────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return redirect(url_for('dashboard') if load_creds() else url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        u = request.form.get('username', '').strip()
        p = request.form.get('password', '')
        if u and p:
            save_creds(u, p)
            session['auth'] = True
            threading.Thread(target=scrape_all, args=(u, p), daemon=True).start()
            return redirect(url_for('dashboard'))
        error = 'Username and password are required.'

    pre = load_creds()
    return render_template('login.html', error=error,
                            pre_username=pre['username'] if pre else '')


@app.route('/dashboard')
def dashboard():
    creds = load_creds()
    if not creds:
        return redirect(url_for('login'))
    session['auth'] = True
    with _lock:
        data   = dict(_data)
        status = dict(_status)
    visits = _load_visits()
    return render_template('dashboard.html', data=data, status=status,
                            username=creds['username'],
                            dispensaries=DISPENSARIES,
                            visits=visits,
                            today=datetime.now().strftime('%Y-%m-%d'))


@app.route('/checkin', methods=['POST'])
def checkin():
    creds = load_creds()
    if not creds:
        return jsonify({'error': 'Not authenticated'}), 401
    dispensary = request.json.get('dispensary', '').strip()
    if not dispensary or dispensary not in DISPENSARIES:
        return jsonify({'error': 'Unknown dispensary'}), 400
    entry = _save_visit(dispensary)
    log.info(f'Check-in: {dispensary} at {entry["time"]}')
    return jsonify({'ok': True, 'dispensary': dispensary, 'entry': entry})


@app.route('/visits')
def visits_api():
    creds = load_creds()
    if not creds:
        return jsonify({'error': 'Not authenticated'}), 401
    return jsonify(_load_visits())


@app.route('/refresh', methods=['POST'])
def refresh():
    creds = load_creds()
    if not creds:
        return jsonify({'error': 'Not authenticated'}), 401
    with _lock:
        already = _status['running']
    if already:
        return jsonify({'message': 'Already running'})
    threading.Thread(target=scrape_all,
                     args=(creds['username'], creds['password']),
                     daemon=True).start()
    return jsonify({'message': 'Scrape started'})


@app.route('/status')
def status_api():
    with _lock:
        return jsonify(dict(_status))


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ── Startup ────────────────────────────────────────────────────────────────────

def _startup():
    _ensure_data_dir()
    cached = _load_cache()
    if cached:
        global _data
        with _lock:
            _data.update(cached)
        _status['message'] = 'Showing cached data — click Refresh to update.'
        log.info('Loaded cached dashboard data.')


if __name__ == '__main__':
    _startup()
    print('\n  MMJ Dashboard  →  http://localhost:5050\n')
    app.run(host='127.0.0.1', port=5050, debug=False, threaded=True)
