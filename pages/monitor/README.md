# Dashboard del CEER (`pages/monitor/`)

Dashboard económico con gráficos históricos (BCRA, NY Fed, BLS, Ámbito, BYMA, data912).
Lo desarrolló el equipo del CEER. Se integró al sitio del CER: desde
`pages/ceer.html` → botón **"Abrir el dashboard"**.

## Archivos

| Archivo | Qué es |
|---|---|
| `index.html` | El dashboard (Chart.js). Carga `datos_historicos.json` (mismo directorio). |
| `datos_historicos.json` | Series históricas ya procesadas (~540 KB). **Es lo que hay que mantener actualizado.** |
| `indec-ceer.json` | Datos del INDEC que procesa el CEER y no vienen de la API de series: minería (IPI minero y rubros), capacidad instalada (UCI) por bloque, PIB trimestral, turismo internacional y dotación del Estado nacional. Lo escribe solo, una vez por hora si cambió, el panel de miembros del CEER (`panel-miembros-ceer`, `worker/puente-monitor.js`) a partir del bot de publicaciones. No editar a mano. Las series de los índices propios (IPCEER, ISCEER) no van acá. |
| `bot_monetario.py` | Script Python que reconstruye el JSON: baja BCRA, ITCRM, bandas, etc. |
| `bonos.py` | TIR de bonos en dólares de la Nación y las provincias (lo usa el bot). |
| `ceer_*.png`, `ceer blanco 1.png` | Logos del dashboard. |

El dashboard es estático (no necesita backend). Lo único que "envejece" es
`datos_historicos.json`.

## Mantener los datos al día

### Automático — GitHub Action (recomendado)

El workflow `.github/workflows/monitor-datos.yml` corre `bot_monetario.py` los
días hábiles a las 08:17 y a las 19:43 de Argentina (la segunda, después del
cierre de BYMA) y hace `commit` del `datos_historicos.json` nuevo en `main`.
No hay que configurar nada; también se puede correr a mano desde la pestaña
**Actions → Actualizar datos del dashboard → Run workflow**.

> Opcional: si el bot necesita la API de ArgenStats, cargá el secret
> `ARGENSTATS_API_KEY` en Settings → Secrets and variables → Actions.

### A mano

En una compu con Python:

```
pip install pandas requests openpyxl
cd pages/monitor
python bot_monetario.py
```
y commiteás el `datos_historicos.json` actualizado.

## Notas del bot

- El IPC de EE.UU. (BLS) se toma de un `SeriesReport*.xlsx` bajado a mano de
  bls.gov y puesto en esta carpeta. Si no está, el bot conserva el último valor
  conocido (lee el JSON anterior como "memoria").
- Genera temporales `*_temp.xlsx` que borra solo (están en `.gitignore`).
- BCRA / ITCRM / bandas: sin API key.

## TIR de bonos (`bonos.py`)

- **Fuente diaria:** el resumen diario de mercado de BYMA (www.iamc.com.ar), que
  publica la TIR de cada bono al cierre y guarda solo 30 días en `h/<fecha>/`.
  Cada corrida baja los días que faltan (la lista queda en `bonos.ruedas_byma`
  del JSON). **Hay que correr el bot al menos una vez cada 30 días hábiles**:
  lo que BYMA borra no se puede recuperar.
- **Historia de la Nación (desde 2021):** TIR calculada con el cierre en dólares
  MEP de data912.com y el flujo de la reestructuración 2020. Misma convención
  que BYMA (tasa efectiva anual, act/365, liquidación T+1); con el precio de
  BYMA reproduce su TIR hasta el cuarto decimal.
- **Provincias:** solo desde que se guarda BYMA (14/10/2026); no hay precios
  históricos abiertos en dólares.
- Claves en el JSON: `tir_<ticker>` en `diario` y `mensual` (último dato del mes),
  y `bonos.curva` con la curva del último cierre (TIR y duration modificada).

## Respaldo

Antes de sumar las secciones con `indec-ceer.json` (minería, capacidad instalada, PIB, dotación del Estado y turismo,
8 de diciembre de 2026) quedó un respaldo del monitor en la rama `respaldo/monitor-2026-12-08`. Para volver a esa versión:
`git checkout respaldo/monitor-2026-12-08 -- pages/monitor` y commit.
