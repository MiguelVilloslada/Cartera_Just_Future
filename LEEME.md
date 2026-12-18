# Cuadro de mandos de la cartera JUST FUTURE: página web

## Contenido

| Fichero | Para qué sirve |
|---|---|
| `docs/index.html` | La página. Funciona sola: lleva los datos dentro y carga d3 desde cdnjs. |
| `docs/datos.json` | Datos que la página usa cuando está alojada en un servidor (sustituyen a los incluidos). |
| `actualizar_datos.py` | Descarga precios, recalcula todo y regenera `docs/`. |
| `calc_cartera.py`, `calc_mejoras.py` | Cálculos de rentabilidad, riesgo, escenarios y propuestas de mejora. |
| `build_web.py`, `plantilla_pagina.html` | Montan la página a partir de los cálculos. |
| `Cartera_Claude_Diciembre_2026.xlsx` | Composición y pesos. Para cambiar la cartera, edita este Excel. |
| `.github/workflows/actualizar.yml` | Tarea semanal de GitHub Actions que lo actualiza todo sola. |

## Publicar la página

Sube el contenido de `docs/` a cualquier alojamiento estático: tu servidor, Netlify, Cloudflare Pages, GitHub Pages o la intranet. Si abres `index.html` con doble clic, se ve con los datos incluidos.

## Actualizar a mano

```
pip install yfinance pandas numpy scipy openpyxl
python actualizar_datos.py
```

Después, vuelve a subir `docs/datos.json` (o la carpeta `docs/` completa).

## Actualización automática con GitHub (gratis)

1. Crea un repositorio y sube esta carpeta tal cual, incluida `.github/`.
2. En *Settings → Pages*, publica la rama principal desde la carpeta `/docs` (o usa Netlify o Cloudflare apuntando a `docs/`).
3. Cada sábado la tarea descarga los precios, recalcula, guarda el nuevo `datos.json` y la web se actualiza sola. Desde *Actions → Actualizar cuadro de mandos → Run workflow* puedes lanzarla cuando quieras.

**Privacidad:** en GitHub Pages con un plan gratuito la web es pública, aunque el repositorio sea privado. Si la composición de la cartera es confidencial, publica en un alojamiento con contraseña (por ejemplo Cloudflare Pages con Cloudflare Access, o Netlify con protección por contraseña) o en la intranet.

## Fuente de precios

Se usa Yahoo Finance mediante la librería `yfinance`. Es gratuita pero no es oficial: Yahoo puede cambiar o limitar el acceso y sus condiciones restringen el uso comercial. Para un uso profesional conviene sustituir la función `descargar()` de `actualizar_datos.py` por una fuente con licencia (API de Bloomberg o Refinitiv, EODHD, Twelve Data, Financial Modeling Prep…). Esa función solo tiene que devolver, para cada serie, los precios de cierre con su fecha. La clave de la API se guarda como *secret* del repositorio, nunca en la página.

Por qué no se descargan los precios desde el navegador: Yahoo no permite peticiones directas desde otras webs (CORS), y una API de pago obligaría a dejar la clave visible en la página. Hacerlo en el servidor, una vez por semana, es más seguro y la página carga al instante.
