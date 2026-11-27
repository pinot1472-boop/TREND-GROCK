"""
Momentum ATR Trend v3 · mejorado

Núcleo:
  - momentum: primer cierre con |cambio en lookback| > thr × ATR
  - donchian: ruptura Donchian + EMA
  - Stop inicial K_STOP × ATR + trailing solo a favor

Mejoras v3 (todas desactivadas por defecto = comportamiento original):
  1. Multi-ventana de momentum (acuerdo de varios lookbacks)
  2. Kaufman Efficiency Ratio por percentil propio del activo
  3. Expansión de volatilidad (ATR > SMA ATR)
  4. Volume z-score (volumen relativo)
  5. Cercanía al extremo (precio cerca del high/low de N velas)
  6. Trailing rápido tras +X R
  7. Trailing adaptativo (se aprieta con el R favorable)
  8. Riesgo asimétrico en cortos (k_stop mayor)

advance / ratchet / stop_hit se comparten entre backtest, papel y real.
"""
from dataclasses import dataclass, field
from typing import List

import numpy as np
import pandas as pd

import indicators as ind


@dataclass
class Params:
    name: str = "momentum"          # momentum | donchian
    lookback: int = 48
    thr: float = 3.0
    n_break: int = 20
    ema_len: int = 100
    atr_len: int = 14
    k_stop: float = 3.0
    k_trail: float = 3.0

    # --- Multi-ventana ---
    use_multi: bool = False
    multi_lookbacks: str = "24,48,72"   # se parsea a lista
    multi_min_agree: int = 2            # mínimo de ventanas que deben coincidir

    # --- ER ---
    use_er: bool = False
    er_len: int = 48
    er_rank_len: int = 250
    er_pct: float = 55.0

    # --- Expansión ATR ---
    use_atr_exp: bool = False
    atr_exp_len: int = 50
    atr_exp_mult: float = 1.05

    # --- Volumen ---
    use_vol: bool = False
    vol_len: int = 20
    vol_z: float = 0.5                  # z-score mínimo del volumen

    # --- Cercanía al extremo ---
    use_near: bool = False
    near_len: int = 48
    near_pct: float = 0.25              # debe estar en el 25% superior/inferior del rango

    # --- Trailing ---
    use_fast_trail: bool = False
    fast_r: float = 2.0
    k_fast: float = 2.0
    use_adapt_trail: bool = False       # aprieta el trailing según R favorable
    adapt_r1: float = 1.5               # a partir de este R empieza a apretar
    adapt_r2: float = 3.0               # a este R usa k mínimo
    k_adapt_min: float = 1.5

    # --- Asimetría cortos ---
    short_k_stop_mult: float = 1.0      # >1 = stops más anchos en cortos (menos tamaño)

    def multi_lbs(self) -> List[int]:
        try:
            return [int(x.strip()) for x in self.multi_lookbacks.split(",") if x.strip()]
        except Exception:
            return [self.lookback]

    @property
    def warmup(self):
        lbs = self.multi_lbs() if self.use_multi else [self.lookback]
        base = max(max(lbs) + self.atr_len * 3, 250) if self.name == "momentum" else \
               max(self.n_break + 1, self.ema_len * 2, self.atr_len * 3)
        if self.use_er:
            base = max(base, self.er_rank_len + self.er_len + 10)
        if self.use_atr_exp:
            base = max(base, self.atr_exp_len + self.atr_len + 5)
        if self.use_vol:
            base = max(base, self.vol_len + 5)
        if self.use_near:
            base = max(base, self.near_len + 5)
        return base


def cost_r(entry, sl, fee_pct, slip_pct):
    risk = abs(entry - sl)
    if risk <= 0:
        return float("inf")
    return 2.0 * (fee_pct + slip_pct) / 100.0 * entry / risk


def atr_values(df, n):
    return ind.atr(pd.Series(df["high"].values), pd.Series(df["low"].values),
                   pd.Series(df["close"].values), n).values


def efficiency_ratio(close, length):
    c = pd.Series(close)
    net = (c - c.shift(length)).abs()
    path = c.diff().abs().rolling(length).sum()
    return (net / path.replace(0, np.nan)).values


