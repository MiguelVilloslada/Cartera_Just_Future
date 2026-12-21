"""Análisis en profundidad y detección de mejoras de la cartera JUST FUTURE (diciembre 2026).
Entrada: retornos_semanales_bp.csv (log-retornos semanales en EUR, p.b., Yahoo Finance) y la hoja de cartera.
Supuestos: rf 2,0 %; prima de mercado 5,5 %; mercado MSCI World (URTH en EUR); límites de optimización:
0 %-10 % por activo, peso de cada bloque a ±10 p.p. del actual, mismo peso invertido total.
Rentabilidad esperada para optimizar: 50 % CAPM + 50 % histórica a 3 años (supuesto).
"""
import json, sys, datetime as dt
import numpy as np, pandas as pd, openpyxl
from scipy.optimize import minimize

RF, ERP, W0, CAP, BAND = 0.02, 0.055, 2815, 0.10, 0.10
csv_path, xlsx_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
if len(sys.argv) > 4: W0 = int(sys.argv[4])   # índice de semana de la primera columna del CSV
raw = pd.read_csv(csv_path, header=None, index_col=0)
R = raw.T.astype(float) / 1e4
R.index = [(dt.date(1970, 1, 1) + dt.timedelta(days=7 * (W0 + i) - 3)).isoformat() for i in range(len(R))]
R = R.iloc[1:]

proxy = {"LU1279334053": "0P00016UT3.F", "IE0007Y8Y157": "QUTM.DE", "IE000I8KRLL9": "SEC0.DE", "IE000YU9K6K2": "JEDI.DE",
         "IE00BFY81J05": "0P0001EXDY", "IE00BF16M727": "CBRS.DE", "LU1793346823": "0P0001N30I.F", "LU1917165075": "0P0001EI78",
         "IE00BKPJY541": "KSTR.MI", "IE00B53SZB19": "SXRV.DE", "IE000OXQ5385": "0P0001N82X", "IE00B6R52143": "ISAG.L",
         "LU1165135952": "0P00016CH3.F", "LU0348927095": "0P0000CO01.F", "IE000J80JTL1": "GRID.DE", "IE00BYZK4669": "2B77.DE",
         "IE00BF12WY77": "0P0001FLLE.F", "LU1681048630": "GLUX.PA", "IE000JCW3DZ3": "4MMR.DE", "IE00BFZXGZ54": "NQ=F", "US67066G1040": "NVDA"}
USD = {"0P0001EXDY", "0P0001EI78", "0P0001N82X", "ISAG.L", "NQ=F", "NVDA"}
CL = {"Technology ": "Tecnología", "Sustainability & Environment": "Sostenibilidad y medio ambiente", "Demographic and Social": "Demografía y sociedad",
      "Geopolitical": "Geopolítica", "Derivatives": "Derivados", "Cash Equity": "Acciones directas"}
ws = openpyxl.load_workbook(xlsx_path, data_only=True).active
rows, cl = [], None
for r in ws.iter_rows(min_row=3, values_only=True):
    if r[0] in CL: cl = CL[r[0]]; continue
    if r[0] == "TOTAL CURRENT INVESTMENTS": break
    if r[11] in proxy: rows.append(dict(activo=r[9], cluster=cl, w=float(r[6]), s=proxy[r[11]]))
hedge = [r for r in ws.iter_rows(min_row=3, values_only=True) if r[0] and str(r[0]).startswith("EURO FX") and r[5]]
W_FX = float(hedge[0][6])
A = pd.DataFrame(rows); cols = list(A.s); w0 = A.w.values; n = len(A); WT = w0.sum()
mkt, fx = R["URTH"], R["EURUSD=X"].fillna(0)

# --- serie de cartera (mismo método que el cuadro principal) ---
Rs = np.expm1(R[cols]); avail = Rs.notna().values
def port_series(w, hedge=True):
    wt = np.where(avail, w, 0.0); wt = wt / wt.sum(1, keepdims=True) * w.sum()
    ps = (np.nan_to_num(Rs.values) * wt).sum(1) + (W_FX * np.expm1(fx.values) if hedge else 0)
    return pd.Series(np.log1p(ps), index=R.index)
