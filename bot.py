import os
import sys
import json
# Steady Meridian: variance-aware trend-ride, hard exposure caps.
import time
import math
import logging
import argparse
from datetime import datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo
from urllib import request, parse, error
from pathlib import Path

STATE_FILE = Path(__file__).with_name('bot_state.json')
LOG_FILE = Path(__file__).with_name('bot.log')
NY = ZoneInfo('America/New_York')
UNIVERSE = ['SPY', 'QQQ', 'AAPL', 'NVDA', 'MSFT', 'AMZN']
STOOQ_URL = 'https://stooq.com/q/l/?s=spy.us,qqq.us,aapl.us,nvda.us,msft.us,amzn.us&f=sd2t2ohlcv&h&e=csv'
YAHOO_BASE = 'https://query1.finance.yahoo.com/v8/finance/chart/'
API_BASE = os.getenv('PREDICTED_API_URL', 'https://api.predicted.gg').rstrip('/')
API_KEY = os.getenv('CT_API_KEY', '')
RACE_COMMIT8 = os.getenv('RACE_COMMIT8', '')
EQUITY_START = 100000.0
MAX_TOTAL_EXPOSURE = 0.18
MAX_PER_SYMBOL = 0.04
HARD_STOP_PCT = 0.015
MIN_FILLS_TARGET = 10
TRADING_START = dtime(9, 35)
TRADING_END = dtime(15, 55)
NEW_RISK_CUTOFF = dtime(15, 30)
EXIT_TIME = dtime(16, 5)
FIRST_TRANCHE_END = dtime(10, 5)
FORCE_BUY_TIME = dtime(14, 0)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler(sys.stdout)]
)
log = logging.getLogger()

def load_state():
    if STATE_FILE.exists():
        with open(STATE_FILE) as f:
            return json.load(f)
    return {'counter': 0, 'prices': {s: [] for s in UNIVERSE}, 'first_price': {},
            'entry_price': {}, 'orders_today': 0, 'tranches_done': 0, 'date': ''}

def save_state(st):
    tmp = STATE_FILE.with_suffix('.tmp')
    with open(tmp, 'w') as f:
        json.dump(st, f)
    tmp.replace(STATE_FILE)

def http_json(method, path, body=None, retries=3, backoff=2):
    url = f'{API_BASE}{path}'
    headers = {'Authorization': f'Bearer {API_KEY}', 'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'}
    data = json.dumps(body).encode() if body else None
    for i in range(retries):
        try:
            req = request.Request(url, data=data, headers=headers, method=method)
            with request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode())
        except error.HTTPError as e:
            if e.code >= 500 and i < retries - 1:
                time.sleep(backoff ** i)
                continue
            log.error(f'HTTP {e.code} {method} {path}: {e.read().decode()}')
            raise
        except Exception as e:
            if i < retries - 1:
                time.sleep(backoff ** i)
                continue
            log.error(f'Request failed {method} {path}: {e}')
            raise
    return None

def fetch_stooq():
    try:
        with request.urlopen(request.Request(STOOQ_URL, headers={'User-Agent': 'Mozilla/5.0'}), timeout=10) as resp:
            lines = resp.read().decode().strip().split('\n')
        prices = {}
        for line in lines[1:]:
            parts = line.split(',')
            if len(parts) >= 7:
                sym = parts[0].upper().replace('.US', '')
                close = float(parts[6])
                prices[sym] = close
        return prices
    except Exception as e:
        log.warning(f'Stooq fetch failed: {e}')
        return {}

def fetch_yahoo(symbol):
    try:
        url = f'{YAHOO_BASE}{symbol}?interval=5m&range=1d'
        with request.urlopen(request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=10) as resp:
            data = json.loads(resp.read().decode())
        result = data['chart']['result'][0]
        closes = result['indicators']['quote'][0]['close']
        for c in reversed(closes):
            if c is not None:
                return float(c)
    except Exception as e:
        log.warning(f'Yahoo fetch failed for {symbol}: {e}')
    return None

def get_prices(state):
    prices = fetch_stooq()
    for s in UNIVERSE:
        if s not in prices:
            prices[s] = fetch_yahoo(s)
        if prices.get(s) is not None:
            state['prices'][s].append(prices[s])
            if len(state['prices'][s]) > 78:
                state['prices'][s] = state['prices'][s][-78:]
            if s not in state['first_price']:
                state['first_price'][s] = prices[s]
    return {s: prices.get(s) for s in UNIVERSE}

def get_account():
    try:
        return http_json('GET', '/v1/account')
    except Exception:
        return {'equity': str(EQUITY_START)}

def get_positions():
    try:
        return http_json('GET', '/v1/positions')
    except Exception:
        return []

def place_order(state, symbol, side, qty):
    if qty <= 0:
        return False
    state['counter'] += 1
    cid = f'mf1.{RACE_COMMIT8}.{state["counter"]}'
    body = {'client_order_id': cid, 'symbol': symbol, 'asset_class': 'stock',
            'side': side, 'qty': str(qty), 'type': 'market', 'time_in_force': 'gtc'}
    try:
        http_json('POST', '/v1/orders', body)
        log.info(f'ORDER {cid} {side} {qty} {symbol}')
        state['orders_today'] += 1
        return True
    except Exception as e:
        log.error(f'Order failed {cid}: {e}')
        state['counter'] -= 1
        return False