def volume_zscore(vol, length):
    v = pd.Series(vol)
    mu = v.rolling(length).mean()
    sd = v.rolling(length).std()
    return ((v - mu) / sd.replace(0, np.nan)).values


def _er_rank(er, rank_len):
    return pd.Series(er).rolling(rank_len).apply(
        lambda x: pd.Series(x).rank(pct=True).iloc[-1] * 100 if len(x.dropna()) > 10 else np.nan,
        raw=False
    ).values


def run_momentum(df, p: Params):
    c = df["close"].values
    h = df["high"].values
    l = df["low"].values
    vol = df["volume"].values if "volume" in df.columns else np.ones(len(c))
    n = len(df)
    atr = atr_values(df, p.atr_len)

    # Momentum principal
    ret = (pd.Series(c) - pd.Series(c).shift(p.lookback)).values / np.where(atr > 0, atr, np.nan)

    # Multi-ventana
    multi_rets = {}
    if p.use_multi:
        for lb in p.multi_lbs():
            multi_rets[lb] = (pd.Series(c) - pd.Series(c).shift(lb)).values / np.where(atr > 0, atr, np.nan)

    # Filtros precalculados
    er_rank = None
    if p.use_er:
        er = efficiency_ratio(c, p.er_len)
        er_rank = _er_rank(er, p.er_rank_len)

    atr_sma = pd.Series(atr).rolling(p.atr_exp_len).mean().values if p.use_atr_exp else None
    vol_z = volume_zscore(vol, p.vol_len) if p.use_vol else None

    hh_near = pd.Series(h).rolling(p.near_len).max().values if p.use_near else None
    ll_near = pd.Series(l).rolling(p.near_len).min().values if p.use_near else None

    signals = []
    start = max(p.warmup, p.lookback + 1)
    for i in range(start, n):
        a, r1, r0 = atr[i], ret[i], ret[i - 1]
        if np.isnan(a) or a <= 0 or np.isnan(r1):
            continue

        # Señal base
        if r1 > p.thr and not (r0 > p.thr):
            d = 1
        elif r1 < -p.thr and not (r0 < -p.thr):
            d = -1
        else:
            continue

        # Multi-ventana: al menos N lookbacks deben estar del mismo lado y por encima del umbral
        if p.use_multi and multi_rets:
            agree = 0
            for lb, rarr in multi_rets.items():
                if np.isnan(rarr[i]):
                    continue
                if d == 1 and rarr[i] > p.thr * 0.7:
                    agree += 1
                elif d == -1 and rarr[i] < -p.thr * 0.7:
                    agree += 1
            if agree < p.multi_min_agree:
                continue

        # ER percentil
        if p.use_er and er_rank is not None:
            if np.isnan(er_rank[i]) or er_rank[i] < p.er_pct:
                continue

        # Expansión ATR
        if p.use_atr_exp and atr_sma is not None:
            if np.isnan(atr_sma[i]) or a < atr_sma[i] * p.atr_exp_mult:
                continue

        # Volumen
        if p.use_vol and vol_z is not None:
            if np.isnan(vol_z[i]) or vol_z[i] < p.vol_z:
                continue

        # Cercanía al extremo
        if p.use_near and hh_near is not None:
            rng = hh_near[i] - ll_near[i]
            if rng <= 0 or np.isnan(rng):
                continue
            pos = (c[i] - ll_near[i]) / rng
            if d == 1 and pos < (1.0 - p.near_pct):
                continue
            if d == -1 and pos > p.near_pct:
                continue

        # Stop (asimétrico en cortos)
        k_s = p.k_stop * (p.short_k_stop_mult if d == -1 else 1.0)
        sl = c[i] - d * k_s * a

        signals.append(dict(
            dir=d, entry=float(c[i]), sl=float(sl), atr=float(a),
            brk=float(abs(r1)), bar=i, k_trail=p.k_trail, ema=float("nan")
        ))
    return dict(signals=signals, n=n, close=float(c[-1]), atr=atr,
                atr_last=float(atr[-1]) if n else float("nan"))