P = port_series(w0); P_unh = port_series(w0, hedge=False)
ann = lambda x: float(np.exp(x.mean() * 52) - 1)
vol = lambda x: float(x.std(ddof=1) * np.sqrt(52))
def mdd(x):
    c = x.fillna(0).cumsum(); return float(np.exp(c - np.maximum.accumulate(np.maximum(c, 0))).min() - 1)

# covarianza: pares completos, ajustada a semidefinida positiva
S = R[cols].cov().values * 52
ev, V = np.linalg.eigh(S); S = V @ np.diag(np.clip(ev, 1e-8, None)) @ V.T
sig = np.sqrt(np.diag(S))
def beta_vs(x, f):
    d = pd.concat([x, f], axis=1).dropna()
    return float(np.cov(d.iloc[:, 0], d.iloc[:, 1])[0, 1] / d.iloc[:, 1].var())
beta_m = np.array([beta_vs(R[c], mkt) for c in cols])
hist = np.array([ann(R[c].dropna()) for c in cols])
capm = RF + beta_m * ERP
mu_blend = 0.5 * capm + 0.5 * hist          # supuesto para optimizar
mkt_ann = ann(mkt)
alpha = hist - (RF + beta_m * (mkt_ann - RF))

def stats_w(w):
    v = float(np.sqrt(w @ S @ w)); rc = w * (S @ w) / v ** 2
    return dict(vol=v, rc=rc, ret_capm=float(w @ capm / w.sum()), ret_blend=float(w @ mu_blend / w.sum()),
                neb=float(1 / np.sum(rc ** 2)), dr=float((w @ sig) / v))
cur = stats_w(w0)

# eficiencia marginal: exceso de rentabilidad (mezcla) por unidad de riesgo marginal, relativo a la cartera
beta_p = (S @ w0) / cur["vol"] ** 2
exc_p = cur["ret_blend"] - RF
efic = ((mu_blend - RF) / beta_p) / exc_p
rc0 = cur["rc"]

# captura alcista/bajista frente al MSCI World
def capture(x):
    d = pd.concat([x, mkt], axis=1).dropna(); a, m = d.iloc[:, 0], d.iloc[:, 1]
    up, dn = m > 0, m < 0
    return float(a[up].mean() / m[up].mean()), float(a[dn].mean() / m[dn].mean())
caps = [capture(R[c]) for c in cols]
cap_p = capture(P)

# ---------------- escenarios de optimización ----------------
cl_names = list(dict.fromkeys(A.cluster)); cl_idx = {c: np.where(A.cluster.values == c)[0] for c in cl_names}
cons = [{"type": "eq", "fun": lambda w: w.sum() - WT}]
for c, ix in cl_idx.items():
    cw = w0[ix].sum()
    cons += [{"type": "ineq", "fun": lambda w, ix=ix, cw=cw: w[ix].sum() - max(0, cw - BAND)},
             {"type": "ineq", "fun": lambda w, ix=ix, cw=cw: cw + BAND - w[ix].sum()}]
bnds = [(0, CAP)] * n
def solve(obj, extra=()):
    best = None
    for x0 in (w0, np.full(n, WT / n)):
        r = minimize(obj, np.clip(x0, 0, CAP), method="SLSQP", bounds=bnds, constraints=cons + list(extra), options={"maxiter": 800, "ftol": 1e-12})
        if r.success and (best is None or r.fun < best.fun): best = r
    return None if best is None else best.x
def solve_or_current(obj, extra=()):
    w = solve(obj, extra)
    if w is None: print('Aviso: optimización sin solución; se usa la cartera actual'); return w0.copy()
    return w
w_mv = solve_or_current(lambda w: w @ S @ w)
w_ms = solve_or_current(lambda w: -(w @ mu_blend / w.sum() - RF) / np.sqrt(w @ S @ w))
def rp_obj(w):
    v = np.sqrt(w @ S @ w); rc = w * (S @ w) / v
    return float(np.sum((rc - v / n) ** 2)) * 1e4
w_rp = solve_or_current(rp_obj)
# misma rentabilidad esperada, menos riesgo
w_sr = solve_or_current(lambda w: w @ S @ w, extra=[{"type": "ineq", "fun": lambda w: w @ mu_blend / w.sum() - cur["ret_blend"]}])
scen = [("actual", "Cartera actual", w0), ("misma_rent_menos_riesgo", "Misma rentabilidad, menos riesgo", w_sr),
        ("max_sharpe", "Máximo Sharpe", w_ms), ("paridad_riesgo", "Paridad de riesgo", w_rp), ("min_varianza", "Mínima varianza", w_mv)]