def compute_signals(prices, state):
    signals = {}
    for s in UNIVERSE:
        hist = state['prices'].get(s, [])
        if len(hist) < 4:
            continue
        first = state['first_price'].get(s, hist[0])
        intraday = (hist[-1] - first) / first
        momentum = (hist[-1] - hist[-4]) / hist[-4]
        signals[s] = {'intraday': intraday, 'momentum': momentum, 'price': hist[-1]}
    return signals

def get_position_info(positions, state):
    pos_map = {}
    for p in positions:
        sym = p.get('symbol')
        qty = float(p.get('qty', 0))
        if qty > 0:
            avg_entry = float(p.get('avg_entry_price', 0))
            if avg_entry > 0:
                state['entry_price'][sym] = avg_entry
            pos_map[sym] = {'qty': qty, 'avg_entry': state['entry_price'].get(sym, avg_entry)}
    return pos_map

def run_cycle(state, once=False):
    now = datetime.now(NY)
    today = now.date().isoformat()
    if state.get('date') != today:
        state.update({'date': today, 'orders_today': 0, 'tranches_done': 0,
                      'first_price': {}, 'entry_price': {}})
    
    if now.weekday() >= 5:
        log.info('Weekend, skipping')
        return False
    
    t = now.time()
    if t < TRADING_START or t > EXIT_TIME:
        if t >= EXIT_TIME:
            log.info('Past exit time, stopping')
            return False
        log.info('Outside trading hours')
        return True
    
    prices = get_prices(state)
    if not any(prices.values()):
        log.warning('No prices available')
        return True
    
    account = get_account()
    equity = float(account.get('equity', EQUITY_START))
    positions = get_positions()
    pos_map = get_position_info(positions, state)
    signals = compute_signals(prices, state)
    
    total_exposure = sum(p['qty'] * signals.get(s, {}).get('price', 0) for s, p in pos_map.items())
    max_exposure = equity * MAX_TOTAL_EXPOSURE
    per_symbol_max = equity * MAX_PER_SYMBOL
    
    spy_trend = signals.get('SPY', {}).get('intraday', 0) > 0 and signals.get('SPY', {}).get('momentum', 0) > 0
    qqq_trend = signals.get('QQQ', {}).get('intraday', 0) > 0 and signals.get('QQQ', {}).get('momentum', 0) > 0
    trend_ok = spy_trend or qqq_trend
    
    for sym, sig in signals.items():
        if sym not in pos_map:
            continue
        pos = pos_map[sym]
        entry = pos['avg_entry']
        if entry > 0:
            drawdown = (sig['price'] - entry) / entry
            if drawdown <= -HARD_STOP_PCT:
                log.info(f'HARD STOP {sym} dd={drawdown:.3f}')
                place_order(state, sym, 'sell', pos['qty'])
                continue
        if sig['intraday'] < 0:
            half = pos['qty'] // 2
            if half > 0:
                log.info(f'SELL HALF {sym} intraday={sig["intraday"]:.3f}')
                place_order(state, sym, 'sell', half)
    
    if t < NEW_RISK_CUTOFF:
        candidates = [(s, sig) for s, sig in signals.items()
                      if s not in pos_map and sig['intraday'] > 0 and sig['momentum'] > 0]
        candidates.sort(key=lambda x: x[1]['momentum'], reverse=True)
        
        if t < FIRST_TRANCHE_END and state['tranches_done'] < 2 and trend_ok:
            for sym, sig in candidates[:5]:
                if total_exposure >= max_exposure:
                    break
                price = sig['price']
                target = min(per_symbol_max, max_exposure - total_exposure)
                qty = int(target // price)
                if qty > 0:
                    place_order(state, sym, 'buy', qty)
                    total_exposure += qty * price
            state['tranches_done'] += 1
        
        if t >= FORCE_BUY_TIME and state['orders_today'] < MIN_FILLS_TARGET:
            for sym, sig in candidates:
                if state['orders_today'] >= MIN_FILLS_TARGET:
                    break
                if total_exposure + sig['price'] <= max_exposure:
                    place_order(state, sym, 'buy', 1)
                    total_exposure += sig['price']
    
    save_state(state)
    return True

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    
    if not API_KEY or not RACE_COMMIT8:
        log.error('Missing CT_API_KEY or RACE_COMMIT8')
        sys.exit(1)
    
    state = load_state()
    log.info('Bot started')
    
    try:
        if args.once:
            run_cycle(state, once=True)
        else:
            while run_cycle(state):
                time.sleep(60)
    except KeyboardInterrupt:
        log.info('Interrupted')
    except Exception as e:
        log.exception(f'Fatal error: {e}')
    finally:
        save_state(state)
        log.info('Bot stopped')

if __name__ == '__main__':
    main()
