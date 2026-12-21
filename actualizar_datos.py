"""Actualización automática del cuadro de mandos de la cartera JUST FUTURE.

1. Descarga precios semanales ajustados de Yahoo Finance (yfinance) de los activos, el MSCI World (URTH) y el EUR/USD.
2. Convierte a EUR las series en dólares y calcula rentabilidades logarítmicas semanales de las últimas 157 semanas.
3. Ejecuta calc_cartera.py y calc_mejoras.py (métricas, riesgo, escenarios y propuestas de mejora).
4. Escribe docs/datos.json (lo lee la página) y regenera docs/index.html con los datos incluidos.

Uso:  python actualizar_datos.py [Cartera.xlsx]
Requisitos: pip install yfinance pandas numpy scipy openpyxl
Los pesos se leen de la hoja de cartera: para cambiar la composición, actualiza ese Excel.
"""
import os, sys, subprocess, tempfile, datetime as dt
import numpy as np, pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
CARTERA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(AQUI, "Cartera_Claude_Diciembre_2026.xlsx")
SEMANAS = 158            # 157 rentabilidades semanales (3 años)

# Serie de precios de Yahoo Finance para cada activo (misma correspondencia que el cuadro de mandos).
# Para añadir o cambiar un activo, añade su ISIN aquí y en calc_cartera.py / calc_mejoras.py (diccionario proxy).
SERIES = ["0P00016UT3.F", "QUTM.DE", "SEC0.DE", "JEDI.DE", "0P0001EXDY", "CBRS.DE", "0P0001N30I.F", "0P0001EI78",
          "KSTR.MI", "SXRV.DE", "0P0001N82X", "ISAG.L", "0P00016CH3.F", "0P0000CO01.F", "GRID.DE", "2B77.DE",
          "0P0001FLLE.F", "GLUX.PA", "4MMR.DE", "NQ=F", "NVDA", "EURUSD=X", "URTH"]
EN_USD = {"0P0001EXDY", "0P0001EI78", "0P0001N82X", "ISAG.L", "NQ=F", "NVDA", "URTH"}


def descargar(series, años=5):
    import time
    import yfinance as yf
    precios = {}
    for s in series:
        h = None
        for intento in range(4):                       # reintentos por si Yahoo limita las peticiones
            try:
                h = yf.Ticker(s).history(period=f"{años}y", interval="1wk", auto_adjust=True)
                if not h.empty: break
            except Exception as e:
                print(f"  {s}: intento {intento + 1} fallido ({e})")
            time.sleep(5 * (intento + 1))
        if h is None or h.empty:
            raise RuntimeError(f"Yahoo Finance no devolvió datos para {s}")
        c = h["Close"].dropna()
        c.index = pd.to_datetime(c.index).tz_localize(None).normalize()
        precios[s] = c
    return precios


def a_semanas(precios):
    """Último precio de cada semana (lunes-domingo) por serie, alineado en una tabla."""
    tabla = {}
    for s, c in precios.items():
        dias = (c.index - pd.Timestamp("1970-01-01")).days
        w = (dias + 3) // 7
        tabla[s] = pd.Series(c.values, index=w).groupby(level=0).last()
    return pd.DataFrame(tabla).sort_index()


def rentabilidades_eur(P):
    """Log-rentabilidades semanales en EUR (puntos básicos) de las últimas SEMANAS semanas."""
    P = P.copy()
    P["EURUSD=X"] = P["EURUSD=X"].ffill()
    lr = np.log(P / P.shift(1))
    fx = lr["EURUSD=X"]
    for s in EN_USD:
        lr[s] = lr[s] - fx
    # descartar la semana en curso (incompleta): solo semanas ya cerradas
    hoy = (pd.Timestamp.today().normalize() - pd.Timestamp("1970-01-01")).days
    semana_actual = (hoy + 3) // 7
    lr = lr[lr.index < semana_actual]
    lr = lr.iloc[-SEMANAS:]
    return lr, int(lr.index[0])


def escribir_csv(lr, ruta):
    with open(ruta, "w") as f:
        for s in SERIES:
            vals = ["" if pd.isna(v) else str(int(round(v * 1e4))) for v in lr[s].values]
            vals[0] = ""                                   # la primera semana no tiene rentabilidad
            f.write(s + "," + ",".join(vals) + "\n")


def main():
    tmp = tempfile.mkdtemp()
    print("Descargando precios…")
    P = a_semanas(descargar(SERIES))
    lr, w0 = rentabilidades_eur(P)
    csv = os.path.join(tmp, "retornos_semanales_bp.csv"); escribir_csv(lr, csv)
    ultima = (pd.Timestamp("1970-01-01") + pd.Timedelta(days=7 * int(lr.index[-1]) - 3)).date()
    print(f"Semanas: {len(lr)} · última semana: {ultima}")
    da, db = os.path.join(tmp, "a"), os.path.join(tmp, "b"); os.makedirs(da); os.makedirs(db)
    py = sys.executable
    for script, destino in (("calc_cartera.py", da), ("calc_mejoras.py", db)):
        r = subprocess.run([py, os.path.join(AQUI, script), csv, CARTERA, destino, str(w0)], capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout[-3000:]); print(r.stderr[-5000:])
            raise SystemExit(f"Error en {script} (detalle arriba)")
    subprocess.run([py, os.path.join(AQUI, "build_web.py"), da, db, os.path.join(AQUI, "plantilla_pagina.html"), os.path.join(AQUI, "docs")], check=True)
    print("Listo: docs/index.html y docs/datos.json actualizados.")


if __name__ == "__main__":
    main()