esc_rows, pes_rows = [], []
for key, name, w in scen:
    w = np.where(w < 1e-4, 0, w); st = stats_w(w); ps = port_series(w)
    esc_rows.append(dict(escenario=key, nombre=name, rent_esperada=st["ret_blend"], rent_capm=st["ret_capm"], volatilidad=st["vol"],
                         sharpe=(st["ret_blend"] - RF) / st["vol"], rent_hist=ann(ps), max_drawdown=mdd(ps),
                         n_apuestas=st["neb"], ratio_diversificacion=st["dr"], peso_tecnologia=float(w[cl_idx["Tecnología"]].sum()),
                         riesgo_tecnologia=float(st["rc"][cl_idx["Tecnología"]].sum()), rotacion=float(np.abs(w - w0).sum() / 2)))
    for i in range(n):
        pes_rows.append(dict(escenario=key, activo=A.activo[i], cluster=A.cluster[i], peso=float(w[i]), peso_actual=float(w0[i]), cambio=float(w[i] - w0[i])))

# frontera eficiente (mismas restricciones)
fr_rows = []
lo, hi = stats_w(w_mv)["ret_blend"], max(mu_blend[np.argsort(-mu_blend)][:1].item(), stats_w(w_ms)["ret_blend"])
hi = float(max(stats_w(solve_or_current(lambda w: -(w @ mu_blend)))["ret_blend"], hi))
for t in np.linspace(lo, hi - 1e-4, 18):
    w = solve(lambda w: w @ S @ w, extra=[{"type": "ineq", "fun": lambda w, t=t: w @ mu_blend / w.sum() - t}])
    if w is None: continue
    st = stats_w(w); fr_rows.append(dict(volatilidad=st["vol"], rent_esperada=st["ret_blend"]))

# ---------------- pruebas de estrés ----------------
bcl = lambda c: w0[cl_idx[c]].sum()
fx_beta_unh = beta_vs(P_unh, fx); fx_beta = beta_vs(P, fx)
tech_beta = beta_vs(P, R["SXRV.DE"])
estres = []
for s, nm in [(-0.10, "Caída del MSCI World del 10 %"), (-0.20, "Caída del MSCI World del 20 %")]:
    estres.append(dict(escenario=nm, tipo="Hipotético (beta)", cartera=float(np.log1p(s) * beta_vs(P, mkt)), benchmark=float(np.log1p(s))))
estres.append(dict(escenario="Caída del Nasdaq-100 del 20 %", tipo="Hipotético (beta)", cartera=float(np.log1p(-0.2) * tech_beta), benchmark=float(np.log1p(-0.2) * beta_vs(mkt, R["SXRV.DE"]))))
estres.append(dict(escenario="Euro +10 % frente al dólar (con cobertura)", tipo="Hipotético (beta)", cartera=float(np.log(1.1) * fx_beta), benchmark=float(np.log(1.1) * beta_vs(mkt, fx))))
estres.append(dict(escenario="Euro +10 % frente al dólar (sin cobertura)", tipo="Hipotético (beta)", cartera=float(np.log(1.1) * fx_beta_unh), benchmark=float(np.log(1.1) * beta_vs(mkt, fx))))
# peores 4 semanas del MSCI World en la ventana
m4 = mkt.rolling(4).sum(); p4 = P.rolling(4).sum()
end = m4.idxmin(); estres.append(dict(escenario=f"Peor mes del MSCI World (4 semanas hasta {end})", tipo="Histórico", cartera=float(p4[end]), benchmark=float(m4[end])))
end2 = p4.idxmin()
if end2 != end: estres.append(dict(escenario=f"Peor mes de la cartera (4 semanas hasta {end2})", tipo="Histórico", cartera=float(p4[end2]), benchmark=float(m4[end2])))
for e in estres: e["cartera"] = float(np.expm1(e["cartera"])); e["benchmark"] = float(np.expm1(e["benchmark"]))

