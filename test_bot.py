"""
PRUEBA DE PUNTA A PUNTA (no opera, no toca tu state.json, no necesita claves de BingX):

  python test_bot.py                 # diagnostico completo + señales de las ultimas 48 h
  python test_bot.py --hours 120     # mira mas atras (ej. 5 dias)
  python test_bot.py --no-telegram   # sin mandar nada a Telegram

Comprueba: 1) configuracion, 2) conexion publica a BingX, 3) velas cerradas, 4) analisis de todas las monedas con la estrategia
configurada y señales RECIENTES (para ver el formato y la frecuencia sin esperar al proximo cierre de vela), 5) Telegram
(token, chat y envio real de un mensaje de prueba + una señal con el formato real, marcada como PRUEBA).
"""
import argparse
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

os.environ["STATE_FILE"] = os.path.join(tempfile.mkdtemp(), "test_state.json")   # nunca toca el estado real
os.environ["DRY_RUN"] = "true"

import requests  # noqa: E402

import config  # noqa: E402
import main as M  # noqa: E402
from bingx import to_df  # noqa: E402

RES = []


def check(name, ok, detail=""):
    RES.append((name, ok))
    print(f"  {'✔' if ok else '✘'} {name}" + (f" · {detail}" if detail else ""))
    return ok


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%d/%m %H:%M")


def tg_check(sig_text):
    tok, chat = config.TG_TOKEN, config.TG_CHAT
    if not tok or not chat:
        return check("Telegram configurado", False, "faltan TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID")
    try:
        r = requests.get(f"https://api.telegram.org/bot{tok}/getMe", timeout=15).json()
    except Exception as e:  # noqa
        return check("Telegram alcanzable", False, str(e)[:100])
    if not check("Token de Telegram valido", bool(r.get("ok")), (r.get("result") or {}).get("username", r.get("description", ""))):
        return False
    ok_all = True
    for label, text in (("mensaje de prueba", "🧪 <b>TEST</b> · el bot puede escribir en este chat."), ("señal con formato real", sig_text)):
        try:
            j = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                              data={"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"},
                              timeout=15).json()
            ok_all &= check(f"Telegram: {label}", bool(j.get("ok")), "" if j.get("ok") else j.get("description", "")[:100])
        except Exception as e:  # noqa
            ok_all &= check(f"Telegram: {label}", False, str(e)[:100])
    return ok_all


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=48)
    ap.add_argument("--no-telegram", action="store_true")
    a = ap.parse_args()
    tf = config.TIMEFRAMES[0]
    tf_s = config.TF_SECONDS[tf]
    print(f"\n[1] CONFIGURACION\n  estrategia {M.strat_desc()} · TF {tf} · modo PRUEBA (papel forzado) · base {config.BINGX_BASE_URL}")
    check("Parametros validos", tf in config.TF_SECONDS and M.params.k_stop > 0 and M.params.k_trail > 0)

    print("\n[2] BINGX (datos publicos)")
    try:
        n_c = len(M.bx.contracts())
        check("Contratos descargados", n_c > 0, f"{n_c}")
    except Exception as e:  # noqa
        check("Contratos descargados", False, str(e)[:120])
        print("\nSin conexion a BingX no se puede seguir (revisa BINGX_BASE_URL / region del servidor).")
        return 1
    syms = M.universe()
    check("Universo de monedas", len(syms) >= 10, f"{len(syms)} monedas con volumen >= {config.MIN_QUOTE_VOLUME:,.0f} USDT")

    print("\n[3] VELAS")
    ref = "BTC-USDT" if "BTC-USDT" in syms else syms[0]
    df = to_df(M.bx.klines(ref, tf, 10), M.tf_ms(tf))
    last_close = (int(df["time"].iloc[-1]) + M.tf_ms(tf)) / 1000
    check("Solo velas CERRADAS", last_close <= time.time(), f"{ref}: ultima vela cerrada {utc(int(df['time'].iloc[-1]))} UTC")
    nxt = (int(time.time() // tf_s) + 1) * tf_s + config.CLOSE_DELAY_SECS
    print(f"  proximo escaneo real: {utc(nxt * 1000)} UTC (en {(nxt - time.time()) / 3600:.1f} h)")

    print(f"\n[4] ANALISIS DE {len(syms)} MONEDAS · señales de las ultimas {a.hours:g} h")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=config.WORKERS) as ex:
        raw = list(ex.map(lambda s: M.analyze(s, tf), syms))
    errs = [r["error"] for r in raw if r and "error" in r]
    res = [r for r in raw if r and "error" not in r]
    check("Analisis sin errores", len(errs) <= 0.1 * len(syms), f"{len(res)}/{len(syms)} ok en {time.time() - t0:.0f}s" + (f" · ej: {errs[0][:80]}" if errs else ""))
    allsig, recent = [], []
    now = time.time()
    span_days = 0.0
    for r in res:
        span_days = max(span_days, (len(r["times"]) - M.params.warmup) * tf_s / 86400)
        for sg in r["signals"]:
            bt = int(r["times"][sg["bar"]])
            s2 = dict(sg, bar_time=bt)
            allsig.append((r["symbol"], s2))
            if now - (bt + M.tf_ms(tf)) / 1000 <= a.hours * 3600:
                recent.append((r["symbol"], s2))
    recent.sort(key=lambda x: -x[1]["bar_time"])
    if span_days > 0:
        print(f"  frecuencia historica (ultimos ~{span_days:.0f} dias): {len(allsig) / span_days:.1f} señales/dia en total")
    check("Estrategia genera señales", len(allsig) > 0, f"{len(allsig)} en el historico descargado")
    print(f"  señales recientes ({len(recent)}):")
    for sym, sg in recent[:15]:
        print(f"    {utc(sg['bar_time'] + M.tf_ms(tf))} UTC · {'LONG ' if sg['dir'] == 1 else 'SHORT'} {sym:<14} fuerza {sg['brk']:.1f} ATR · "
              f"entrada {M._px(sg['entry'])} · stop {M._px(sg['sl'])} ({abs(sg['entry'] - sg['sl']) / sg['entry'] * 100:.1f}%)")
    if not recent:
        print("    (ninguna en esa ventana: normal; prueba --hours 120)")

    demo_src = recent[0] if recent else (allsig[-1] if allsig else None)
    if demo_src:
        sym, sg = demo_src
        txt = M.fmt_signal(sym, tf, sg, "🧪 <b>PRUEBA</b>: mensaje de test, NO es una operación" + ("" if recent else " (señal histórica)"))
    else:
        txt = "🧪 <b>PRUEBA</b>: sin señales que mostrar"
    print("\n[5] TELEGRAM")
    if a.no_telegram:
        print("  (omitido por --no-telegram)\n  Vista previa:\n" + "\n".join("    " + ln for ln in txt.split("\n")))
    else:
        tg_check(txt)

    bad = [n for n, ok in RES if not ok]
    print("\n" + "=" * 60)
    print(f"RESULTADO: {len(RES) - len(bad)}/{len(RES)} comprobaciones OK" + ("" if not bad else " · FALLAN: " + "; ".join(bad)))
    print("Si todo esta en ✔, el bot esta listo para desplegar en PAPEL (DRY_RUN=true).")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
