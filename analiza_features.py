"""
Contrasta, con las operaciones de PAPEL (datos nuevos, fuera de muestra), TRES hipotesis fijadas ANTES de verlas.
No busca nada mas: probar muchos filtros hasta que uno salga bien es la forma de engañarse.

  python analiza_features.py --state /data/state.json

  H-A  Fuerza    : el tercio de señales mas fuertes (mayor movimiento en ATR) rinde mas que el tercio mas debil.
  H-B  Seleccion : las 5 primeras de cada vela (lo que tomaria el bot con MAX_OPEN=5, que elige "las mas fuertes primero")
                   rinden mas que el resto. Es la regla de seleccion del bot y nunca se ha comprobado que funcione.
  H-C  Racimo    : las señales aisladas (<=3 en la misma direccion y vela) rinden distinto que las de racimo (>8).

Con 3 contrastes el umbral es |t| >= 2.4 (Bonferroni) y n >= 300 en cada grupo. Por debajo: NO CONCLUYENTE, no se cambia nada.
Solo cuentan operaciones registradas con la version que guarda fuerza/rank/racimo (las anteriores se ignoran).
"""
import argparse
import json
import math

import numpy as np
import pandas as pd

from analiza_csv import stats


def load(path):
    with open(path, encoding="utf-8") as f:
        cl = json.load(f).get("closed", [])
    df = pd.DataFrame([x for x in cl if x.get("t_sig") and x.get("rank")])
    if df.empty:
        return df
    return df.rename(columns={"r_net": "R_neto", "t_sig": "bar_time"})


def compare(name, a, b, la, lb, min_n, thr):
    sa, sb = stats(a), stats(b)
    print(f"\n{name}")
    for lbl, s in ((la, sa), (lb, sb)):
        print(f"  {lbl:<34} n={s['n']:>5}  R neto {s['avg']:+.3f}  (t {s['t']:+.2f})")
    if min(sa["n"], sb["n"]) < min_n:
        print(f"  => NO CONCLUYENTE: faltan datos (n >= {min_n} en cada grupo)")
        return
    se = math.sqrt(sa["se"] ** 2 + sb["se"] ** 2)
    t = (sa["avg"] - sb["avg"]) / se if se > 0 else float("nan")
    verdict = "DIFERENCIA REAL (candidata: confirmar con otro periodo)" if abs(t) >= thr else "NO CONCLUYENTE: no hay diferencia demostrable"
    print(f"  diferencia {sa['avg'] - sb['avg']:+.3f} R · t = {t:+.2f} (umbral {thr:g}) => {verdict}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="state.json")
    ap.add_argument("--min-n", type=int, default=300)
    ap.add_argument("--thr", type=float, default=2.4)
    a = ap.parse_args()
    df = load(a.state)
    if df.empty:
        raise SystemExit("Todavia no hay operaciones cerradas con fuerza/rank (version nueva del bot).")
    print(f"{len(df)} operaciones cerradas · R neto medio {df['R_neto'].mean():+.3f} · t {stats(df)['t']:+.2f}")
    q1, q2 = df["brk"].quantile([1 / 3, 2 / 3])
    compare("H-A · fuerza de la señal", df[df["brk"] >= q2], df[df["brk"] <= q1], f"tercio mas fuerte (>= {q2:.2f} ATR)",
            f"tercio mas debil (<= {q1:.2f} ATR)", a.min_n, a.thr)
    compare("H-B · seleccion del bot (MAX_OPEN=5)", df[df["rank"] <= 5], df[df["rank"] > 5], "rank <= 5 (las que tomaria)",
            "rank > 5 (las que descarta)", a.min_n, a.thr)
    compare("H-C · racimo", df[df["cluster"] <= 3], df[df["cluster"] > 8], "aisladas (<= 3 misma dir)", "racimo (> 8 misma dir)",
            a.min_n, a.thr)
    print("\nSi H-B sale NO CONCLUYENTE o negativa, elegir 'las mas fuertes primero' no aporta nada demostrado.")


if __name__ == "__main__":
    main()