# ---------------- métricas por activo ----------------
act_rows = []
for i in range(n):
    rp_ = rc0[i] / w0[i]
    sig_ = "Reducir" if (efic[i] < 0.85 and rp_ > 1.15) or efic[i] < 0.5 else ("Aumentar" if efic[i] > 1.2 and rp_ <= 1.5 else "Mantener")
    act_rows.append(dict(activo=A.activo[i], cluster=A.cluster[i], peso=float(w0[i]), contrib_riesgo=float(rc0[i]), riesgo_peso=float(rc0[i] / w0[i]),
                         rent_hist=float(hist[i]), rent_capm=float(capm[i]), rent_mezcla=float(mu_blend[i]), alfa=float(alpha[i]), beta=float(beta_m[i]),
                         beta_cartera=float(beta_p[i]), eficiencia_marginal=float(efic[i]), captura_alcista=caps[i][0], captura_bajista=caps[i][1],
                         senal=sig_, peso_max_sharpe=float(w_ms[i]), peso_misma_rent=float(w_sr[i])))
AE = pd.DataFrame(act_rows)

# pares redundantes
C = R[cols].corr().values; pares = []
for i in range(n):
    for j in range(i + 1, n):
        if C[i, j] >= 0.85:
            pares.append(dict(activo_a=A.activo[i], activo_b=A.activo[j], correlacion=float(C[i, j]), peso_conjunto=float(w0[i] + w0[j]),
                              bloque_a=A.cluster[i], bloque_b=A.cluster[j]))
pares.sort(key=lambda d: -d["correlacion"])

# ---------------- diagnóstico ----------------
d = pd.concat([P, mkt], axis=1).dropna(); act = d.iloc[:, 0] - d.iloc[:, 1]
te = float(act.std() * np.sqrt(52)); ir = float((ann(P) - mkt_ann) / te)
alpha_p = float(ann(P) - (RF + beta_vs(P, mkt) * (mkt_ann - RF)))
q = np.quantile(P, 0.05); cvar = float(-np.expm1(P[P <= q].mean()))
tech_w, tech_r = bcl("Tecnología"), float(rc0[cl_idx["Tecnología"]].sum())
hhi = float(np.sum((w0 / WT) ** 2))
diag = [
    dict(clave="ratio_diversificacion", metrica="Ratio de diversificación", valor=cur["dr"], formato="x", referencia=">1,5 bien diversificada",
         lectura="La diversificación entre activos es limitada" if cur["dr"] < 1.5 else "Buena diversificación entre activos"),
    dict(clave="n_apuestas", metrica="Número efectivo de apuestas de riesgo", valor=cur["neb"], formato="n", referencia=f"de {n} activos",
         lectura=f"El riesgo se comporta como si hubiera solo {cur['neb']:.0f} posiciones independientes"),
    dict(clave="n_efectivo_pesos", metrica="Número efectivo de posiciones (por peso)", valor=float(1 / hhi), formato="n", referencia=f"de {n} activos",
         lectura="Pesos razonablemente repartidos" if 1 / hhi > 12 else "Pesos concentrados"),
    dict(clave="riesgo_tecnologia", metrica="Riesgo aportado por Tecnología", valor=tech_r, formato="pct", referencia=f"peso {tech_w:.0%}",
         lectura=f"Tecnología aporta {tech_r / tech_w:.1f} veces más riesgo que su peso"),
    dict(clave="correlacion_media", metrica="Correlación media entre activos", valor=float((C.sum() - n) / (n * n - n)), formato="d2", referencia="<0,5 deseable",
         lectura="Activos muy correlacionados entre sí" if (C.sum() - n) / (n * n - n) > 0.5 else "Correlación moderada"),
    dict(clave="captura_alcista", metrica="Captura alcista frente al MSCI World", valor=cap_p[0], formato="pct", referencia=">100 % sube más que el índice", lectura=""),
    dict(clave="captura_bajista", metrica="Captura bajista frente al MSCI World", valor=cap_p[1], formato="pct", referencia="<100 % cae menos que el índice",
         lectura="Cae más que el índice en semanas negativas" if cap_p[1] > 1 else "Cae menos que el índice en semanas negativas"),
    dict(clave="alfa_jensen", metrica="Alfa de Jensen anual", valor=alpha_p, formato="pct", referencia="rentabilidad no explicada por la beta",
         lectura="Genera valor por encima de su riesgo de mercado" if alpha_p > 0 else "No compensa su riesgo de mercado"),
    dict(clave="tracking_error", metrica="Tracking error frente al MSCI World", valor=te, formato="pct", referencia="desviación frente al índice", lectura=""),
    dict(clave="ratio_informacion", metrica="Ratio de información", valor=ir, formato="d2", referencia=">0,5 buena gestión activa",
         lectura="Buena relación exceso/desviación" if ir > 0.5 else "Exceso de rentabilidad bajo para la desviación asumida"),
    dict(clave="cvar95", metrica="CVaR 95 % semanal", valor=cvar, formato="pct", referencia="pérdida media en el 5 % peor de semanas", lectura=""),
    dict(clave="asimetria", metrica="Asimetría de rentabilidades semanales", valor=float(P.skew()), formato="d2", referencia="<0 colas negativas",
         lectura="Cola izquierda más pesada (caídas bruscas)" if P.skew() < 0 else "Sin sesgo negativo"),
    dict(clave="curtosis", metrica="Curtosis en exceso", valor=float(P.kurt()), formato="d2", referencia=">0 colas gruesas", lectura=""),
    dict(clave="beta_divisa", metrica="Sensibilidad al EUR/USD (con cobertura)", valor=fx_beta, formato="d2", referencia=f"sin cobertura {fx_beta_unh:.2f}",
         lectura="La cobertura sobrecompensa la exposición al dólar" if fx_beta > 0.05 else ("Exposición al dólar residual" if fx_beta < -0.15 else "Exposición al dólar bien neutralizada")),
]

