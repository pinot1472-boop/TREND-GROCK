"""
Seguimiento de tendencia / momentum con filtros de calidad (v2 - mejorado).

Núcleo original:
  - momentum: primer cierre con |cambio en lookback velas| > thr × ATR
  - donchian: ruptura de máximo/mínimo de N velas + filtro EMA
  - Stop inicial K_STOP × ATR + trailing K_TRAIL × ATR (solo a favor)

Mejoras añadidas (desactivadas por defecto = misma lógica original):
  1. Filtro Efficiency Ratio (Kaufman) por percentil propio del activo
  2. Filtro de expansión de volatilidad (ATR actual > media de ATR)
  3. Trailing rápido opcional después de +X R

advance()/stop_hit()/ratchet() se comparten entre backtest, papel y real.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

import indicators as ind


@dataclass
class Params:
    name: str = "momentum"      # momentum | donchian
    lookback: int = 48          # momentum
    thr: float = 3.0            # momentum
    n_break: int = 20
    ema_len: int = 100
    atr_len: int = 14
    k_stop: float = 3.0
    k_trail: float = 3.0

    # --- Nuevos filtros (v2) ---
    use_er: bool = False            # Filtro Kaufman Efficiency Ratio
    er_len: int = 48                # ventana del ER (normalmente = lookback)
    er_rank_len: int = 250          # ventana para el percentil
    er_pct: float = 55.0            # percentil mínimo (0-100)

    use_atr_exp: bool = False       # Solo operar en expansión de volatilidad
    atr_exp_len: int = 50           # SMA del ATR
    atr_exp_mult: float = 1.05      # ATR actual > SMA × este valor

    use_fast_trail: bool = False    # Trailing más agresivo después de +X R
    fast_r: float = 2.0             # a partir de este R
    k_fast: float = 2.0             # multiplicador rápido

    @property
    def warmup(self):
        base = max(self.lookback + self.atr_len * 3, 250) if self.name == "momentum" else \
               max(self.n_break + 1, self.ema_len * 2, self.atr_len * 3)
        if self.use_er:
            base = max(base, self.er_rank_len + self.er_len + 10)
        if self.use_atr_exp:
            base = max(base, self.atr_exp_len + self.atr_len + 5)
        return base


def cost_r(entry, sl, fee_pct, slip_pct):
    """Coste ida y vuelta (comision + deslizamiento, ambos lados) en R."""
    risk = abs(entry - sl)
    if risk <= 0:
        return float("inf")
    return 2.0 * (fee_pct + slip_pct) / 100.0 * entry / risk


def atr_values(df, n):
    return ind.atr(pd.Series(df["high"].values), pd.Series(df["low"].values), pd.Series(df["close"].values), n).values


def efficiency_ratio(close, length):
    """Kaufman Efficiency Ratio: |net move| / sum(|bar moves|)."""
    c = pd.Series(close)
    net = (c - c.shift(length)).abs()
    path = c.diff().abs().rolling(length).sum()
    er = net / path.replace(0, np.nan)
    return er.values


def run_momentum(df, p):
    """Momentum + filtros opcionales de calidad."""
    c = df["close"].values
    n = len(df)
    atr = atr_values(df, p.atr_len)
    ret = (pd.Series(c) - pd.Series(c).shift(p.lookback)).values / np.where(atr > 0, atr, np.nan)

    # Filtros opcionales
    er = efficiency_ratio(c, p.er_len) if p.use_er else None
    er_rank = None
    if p.use_er and er is not None:
        er_rank = pd.Series(er).rolling(p.er_rank_len).apply(
            lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100 if len(x.dropna()) > 10 else np.nan, raw=False
        ).values

    atr_sma = None
    if p.use_atr_exp:
        atr_sma = pd.Series(atr).rolling(p.atr_exp_len).mean().values

    signals = []
    for i in range(max(p.warmup, p.lookback + 1), n):
        a, r1, r0 = atr[i], ret[i], ret[i - 1]
        if np.isnan(a) or a <= 0 or np.isnan(r1):
            continue

        # Señal base de momentum
        if r1 > p.thr and not (r0 > p.thr):
            d = 1
        elif r1 < -p.thr and not (r0 < -p.thr):
            d = -1
        else:
            continue

        # --- Filtro ER (percentil) ---
        if p.use_er and er_rank is not None:
            if np.isnan(er_rank[i]) or er_rank[i] < p.er_pct:
                continue

        # --- Filtro expansión de ATR ---
        if p.use_atr_exp and atr_sma is not None:
            if np.isnan(atr_sma[i]) or a < atr_sma[i] * p.atr_exp_mult:
                continue

        sl = c[i] - d * p.k_stop * a
        signals.append(dict(
            dir=d, entry=float(c[i]), sl=float(sl), atr=float(a),
            brk=float(abs(r1)), bar=i, k_trail=p.k_trail, ema=float("nan")
        ))
    return dict(signals=signals, n=n, close=float(c[-1]), atr=atr, atr_last=float(atr[-1]) if n else float("nan"))


def run_trend(df, p):
    """Donchian + filtros opcionales (misma lógica de filtros que momentum)."""
    if p.name == "momentum":
        return run_momentum(df, p)

    h, l, c = df["high"].values, df["low"].values, df["close"].values
    n = len(df)
    sc = pd.Series(c)
    atr = atr_values(df, p.atr_len)
    ema = sc.ewm(span=p.ema_len, adjust=False).mean().values
    hh = pd.Series(h).rolling(p.n_break).max().shift(1).values
    ll = pd.Series(l).rolling(p.n_break).min().shift(1).values

    er = efficiency_ratio(c, p.er_len) if p.use_er else None
    er_rank = None
    if p.use_er and er is not None:
        er_rank = pd.Series(er).rolling(p.er_rank_len).apply(
            lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100 if len(x.dropna()) > 10 else np.nan, raw=False
        ).values

    atr_sma = None
    if p.use_atr_exp:
        atr_sma = pd.Series(atr).rolling(p.atr_exp_len).mean().values

    signals = []
    for i in range(p.warmup, n):
        a = atr[i]
        if np.isnan(a) or a <= 0 or np.isnan(hh[i]) or np.isnan(ll[i]):
            continue
        if c[i] > hh[i] and c[i] > ema[i]:
            d, brk = 1, (c[i] - hh[i]) / a
        elif c[i] < ll[i] and c[i] < ema[i]:
            d, brk = -1, (ll[i] - c[i]) / a
        else:
            continue

        if p.use_er and er_rank is not None:
            if np.isnan(er_rank[i]) or er_rank[i] < p.er_pct:
                continue
        if p.use_atr_exp and atr_sma is not None:
            if np.isnan(atr_sma[i]) or a < atr_sma[i] * p.atr_exp_mult:
                continue

        sl = c[i] - d * p.k_stop * a
        signals.append(dict(
            dir=d, entry=float(c[i]), sl=float(sl), atr=float(a),
            brk=float(brk), bar=i, k_trail=p.k_trail, ema=float(ema[i])
        ))
    return dict(signals=signals, n=n, close=float(c[-1]), atr=atr, atr_last=float(atr[-1]) if n else float("nan"))


# ---------------------------------------------------------------- gestión de la operación (una sola regla para todo)
def new_trade(entry, sl, d, k_trail):
    return dict(dir=d, entry=entry, risk=abs(entry - sl), stop=sl, stop0=sl, ext=entry,
                k=k_trail, bars=0, moved=False)


def stop_hit(tr, o, h, l):
    """Precio de salida si esta vela toca el stop vigente."""
    if tr["dir"] == 1:
        return min(tr["stop"], o) if l <= tr["stop"] else None
    return max(tr["stop"], o) if h >= tr["stop"] else None


def ratchet(tr, h, l, a, p=None):
    """Actualiza el extremo y sube/baja el stop. Soporta trailing rápido si p.use_fast_trail."""
    old = tr["stop"]
    k = tr["k"]
    if p is not None and getattr(p, "use_fast_trail", False):
        r_ext = tr["dir"] * (tr["ext"] - tr["entry"]) / tr["risk"] if tr["risk"] > 0 else 0
        if r_ext >= p.fast_r:
            k = p.k_fast

    if tr["dir"] == 1:
        tr["ext"] = max(tr["ext"], h)
        tr["stop"] = max(tr["stop"], tr["ext"] - k * a)
    else:
        tr["ext"] = min(tr["ext"], l)
        tr["stop"] = min(tr["stop"], tr["ext"] + k * a)
    if tr["stop"] != old:
        tr["moved"] = True


def advance(tr, o, h, l, a, p=None):
    """Procesa UNA vela cerrada posterior a la entrada. Devuelve el precio de salida o None."""
    px = stop_hit(tr, o, h, l)
    tr["bars"] += 1
    if px is None:
        ratchet(tr, h, l, a, p)
    return px


def result_r(tr, exit_px):
    return tr["dir"] * (exit_px - tr["entry"]) / tr["risk"] if tr["risk"] > 0 else 0.0