def run_trend(df, p: Params):
    if p.name == "momentum":
        return run_momentum(df, p)

    h, l, c = df["high"].values, df["low"].values, df["close"].values
    vol = df["volume"].values if "volume" in df.columns else np.ones(len(c))
    n = len(df)
    sc = pd.Series(c)
    atr = atr_values(df, p.atr_len)
    ema = sc.ewm(span=p.ema_len, adjust=False).mean().values
    hh = pd.Series(h).rolling(p.n_break).max().shift(1).values
    ll = pd.Series(l).rolling(p.n_break).min().shift(1).values

    er_rank = None
    if p.use_er:
        er = efficiency_ratio(c, p.er_len)
        er_rank = _er_rank(er, p.er_rank_len)
    atr_sma = pd.Series(atr).rolling(p.atr_exp_len).mean().values if p.use_atr_exp else None
    vol_z = volume_zscore(vol, p.vol_len) if p.use_vol else None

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

        if p.use_er and er_rank is not None and (np.isnan(er_rank[i]) or er_rank[i] < p.er_pct):
            continue
        if p.use_atr_exp and atr_sma is not None and (np.isnan(atr_sma[i]) or a < atr_sma[i] * p.atr_exp_mult):
            continue
        if p.use_vol and vol_z is not None and (np.isnan(vol_z[i]) or vol_z[i] < p.vol_z):
            continue

        k_s = p.k_stop * (p.short_k_stop_mult if d == -1 else 1.0)
        sl = c[i] - d * k_s * a
        signals.append(dict(
            dir=d, entry=float(c[i]), sl=float(sl), atr=float(a),
            brk=float(brk), bar=i, k_trail=p.k_trail, ema=float(ema[i])
        ))
    return dict(signals=signals, n=n, close=float(c[-1]), atr=atr,
                atr_last=float(atr[-1]) if n else float("nan"))


# ───────────────────────── gestión de la operación
def new_trade(entry, sl, d, k_trail):
    return dict(dir=d, entry=entry, risk=abs(entry - sl), stop=sl, stop0=sl, ext=entry,
                k=k_trail, bars=0, moved=False)


def stop_hit(tr, o, h, l):
    if tr["dir"] == 1:
        return min(tr["stop"], o) if l <= tr["stop"] else None
    return max(tr["stop"], o) if h >= tr["stop"] else None


def _effective_k(tr, p):
    """Calcula el multiplicador de trailing efectivo (fijo, rápido o adaptativo)."""
    k = tr["k"]
    if p is None:
        return k

    r_ext = 0.0
    if tr["risk"] > 0:
        r_ext = tr["dir"] * (tr["ext"] - tr["entry"]) / tr["risk"]

    if getattr(p, "use_fast_trail", False) and r_ext >= p.fast_r:
        k = min(k, p.k_fast)

    if getattr(p, "use_adapt_trail", False) and r_ext >= p.adapt_r1:
        # Interpola linealmente entre k_trail y k_adapt_min
        t = min(1.0, (r_ext - p.adapt_r1) / max(1e-9, p.adapt_r2 - p.adapt_r1))
        k_adapt = tr["k"] * (1 - t) + p.k_adapt_min * t
        k = min(k, k_adapt)

    return k


def ratchet(tr, h, l, a, p=None):
    old = tr["stop"]
    k = _effective_k(tr, p)

    if tr["dir"] == 1:
        tr["ext"] = max(tr["ext"], h)
        tr["stop"] = max(tr["stop"], tr["ext"] - k * a)
    else:
        tr["ext"] = min(tr["ext"], l)
        tr["stop"] = min(tr["stop"], tr["ext"] + k * a)
    if tr["stop"] != old:
        tr["moved"] = True


def advance(tr, o, h, l, a, p=None):
    px = stop_hit(tr, o, h, l)
    tr["bars"] += 1
    if px is None:
        ratchet(tr, h, l, a, p)
    return px


def result_r(tr, exit_px):
    return tr["dir"] * (exit_px - tr["entry"]) / tr["risk"] if tr["risk"] > 0 else 0.0