# ---------------- recomendaciones ----------------
pct = lambda x: f"{x * 100:.1f} %".replace(".", ",")
red = AE[AE.senal == "Reducir"].sort_values("eficiencia_marginal"); aum = AE[AE.senal == "Aumentar"].sort_values("eficiencia_marginal", ascending=False)
over = AE[AE.riesgo_peso > 1.25].sort_values("riesgo_peso", ascending=False)
es = {e["escenario"]: e for e in esc_rows}
rec = []
rec.append(dict(orden=1, prioridad="Alta", area="Concentración de riesgo",
    hallazgo=f"Tecnología pesa {pct(tech_w)} pero aporta {pct(tech_r)} del riesgo; {len(over)} activos aportan más de 1,25 veces su peso en riesgo ({', '.join(over.activo.head(4))}).",
    accion="Limitar el riesgo del bloque tecnológico (por ejemplo, un presupuesto de riesgo máximo del 50 %) recortando las posiciones de mayor beta y volatilidad.",
    impacto=f"La cartera «misma rentabilidad, menos riesgo» baja la volatilidad de {pct(es['actual']['volatilidad'])} a {pct(es['misma_rent_menos_riesgo']['volatilidad'])} y el riesgo tecnológico a {pct(es['misma_rent_menos_riesgo']['riesgo_tecnologia'])}."))
if pares:
    top = pares[:4]
    rec.append(dict(orden=2, prioridad="Alta", area="Solapamiento entre fondos",
        hallazgo=f"{len(pares)} pares de activos tienen correlación igual o superior a 0,85; el más alto: {top[0]['activo_a']} / {top[0]['activo_b']} ({top[0]['correlacion']:.2f}).".replace("0.", "0,"),
        accion="Consolidar fondos que replican la misma exposición (Nasdaq-100 vía ETF y futuro, fondos tecnológicos globales) y liberar peso para temáticas menos correlacionadas.",
        impacto=f"Reduce comisiones y duplicidades sin perder exposición; el número efectivo de apuestas es solo {cur['neb']:.1f} de {n}.".replace(".", ",", 1)))
if len(red):
    rec.append(dict(orden=3, prioridad="Media", area="Eficiencia por activo",
        hallazgo=f"{len(red)} activos rinden menos por unidad de riesgo que la cartera o consumen bastante más riesgo del que pesan: {', '.join(red.activo.head(5))}.",
        accion="Revisar la tesis de inversión de estas posiciones; reducir o sustituir las que mantengan alfa negativo y alta contribución al riesgo.",
        impacto="Mejora el Sharpe de la cartera al reasignar riesgo hacia posiciones con mejor rentabilidad por unidad de riesgo."))
