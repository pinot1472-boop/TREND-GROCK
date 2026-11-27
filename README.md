# Bot de tendencia/momentum para BingX + Telegram + Railway (papel por defecto)

Un solo bot con dos estrategias intercambiables (`STRATEGY=momentum|donchian`), el mismo trader para papel y real,
y herramientas de validación honestas. **Arranca en papel (`DRY_RUN=true`) y no envía ninguna orden a BingX.**

## Estado real de la evidencia (con tus propios datos)
| Qué | Resultado en TEST (fuera de muestra) |
|---|---|
| Búsqueda en 240 combinaciones (screener) | R neto medio −0.038 · solo 18 % positivas · mejor t = 1.58 (por azar se espera ~2.76) |
| Donchian 20 + EMA100, trailing 3 ATR, 4h | R −0.062, t −1.03 (las 18 variantes Donchian 4h son negativas) |
| Momentum 48 velas > 3 ATR, trailing 3 ATR, 4h | R +0.02, t 0.56, ≈ 0 con costes ×2 |

**Ninguna estrategia tiene ventaja demostrada.** Por eso el valor por defecto es papel: el bot recoge datos nuevos y
`analiza_csv.py` decide con criterios fijos. No pases a real sin un PASA.

## Revisión de la estrategia (momentum 48 velas > 3 ATR, 4h) con tus datos
Hipótesis fijadas antes de mirar (elegir en TRAIN, confirmar en TEST; 24.188 operaciones, nov-2024 → nov-2026):
| Idea | Resultado | Conclusión |
|---|---|---|
| Otra forma de salir (trailing 3 ATR / 24 velas / 6 velas) | TEST: +0.022 / +0.008 / −0.003 R | ninguna aporta; el trailing no es el problema |
| Filtrar por coste (≤ 0.15 R, ≤ 0.10 R) | el coste medio es solo 0.022 R | los costes **no** explican el resultado; filtrar no cambia nada |
| Señales aisladas vs en racimo | aisladas: TRAIN +0.103 → TEST −0.021; racimo: al revés | sin patrón estable |
| LONG vs SHORT | SHORT +0.179 → −0.022; LONG −0.004 → +0.079 | **cambia de signo**: es el régimen de mercado, no una regla |
| Global | TRAIN +0.099 → TEST +0.022 · IC95 % TEST [−0.074, +0.129] | incluye 0: **sin ventaja demostrable** |

Dos hechos prácticos que importan más que cualquier filtro:
1. **Racimos de señales:** mediana de 4 y hasta 26 señales a la vez en la misma dirección y vela. Si se operaran todas habría ~28 posiciones
   abiertas a la vez (máx. 56). Con `MAX_OPEN=5` el bot real toma solo una fracción, y **nunca se ha comprobado** que elegir "las más fuertes
   primero" sea mejor que elegir al azar. Por eso el papel ahora guarda fuerza, rank y tamaño del racimo.
2. **Riesgo correlacionado:** 5 posiciones × 0.5 % en la misma dirección son, de hecho, una sola apuesta del 2.5 %. Nuevo `MAX_SAME_DIR=3` (solo real).

No se ha cambiado ningún parámetro de la estrategia: cambiarlos mirando estos mismos datos solo produciría un falso positivo.

## Estrategias
- **momentum** (defecto): al cierre de una vela, si el precio se movió más de `MOM_THR` ATR en `MOM_LOOKBACK` velas
  (primer cierre que lo cumple), LONG si subió, SHORT si bajó.
- **donchian**: LONG si cierra sobre el máximo de `BREAK_LEN` velas y sobre la EMA`EMA_LEN`; SHORT al revés.
- Salida común: stop inicial `K_STOP` ATR; trailing a `K_TRAIL` ATR del extremo (solo a favor); sin objetivo fijo.
  Una operación por moneda. Costes: comisión + deslizamiento en R.

