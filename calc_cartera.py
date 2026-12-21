"""Riesgo y rentabilidad de la cartera JUST FUTURE (diciembre 2026).
Entrada: retornos_semanales_bp.csv (log-retornos semanales en puntos basicos, en EUR,
precios ajustados de Yahoo Finance, 3 anos hasta la semana del 14-dic-2026) y la hoja de cartera.
Supuestos: tipo libre de riesgo EUR 2,0 %; prima de riesgo de mercado 5,5 %; mercado = MSCI World (URTH en EUR).
"""
import json, sys, datetime as dt
import numpy as np, pandas as pd, openpyxl

RF, ERP, W0 = 0.02, 0.055, 2815
csv_path, xlsx_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
if len(sys.argv) > 4: W0 = int(sys.argv[4])   # índice de semana de la primera columna del CSV

raw = pd.read_csv(csv_path, header=None, index_col=0)
R = raw.T.astype(float) / 1e4                      # log-retornos semanales
R.index = [(dt.date(1970, 1, 1) + dt.timedelta(days=7 * (W0 + i) - 3)).isoformat() for i in range(len(R))]
R = R.iloc[1:]                                      # la primera columna no tiene retorno

# Hoja de cartera: pesos del fichero y mapa a series
wb = openpyxl.load_workbook(xlsx_path, data_only=True); ws = wb.active
proxy = {"LU1279334053": "0P00016UT3.F", "IE0007Y8Y157": "QUTM.DE", "IE000I8KRLL9": "SEC0.DE",
         "IE000YU9K6K2": "JEDI.DE", "IE00BFY81J05": "0P0001EXDY", "IE00BF16M727": "CBRS.DE",
         "LU1793346823": "0P0001N30I.F", "LU1917165075": "0P0001EI78", "IE00BKPJY541": "KSTR.MI",
         "IE00B53SZB19": "SXRV.DE", "IE000OXQ5385": "0P0001N82X", "IE00B6R52143": "ISAG.L",
         "LU1165135952": "0P00016CH3.F", "LU0348927095": "0P0000CO01.F", "IE000J80JTL1": "GRID.DE",
         "IE00BYZK4669": "2B77.DE", "IE00BF12WY77": "0P0001FLLE.F", "LU1681048630": "GLUX.PA",
         "IE000JCW3DZ3": "4MMR.DE", "IE00BFZXGZ54": "NQ=F", "US67066G1040": "NVDA"}
nombres_cluster = {"Technology ": "Tecnología", "Sustainability & Environment": "Sostenibilidad y medio ambiente",
                   "Demographic and Social": "Demografía y sociedad", "Geopolitical": "Geopolítica",
                   "Derivatives": "Derivados", "Cash Equity": "Acciones directas"}
rows, cluster = [], None
for r in ws.iter_rows(min_row=3, values_only=True):
    if r[0] in nombres_cluster: cluster = nombres_cluster[r[0]]; continue
    if r[0] == "TOTAL CURRENT INVESTMENTS": break
    if r[11] in proxy:
        rows.append(dict(activo=r[9], ticker=r[8], isin=r[11], cluster=cluster, subcluster=(r[1] or "").strip(),
                         divisa=r[3], valor_libros=round(float(r[5]), 2), peso=float(r[6]), serie=proxy[r[11]]))
for r in ws.iter_rows(min_row=3, values_only=True):
    if r[0] == "Hedging": hedge_next = True
hedge = [r for r in ws.iter_rows(min_row=3, values_only=True) if r[0] and str(r[0]).startswith("EURO FX") and r[5]]
w_fx = float(hedge[0][6]) if hedge else 0.0
A = pd.DataFrame(rows)

mkt = R["URTH"]
def stats(x):
    x = x.dropna(); n = len(x)
    cagr = float(np.exp(x.mean() * 52) - 1); vol = float(x.std(ddof=1) * np.sqrt(52))
    cum = x.cumsum(); dd = float(np.exp(cum - np.maximum.accumulate(np.maximum(cum, 0))).min() - 1)
    d = pd.concat([x, mkt], axis=1).dropna(); beta = float(np.cov(d.iloc[:, 0], d.iloc[:, 1])[0, 1] / d.iloc[:, 1].var(ddof=1))
    down = x[x < 0]; dvol = float(np.sqrt((down ** 2).sum() / n) * np.sqrt(52))
    var95 = float(-(np.exp(np.quantile(x, 0.05)) - 1))
    return dict(semanas=n, rent_hist=cagr, volatilidad=vol, sharpe=(cagr - RF) / vol, sortino=(cagr - RF) / dvol,
                beta=beta, rent_esperada=RF + beta * ERP, max_drawdown=dd, var95_semanal=var95)

for k, v in A.iterrows():
    for kk, vv in stats(R[v.serie]).items(): A.loc[k, kk] = vv