if len(aum):
    rec.append(dict(orden=4, prioridad="Media", area="Oportunidades de aumento",
        hallazgo=f"{len(aum)} activos mejoran el binomio rentabilidad/riesgo de la cartera en el margen: {', '.join(aum.activo.head(5))}.",
        accion="Considerar aumentar su peso dentro de los límites de bloque, priorizando los de baja correlación con la cartera.",
        impacto=f"La cartera de máximo Sharpe eleva el Sharpe esperado de {es['actual']['sharpe']:.2f} a {es['max_sharpe']['sharpe']:.2f} con una rotación del {pct(es['max_sharpe']['rotacion'])}.".replace("0.", "0,")))
rec.append(dict(orden=5, prioridad="Media" if cap_p[1] > 1 else "Baja", area="Comportamiento en caídas",
    hallazgo=f"La cartera captura {pct(cap_p[1])} de las caídas semanales del MSCI World y {pct(cap_p[0])} de las subidas; máxima caída {pct(mdd(P))} y CVaR semanal {pct(cvar)}.",
    accion="Reforzar bloques defensivos (agua, salud, envejecimiento) o una pequeña estrategia de cobertura de renta variable (futuros o puts sobre Nasdaq) para recortar la cola izquierda.",
    impacto=f"Una caída del 20 % del MSCI World supondría aproximadamente {pct(estres[1]['cartera'])} para la cartera actual."))
rec.append(dict(orden=6, prioridad="Baja" if abs(fx_beta) < 0.15 else "Media", area="Divisa",
    hallazgo=f"El nocional de la cobertura EUR/USD es {pct(W_FX)} del patrimonio; la sensibilidad de la cartera al EUR/USD pasa de {fx_beta_unh:.2f} sin cobertura a {fx_beta:.2f} con ella.".replace("0.", "0,").replace("-0,", "−0,"),
    accion="Ajustar el nocional de la cobertura a la exposición real al dólar (incluida la de los subyacentes de los fondos en EUR) para que la sensibilidad quede próxima a cero.",
    impacto="Evita que el resultado dependa del tipo de cambio en lugar de la selección temática."))
rec.append(dict(orden=7, prioridad="Baja", area="Gestión activa",
    hallazgo=f"Alfa de Jensen anual de {pct(alpha_p)}, tracking error de {pct(te)} y ratio de información de {ir:.2f} frente al MSCI World.".replace("0.", "0,").replace("1.", "1,"),
    accion="Establecer un presupuesto de tracking error y medir trimestralmente si cada bloque temático añade alfa frente a su índice de referencia.",
    impacto="Permite decidir con datos qué temáticas mantener y cuáles sustituir por exposición indexada más barata."))

code = open(__file__).read()
meta = [dict(label="calc_mejoras.py", value=code, type="code", lang="python"),
        dict(label="Entrada", value="retornos_semanales_bp.csv + Cartera_Claude_Diciembre_2026.xlsx"),
        dict(label="Supuestos", value="rf 2,0 %; prima de mercado 5,5 %; rentabilidad esperada para optimizar = 50 % CAPM + 50 % histórica; límites 0-10 % por activo y ±10 p.p. por bloque")]
def dump(name, recs):
    json.dump(dict(rows=json.loads(json.dumps(recs)), meta=meta), open(f"{out_dir}/{name}.json", "w"), ensure_ascii=False)
dump("diagnostico", diag); dump("eficiencia", AE.to_dict("records")); dump("pares", pares); dump("escenarios", esc_rows)
dump("pesos_escenarios", pes_rows); dump("frontera", fr_rows); dump("estres", estres); dump("recomendaciones", rec)
print(pd.DataFrame(esc_rows).round(3).to_string()); print(pd.DataFrame(diag)[["metrica", "valor", "lectura"]].to_string())
print(AE[["activo", "peso", "riesgo_peso", "alfa", "eficiencia_marginal", "senal", "peso_max_sharpe", "peso_misma_rent"]].round(3).to_string())
print(pd.DataFrame(pares).round(3).to_string()); print(pd.DataFrame(estres).round(3).to_string())
for r in rec: print(r["area"], "|", r["hallazgo"], "|", r["impacto"])