## Seguridad y cambios respecto a versiones anteriores
- **Papel sin tope** (`PAPER_MAX_OPEN=0`): registra todas las señales para juntar datos rápido; `MAX_OPEN` se simula después.
- **Freno semanal en real** (`WEEKLY_LOSS_R=6`): si las reales de 7 días suman ≤ −6 R no se abren más.
- **No reabre en la misma vela** en que cierra (igual que el backtest).
- **Señales viejas ignoradas** (`SIGNAL_MAX_AGE_SECS=900`): al arrancar no entra con el precio de una vela cerrada hace horas.
- **`MAX_SAME_DIR=3`** (real): máx. posiciones abiertas en la misma dirección (las señales llegan en racimo y están correlacionadas).
- **Metadatos por operación** (fuerza en ATR, rank en la vela, tamaño del racimo, riesgo %) y `t_sig` real para analizar sin sesgo.
- Estado guardado de forma atómica; sin spam de Telegram por señales omitidas.

## Archivos
| Archivo | Función |
|---|---|
| main.py | Escáner por cierre de vela, señales, estado periódico |
| strategy.py | Señales (momentum, donchian) y regla de gestión única (`advance`) para backtest, papel y real |
| trader.py | Papel o real: apertura, trailing, cierre, estadísticas, freno semanal |
| backtest.py | Backtest con datos reales de BingX (`--strategy momentum|donchian`) |
| analiza_csv.py | TRAIN/TEST, error agrupado por semana, costes ×2/×3, sin mejores monedas, cuenta con MAX_OPEN, veredicto |
| test_bot.py | Prueba de punta a punta (BingX, velas, señales recientes, Telegram) sin operar ni tocar el estado |
| analiza_features.py | Contrasta 3 hipótesis fijadas de antemano (fuerza, selección top-5, racimo) con datos nuevos de papel |
| screener.py · selftest.py | Búsqueda masiva con calibración del azar y prueba del propio método |
| bingx.py · telegram_bot.py · indicators.py · config.py | Soporte |

## Paso 0 · Probar que todo funciona (2 minutos, no opera nada)
```
python test_bot.py                # conexión a BingX, velas cerradas, análisis de todas las monedas, señales de las últimas 48 h y Telegram
python test_bot.py --hours 120    # mirar más atrás
python test_bot.py --no-telegram  # sin enviar mensajes
```
En Railway: *Settings → Deploy → Custom Start Command* = `python test_bot.py`, despliega, lee los logs y devuelve el comando a `python main.py`.

## Paso 1 · Validar
```
pip install -r requirements.txt
python backtest.py --strategy momentum --tfs 4h --symbols 100 --days 730 --out trades.csv
python backtest.py --strategy donchian --tfs 4h --symbols 100 --days 730 --out trades_d.csv
python analiza_csv.py --file trades.csv --split-frac 0.6
```
Criterio (fijado antes de mirar): en TEST R neto > 0 con t ≥ 2, IC95 % sin 0, positivo con costes ×2 y sin las 5 mejores
monedas, LONG y SHORT positivos, cuenta con `MAX_OPEN` > 0 y n ≥ 300. Solo "PASA" si se cumplen todos.

## Paso 2 · Papel (semanas)
Despliega con `DRY_RUN=true`. Cada cierre llega por Telegram con el acumulado. Después:
```
python analiza_csv.py --state state.json --tf 4h
```
Todo lo del papel cuenta como fuera de muestra. Hacen falta ≥ 300 operaciones. Después:
```
python analiza_features.py --state state.json     # ¿sirve elegir "las más fuertes primero"? (umbral |t| ≥ 2.4)
```

## Paso 3 · Real (solo si 1 y 2 dan PASA)
`DRY_RUN=false`, empieza en demo (`BINGX_BASE_URL=https://open-api-vst.bingx.com`) y con `RISK_PCT` pequeño.
Entrada a mercado + STOP_MARKET; el trailing mueve el stop en BingX (nuevo antes de cancelar el viejo). Si no se puede
colocar el stop inicial, la posición se cierra al instante.

## Railway
1. Sube todos los archivos a GitHub y despliega desde el repo. 2. Variables: las de `.env.example`
(mínimo `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`). **Las variables de Railway pisan los valores por defecto:**
borra las de bots anteriores. 3. Crea un Volume en `/data` y pon `STATE_FILE=/data/state.json`.
4. Claves de BingX solo en real: permisos de lectura y trading de futuros, sin retiros.

## Límites
- Las pérdidas de tendencia/momentum llegan en rachas; son normales aunque la estrategia fuera buena.
- No se modela el funding de los perpetuos; el deslizamiento real en monedas pequeñas suele superar el 0.03 %.
- El universo de backtest son monedas activas hoy (sesgo de supervivencia). No es consejo financiero.
