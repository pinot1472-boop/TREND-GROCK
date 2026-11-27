import os

TF_SECONDS = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600,
              "2h": 7200, "4h": 14400, "6h": 21600, "8h": 28800, "12h": 43200, "1d": 86400}


def _s(n, d=""):
    return os.getenv(n, d).strip()


def _f(n, d):
    return float(_s(n, str(d)) or d)


def _i(n, d):
    return int(float(_s(n, str(d)) or d))


def _b(n, d):
    return _s(n, str(d)).lower() in ("1", "true", "yes", "si", "sí", "on")


def _l(n, d=""):
    return [x.strip().upper() for x in _s(n, d).split(",") if x.strip()]


def _tfs(raw):
    out = []
    for x in raw.split(","):
        x = x.strip().lower()
        if x in TF_SECONDS and x not in out:
            out.append(x)
    return out or ["4h"]


# ---- BingX / Telegram
BINGX_API_KEY = _s("BINGX_API_KEY")
BINGX_API_SECRET = _s("BINGX_API_SECRET")
BINGX_BASE_URL = _s("BINGX_BASE_URL", "https://open-api.bingx.com").rstrip("/")
HEDGE_MODE = _b("HEDGE_MODE", True)
TG_TOKEN = _s("TELEGRAM_BOT_TOKEN")
TG_CHAT = _s("TELEGRAM_CHAT_ID")

DRY_RUN = _b("DRY_RUN", True)

# ---- escaneo
TIMEFRAMES = _tfs(_s("TIMEFRAMES") or _s("TIMEFRAME", "4h"))
CANDLES = _i("CANDLES", 300)
MIN_QUOTE_VOLUME = _f("MIN_QUOTE_VOLUME", 5_000_000)
EXCLUDE_PREFIX = _l("EXCLUDE_PREFIX", "NCCO,NCSK,NCFX,NCSI")
WHITELIST = _l("WHITELIST")
BLACKLIST = _l("BLACKLIST")
WORKERS = _i("WORKERS", 8)
RATE_PER_SEC = _f("RATE_PER_SEC", 8)
CLOSE_DELAY_SECS = _i("CLOSE_DELAY_SECS", 6)
SIDE_FILTER = _s("SIDE_FILTER", "BOTH").upper()
UNIVERSE_TTL = _i("UNIVERSE_TTL", 600)
SCAN_ON_START = _b("SCAN_ON_START", True)
SIGNAL_LOOKBACK = _i("SIGNAL_LOOKBACK", 1)
MAX_SIGNALS_PER_CYCLE = _i("MAX_SIGNALS_PER_CYCLE", 5)
STATUS_EVERY_MIN = _i("STATUS_EVERY_MIN", 720)

# ---- costes
FEE_PCT = _f("FEE_PCT", 0.05)
SLIP_PCT = _f("SLIP_PCT", 0.03)
MAX_COST_R = _f("MAX_COST_R", 0.25)

# ---- riesgo
RISK_PCT = _f("RISK_PCT", 0.5)
LEVERAGE = _i("LEVERAGE", 3)
MAX_OPEN = _i("MAX_OPEN", 5)
PAPER_MAX_OPEN = _i("PAPER_MAX_OPEN", 0)
SIGNAL_MAX_AGE_SECS = _i("SIGNAL_MAX_AGE_SECS", 900)
MONITOR_SECS = _i("MONITOR_SECS", 30)
MAX_SLIPPAGE_R = _f("MAX_SLIPPAGE_R", 0.15)
MAX_SAME_DIR = _i("MAX_SAME_DIR", 3)
WEEKLY_LOSS_R = _f("WEEKLY_LOSS_R", 6)

STATE_FILE = _s("STATE_FILE", "state.json")

# ---- estrategia v3
STRATEGY = dict(
    name=_s("STRATEGY", "momentum").lower(),
    lookback=_i("MOM_LOOKBACK", 48),
    thr=_f("MOM_THR", 3.0),
    n_break=_i("BREAK_LEN", 20),
    ema_len=_i("EMA_LEN", 100),
    atr_len=_i("ATR_LEN", 14),
    k_stop=_f("K_STOP", 3.0),
    k_trail=_f("K_TRAIL", 3.0),

    # Multi-ventana
    use_multi=_b("USE_MULTI", False),
    multi_lookbacks=_s("MULTI_LOOKBACKS", "24,48,72"),
    multi_min_agree=_i("MULTI_MIN_AGREE", 2),

    # ER
    use_er=_b("USE_ER", False),
    er_len=_i("ER_LEN", 48),
    er_rank_len=_i("ER_RANK_LEN", 250),
    er_pct=_f("ER_PCT", 55.0),

    # Expansión ATR
    use_atr_exp=_b("USE_ATR_EXP", False),
    atr_exp_len=_i("ATR_EXP_LEN", 50),
    atr_exp_mult=_f("ATR_EXP_MULT", 1.05),

    # Volumen
    use_vol=_b("USE_VOL", False),
    vol_len=_i("VOL_LEN", 20),
    vol_z=_f("VOL_Z", 0.5),

    # Cercanía al extremo
    use_near=_b("USE_NEAR", False),
    near_len=_i("NEAR_LEN", 48),
    near_pct=_f("NEAR_PCT", 0.25),

    # Trailing
    use_fast_trail=_b("USE_FAST_TRAIL", False),
    fast_r=_f("FAST_R", 2.0),
    k_fast=_f("K_FAST", 2.0),
    use_adapt_trail=_b("USE_ADAPT_TRAIL", False),
    adapt_r1=_f("ADAPT_R1", 1.5),
    adapt_r2=_f("ADAPT_R2", 3.0),
    k_adapt_min=_f("K_ADAPT_MIN", 1.5),

    # Asimetría cortos
    short_k_stop_mult=_f("SHORT_K_STOP_MULT", 1.0),
)
