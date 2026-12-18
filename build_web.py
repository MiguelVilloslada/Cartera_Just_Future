"""Genera index.html (página autónoma del cuadro de mandos) y datos.json.

Uso:  python build_web.py <carpeta_json_cartera> <carpeta_json_mejoras> <plantilla_pagina.html> <carpeta_salida>
La página usa los datos incluidos en el propio HTML y, si encuentra un datos.json junto a ella
(al estar alojada en un servidor web), usa ese fichero, que es el que actualiza actualizar_datos.py.
"""
import json, sys, os, datetime as dt

dir_a, dir_b, plantilla, out = sys.argv[1:5]
ids_a = ["activos", "kpi", "clusters", "serie", "correlaciones"]
ids_b = ["diagnostico", "eficiencia", "escenarios", "estres", "frontera", "pares", "pesos_escenarios", "recomendaciones"]
datos = {}
for d, ids in ((dir_a, ids_a), (dir_b, ids_b)):
    for i in ids:
        datos[i] = json.load(open(os.path.join(d, i + ".json")))["rows"]
fecha_datos = datos["serie"][-1]["semana"]
bundle = {"generado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "fecha_datos": fecha_datos, "datasets": datos}
os.makedirs(out, exist_ok=True)
open(os.path.join(out, ".nojekyll"), "w").close()   # GitHub Pages: publicar tal cual, sin Jekyll
json.dump(bundle, open(os.path.join(out, "datos.json"), "w"), ensure_ascii=False, separators=(",", ":"))

page = open(plantilla).read()
page = page.replace('<meta name="dash-one-writer">\n', "").replace('<meta name="dash-form" content="dashboard">\n', "")
page = page.replace('<h1>Cartera JUST FUTURE · rentabilidad y riesgo</h1>',
                    '<h1>Cartera JUST FUTURE · rentabilidad y riesgo</h1>\n    <p class="sub" id="fecha-datos">Datos hasta la semana del <b data-draw="fecha">—</b> · actualizado <span data-draw="generado">—</span></p>')

TOKENS = """
:root{
  --font-anthropic-sans: "Inter","Segoe UI",system-ui,-apple-system,Arial,sans-serif;
  --font-anthropic-serif: "Source Serif 4",Georgia,"Times New Roman",serif;
  --cds-font-size-caption:12px;--cds-font-size-body:14px;--cds-font-size-heading:17px;--cds-font-size-title:28px;--cds-font-weight-medium:600;
  --cds-gap-xs:4px;--cds-gap-sm:8px;--cds-gap-md:14px;--cds-gap-lg:20px;--cds-gap-xl:28px;
  --cds-pad-xs:4px;--cds-pad-sm:6px;--cds-pad-md:10px;--cds-pad-lg:18px;--cds-pad-xl:28px;--cds-radius:10px;
  --color-fg:#1c1f26;--color-fg-muted:#5f6672;--color-bg:#f4f4f1;--color-panel:#ffffff;--color-border-line:#e2e2dc;
  --color-ok:#1e7b4f;--color-warn:#b7791f;--color-bad:#c0392b;
  --cds-chart-muted:#a7adb7;--cds-chart-grid:#ececea;--cds-chart-axis:#c9ccd1;--cds-chart-reference:#8b919b;--cds-chart-status-critical:#c0392b;
  --cds-text-secondary:#5f6672;--cds-surface-popover:#ffffff;--cds-border:#d9dbe0;--cds-shadow-popover:0 6px 20px rgba(0,0,0,.12);
  --s1:#2e6f8e;--s2:#d9774b;--s3:#7a5195;--s4:#c9a227;--s5:#3d405b;--s6:#5aa17f;
}
@media (prefers-color-scheme: dark){:root{
  --color-fg:#ecedef;--color-fg-muted:#a3a8b2;--color-bg:#15171b;--color-panel:#1e2127;--color-border-line:#30343c;
  --color-ok:#4cc38a;--color-warn:#e0a944;--color-bad:#f07167;
  --cds-chart-muted:#6b7280;--cds-chart-grid:#2a2e35;--cds-chart-axis:#3c414a;--cds-chart-reference:#8b919b;--cds-chart-status-critical:#f07167;
  --cds-text-secondary:#a3a8b2;--cds-surface-popover:#262a31;--cds-border:#3c414a;--cds-shadow-popover:0 6px 20px rgba(0,0,0,.5);
  --s1:#6fb3d2;--s2:#f0a07a;--s3:#b48ad6;--s4:#e3c25a;--s5:#9aa0c7;--s6:#7cc9a3;
}}
html,body{margin:0;background:var(--color-bg);color:var(--color-fg);font-family:var(--font-anthropic-sans);font-size:var(--cds-font-size-body)}
#dash-root{max-width:1280px;margin:0 auto;padding:28px 20px 48px}
.dash-skeleton{color:transparent!important;background:linear-gradient(90deg,var(--color-border-line),transparent,var(--color-border-line));border-radius:6px;min-width:60px}
.pie{margin-top:32px;font-size:12px;color:var(--color-fg-muted)}
"""

SHIM = """
<script>
/* Sustituto mínimo de la API del cuadro de mandos de Claude para funcionar como página independiente */
(function(){
  let DATA = null, META = {};
  const draws = new Map(), onDatas = [];
  const visible = el => !!(el.offsetParent || el.getClientRects().length) && !el.closest("[hidden]");
  function run(name){
    const fn = draws.get(name); if (!fn) return;
    document.querySelectorAll('[data-draw="' + name + '"]').forEach(el => { if (visible(el)) { try { fn(el); } catch (e) { console.error(name, e); } } });
  }
  function runAll(){ onDatas.forEach(f => { try { f(); } catch (e) { console.error(e); } }); draws.forEach((_, n) => run(n)); }
  window.dash = {
    colors: ["var(--s1)","var(--s2)","var(--s3)","var(--s4)","var(--s5)","var(--s6)"],
    data(id){
      if (!DATA) return {status: "loading", data: [], columns: []};
      const rows = DATA[id]; if (!rows) return {status: "missing", data: [], columns: []};
      return {status: "ok", data: rows, columns: rows.length ? Object.keys(rows[0]) : [], meta: META};
    },
    draw(name, fn){ if (fn) { draws.set(name, typeof fn === "function" ? fn : fn.update); } else run(name); },
    onData(fn){ onDatas.push(fn); },
    setLink(name){ try { history.replaceState(null, "", "#" + name); } catch (e) {} },
    params(){ return {}; }, setParams(){}, resetParams(){}, refresh(){}, calc(){}, loader(){}
  };
  window.__dashStart = async function(embedded){
    let bundle = embedded;
    if (location.protocol !== "file:") try {
      const r = await fetch("datos.json", {cache: "no-store"});
      if (r.ok) { const j = await r.json(); if (j && j.datasets) bundle = j; }
    } catch (e) { /* abierto como fichero local: se usan los datos incluidos */ }
    DATA = bundle.datasets; META = {generado: bundle.generado, fecha: bundle.fecha_datos};
    draws.set("fecha", el => { const [y,m,d] = META.fecha.split("-"); el.textContent = d + "/" + m + "/" + y; });
    draws.set("generado", el => { el.textContent = META.generado; });
    document.querySelectorAll(".dash-skeleton").forEach(e => e.classList.remove("dash-skeleton"));
    runAll();
    let t; window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(runAll, 150); });
    new MutationObserver(ms => { if (ms.some(m => m.attributeName === "hidden")) requestAnimationFrame(runAll); })
      .observe(document.getElementById("dash-root"), {attributes: true, subtree: true, attributeFilter: ["hidden"]});
  };
})();
</script>
"""

html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cartera JUST FUTURE · rentabilidad y riesgo</title>
<meta name="robots" content="noindex">
<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script>
<style>{TOKENS}</style>
{SHIM}
</head>
<body>
<div id="dash-root">
{page}
<p class="pie">Precios semanales ajustados (Yahoo Finance) convertidos a EUR. Rentabilidades esperadas y carteras alternativas son estimaciones basadas en datos pasados; no constituyen recomendación de inversión.</p>
</div>
<script id="datos-incluidos" type="application/json">{json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")}</script>
<script>__dashStart(JSON.parse(document.getElementById("datos-incluidos").textContent));</script>
</body>
</html>
"""
open(os.path.join(out, "index.html"), "w").write(html)
print("ok", os.path.getsize(os.path.join(out, "index.html")), fecha_datos)
