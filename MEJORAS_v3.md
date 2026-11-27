# Momentum ATR Trend v3 — Mejoras

## Qué cambió respecto al bot original

Todos los filtros nuevos están **desactivados por defecto**.
Si no tocas nada en el `.env`, el bot se comporta **exactamente igual** que antes.

### Filtros de entrada (calidad de señal)

| # | Variable | Qué hace | Prioridad de prueba |
|---|----------|----------|---------------------|
| 1 | `USE_ER=true` | Solo entra si el Efficiency Ratio de Kaufman está en percentil alto del propio activo | ★★★★★ |
| 2 | `USE_MULTI=true` | Exige que varios lookbacks (24/48/72) coincidan en dirección y fuerza | ★★★★ |
| 3 | `USE_ATR_EXP=true` | Solo opera cuando el ATR está expandiendo (régimen de movimiento) | ★★★★ |
| 4 | `USE_VOL=true` | Volumen por encima de su media (z-score) | ★★★ |
| 5 | `USE_NEAR=true` | Precio cerca del máximo/mínimo de N velas | ★★★ |

### Gestión de la operación

| # | Variable | Qué hace | Prioridad |
|---|----------|----------|-----------|
| 6 | `USE_FAST_TRAIL=true` | Después de +2R aprieta el trailing a 2 ATR | ★★★★ |
| 7 | `USE_ADAPT_TRAIL=true` | El trailing se aprieta de forma continua según el R favorable | ★★★★ |
| 8 | `SHORT_K_STOP_MULT=1.25` | Stops más anchos en cortos → menos tamaño y menos riesgo en shorts | ★★★ |

## Cómo probar (método científico del propio bot)

```bash
# 1. Baseline (filtros apagados)
python backtest.py --strategy momentum --tfs 4h --symbols 60 --days 730 --out base.csv
python analiza_csv.py --file base.csv --split-frac 0.6

# 2. Solo ER
# en .env: USE_ER=true
python backtest.py --strategy momentum --tfs 4h --symbols 60 --days 730 --out er.csv
python analiza_csv.py --file er.csv --split-frac 0.6

# 3. ER + Multi
# USE_ER=true + USE_MULTI=true
...

# 4. Añadir trailing adaptativo
# USE_ADAPT_TRAIL=true
```

Solo pasa a papel un combo que mejore el **R neto medio de TEST** y el t-stat, y que resista coste ×2.

## Orden recomendado de activación

1. `USE_ER=true`
2. `USE_ATR_EXP=true`
3. `USE_MULTI=true`
4. `USE_ADAPT_TRAIL=true` o `USE_FAST_TRAIL=true`
5. Resto uno a uno

Nunca actives todos a la vez: no sabrás cuál aporta edge.