# Cartera: pesos del fichero; semanas sin dato de un activo -> se reparte su peso entre el resto
cols = list(A.serie); w = A.peso.values
Rs = np.expm1(R[cols])                               # retornos simples
avail = Rs.notna().values
wt = np.where(avail, w, 0.0); wt = wt / wt.sum(1, keepdims=True) * w.sum()
port_simple = (np.nan_to_num(Rs.values) * wt).sum(1)
fx_simple = np.expm1(R["EURUSD=X"].fillna(0)).values
port_cub = pd.Series(np.log1p(port_simple + w_fx * fx_simple), index=R.index)   # con cobertura de divisa
port_sin = pd.Series(np.log1p(port_simple), index=R.index)

P_cub, P_sin, P_mkt = stats(port_cub), stats(port_sin), stats(mkt)

# Covarianza (pares completos) y contribución al riesgo
S = R[cols].cov() * 52
sig_p = float(np.sqrt(w @ S.values @ w))
mrc = S.values @ w / sig_p
A["contrib_riesgo"] = w * mrc / sig_p
A["contrib_rent"] = w * A.rent_esperada / (w @ A.rent_esperada)
corr = R[cols].corr()
A["corr_cartera"] = [float(R[c].corr(port_sin)) for c in cols]
A["vol_sin_diversificar"] = w * A.volatilidad

# Series temporales
ts = pd.DataFrame({"semana": R.index,
                   "cartera": np.exp(port_cub.cumsum()) * 100,
                   "cartera_sin_cobertura": np.exp(port_sin.cumsum()) * 100,
                   "msci_world": np.exp(mkt.fillna(0).cumsum()) * 100})
for c in ["cartera", "msci_world"]:
    ts["dd_" + c] = ts[c] / ts[c].cummax() - 1
ts["vol_26s_cartera"] = port_cub.rolling(26).std().values * np.sqrt(52)
ts["vol_26s_msci"] = mkt.rolling(26).std().values * np.sqrt(52)
ts = ts.round(5)

# KPI de cartera
w_rent_esp = float(w @ A.rent_esperada) / w.sum()
kpi = [dict(metrica=k, cartera=P_cub[k], cartera_sin_cobertura=P_sin[k], msci_world=P_mkt[k])
       for k in ["rent_hist", "volatilidad", "sharpe", "sortino", "beta", "rent_esperada", "max_drawdown", "var95_semanal"]]
kpi.append(dict(metrica="vol_media_ponderada", cartera=float(A.vol_sin_diversificar.sum() / w.sum()), cartera_sin_cobertura=None, msci_world=None))
kpi.append(dict(metrica="beneficio_diversificacion", cartera=float(1 - sig_p / A.vol_sin_diversificar.sum()), cartera_sin_cobertura=None, msci_world=None))
kpi.append(dict(metrica="peso_cobertura_divisa", cartera=w_fx, cartera_sin_cobertura=None, msci_world=None))
kpi.append(dict(metrica="peso_invertido", cartera=float(w.sum()), cartera_sin_cobertura=None, msci_world=None))

clus = A.groupby("cluster", sort=False).apply(lambda g: pd.Series(dict(
    peso=g.peso.sum(), rent_esperada=float((g.peso * g.rent_esperada).sum() / g.peso.sum()),
    rent_hist=float((g.peso * g.rent_hist).sum() / g.peso.sum()),
    volatilidad=float((g.peso * g.volatilidad).sum() / g.peso.sum()),
    contrib_riesgo=g.contrib_riesgo.sum(), n_activos=len(g)))).reset_index()

corr_long = [dict(fila=A.activo[i], col=A.activo[j], corr=round(float(corr.iloc[i, j]), 3))
             for i in range(len(cols)) for j in range(len(cols))]

code = open(__file__).read()
meta = [dict(label="calc_cartera.py", value=code, type="code", lang="python"),
        dict(label="Entrada", value="retornos_semanales_bp.csv + Cartera_Claude_Diciembre_2026.xlsx"),
        dict(label="Supuestos", value="rf EUR 2,0 %; prima de mercado 5,5 %; mercado MSCI World (URTH) en EUR; 156 semanas a 14-dic-2026")]
def dump(name, df):
    recs = df if isinstance(df, list) else json.loads(df.to_json(orient="records", double_precision=6))
    json.dump(dict(rows=recs, meta=meta), open(f"{out_dir}/{name}.json", "w"), ensure_ascii=False)
A = A.drop(columns=["serie"]).assign(serie_precios=cols)
A = A.sort_values(["cluster", "peso"], ascending=[True, False], key=lambda s: s.map({c: i for i, c in enumerate(nombres_cluster.values())}) if s.name == "cluster" else s)
dump("activos", A); dump("kpi", pd.DataFrame(kpi)); dump("clusters", clus); dump("serie", ts); dump("correlaciones", corr_long)
print(pd.DataFrame(kpi).to_string()); print(clus.to_string())
print(A[["activo", "peso", "rent_hist", "volatilidad", "beta", "rent_esperada", "sharpe", "max_drawdown", "contrib_riesgo", "semanas"]].round(3).to_string())
print("sig_p", sig_p, "suma pesos", w.sum(), "w_fx", w_fx)
