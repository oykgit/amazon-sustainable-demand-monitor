"""Single-operator Streamlit session gate. No network or database access."""
import hashlib
import hmac
import os
import re
import time

TOKEN = 'PHASE51_APP_ACCESS_TOKEN'
SESSION = '_phase51_auth_session'
INPUT = '_phase51_auth_input'
RETRY = '_phase51_auth_retry'
ERROR = '_phase51_auth_error'
MAX_AGE = 8 * 3600
IDLE = 30 * 60


def configured(env):
    return isinstance(env.get(TOKEN), str) and re.fullmatch(r'[0-9a-f]{64}', env[TOKEN]) is not None


def proof(key):
    return hmac.new(bytes.fromhex(key), b'amazon-monitor-app-session-v1', hashlib.sha256).hexdigest()


def clear(state):
    for key in list(state.keys()):
        del state[key]


def valid(state, env, now):
    if not configured(env):
        return False
    try:
        session = state[SESSION]
        issued, last = session['issued'], session['last']
        return (issued <= last <= now and now - issued < MAX_AGE and now - last < IDLE
                and hmac.compare_digest(session['proof'], proof(env[TOKEN])))
    except (KeyError, TypeError, ValueError):
        return False


def login(state, env, now):
    candidate = state.pop(INPUT, '')
    if now < state.get(RETRY, 0):
        state[ERROR] = True
        return False
    if (configured(env) and isinstance(candidate, str) and len(candidate) == 64
            and candidate.isascii() and hmac.compare_digest(candidate, env[TOKEN])):
        clear(state)
        state[SESSION] = {'proof': proof(env[TOKEN]), 'issued': now, 'last': now}
        return True
    clear(state)
    state[RETRY] = now + 5
    state[ERROR] = True
    return False


def require_login(st, env=None, clock=time.monotonic):
    """Must run before any business imports or UI. stop() terminates denied runs."""
    env = os.environ if env is None else env
    state = st.session_state
    now = clock()
    if not configured(env):
        clear(state)
        st.error('Dashboard access is unavailable. Contact the operator.')
        st.stop()
        return False
    if valid(state, env, now):
        state[SESSION] = {**state[SESSION], 'last': now}
        if st.button('Log out', key='_phase51_logout'):
            clear(state)
            st.rerun()
            st.stop()
            return False
        return True
    if SESSION in state:
        clear(state)
    st.title('📦 Amazon Sustainable Demand Monitor')
    st.caption('Private dashboard · Authorized operator access')
    if state.pop(ERROR, False):
        st.error('Access denied. Check your access token or try again shortly.')
    with st.form('_phase51_login_form', clear_on_submit=True):
        st.text_input('Access token', type='password', key=INPUT, max_chars=64)
        st.form_submit_button('Sign in', on_click=lambda: login(state, env, clock()))
    st.stop()
    return False
