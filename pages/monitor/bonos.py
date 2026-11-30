"""TIR de bonos en dólares de la Nación y las provincias.

Dos fuentes:

1. Resumen diario de mercado de BYMA (www.iamc.com.ar). Publica la TIR de cada
   bono al cierre, para la Nación y las provincias, y guarda los últimos 30 días
   en h/<fecha>/. Es la fuente principal: cada corrida baja los días que faltan.

2. Para la historia larga de los bonos de la Nación (desde 2021), la TIR se
   calcula con el precio de cierre en dólares MEP de data912.com y el flujo de
   fondos de los bonos de la reestructuración de 2020. Se usa la misma
   convención que BYMA: precio en dólares por 100 de valor nominal original,
   tasa efectiva anual, días corridos / 365, liquidación T+1 (T+2 antes del
   27/05/2024). Con el precio de BYMA, este cálculo da la misma TIR que BYMA
   hasta el cuarto decimal en los 11 bonos.

   Las provincias no tienen historia larga: data912 no publica sus precios en
   dólares y sus flujos pasados no están disponibles en una fuente abierta.
   Su serie arranca con el archivo de 30 días de BYMA y crece día a día.
"""
import json
import re
from datetime import date, timedelta

import pandas as pd
import requests

BYMA = 'https://www.iamc.com.ar/'
DATA912 = 'https://data912.com/historical/bonds/'
HEADERS = {'User-Agent': 'Mozilla/5.0 (compatible; monitor-ceer)'}

# Ticker de BYMA -> (emisor, nombre corto). La clave del JSON es "tir_" + ticker en minúsculas.
NACION = {
    'GD29': 'Global 2029', 'GD30': 'Global 2030', 'GD35': 'Global 2035', 'GD38': 'Global 2038',
    'GD41': 'Global 2041', 'GD46': 'Global 2046',
    'AL29': 'Bonar 2029', 'AL30': 'Bonar 2030', 'AL35': 'Bonar 2035', 'AE38': 'Bonar 2038', 'AL41': 'Bonar 2041',
    'AO27': 'Bonar 2027', 'AO28': 'Bonar 2028', 'AO29': 'Bonar 2029 (oct.)', 'AN29': 'Bonar 2029 (nov.)',
}
PROVINCIAS = {
    'BA37D': ('Buenos Aires', 'PBA 2037'),
    'BDC33': ('CABA', 'CABA 2033'), 'BDC36': ('CABA', 'CABA 2036'),
    'CO32': ('Córdoba', 'Córdoba 2032'), 'CO35': ('Córdoba', 'Córdoba 2035'),
    'SFD34': ('Santa Fe', 'Santa Fe 2034'),
    'NDG34': ('Neuquén', 'Neuquén 2034'), 'NDT25': ('Neuquén', 'Neuquén 2030 (TICADE)'),
    'PUA36': ('Chubut', 'Chubut 2036'),
    'ERM33': ('Entre Ríos', 'Entre Ríos 2033'),
    'PMM29': ('Mendoza', 'Mendoza 2029'),
}
TICKERS = list(NACION) + list(PROVINCIAS)


def col(tk):
    return 'tir_' + tk.lower()


# ---------------------------------------------------------------------------
# 1. BYMA
# ---------------------------------------------------------------------------
def _registros(html):
    """Primer registro de cada bono en la página (el del día; los siguientes son comparaciones)."""
    dec = json.JSONDecoder()
    out = {}
    for m in re.finditer(r'\{"tk":"([A-Z0-9]+)"', html):
        tk = m.group(1)
        if tk not in TICKERS or tk in out:
            continue
        try:
            o, _ = dec.raw_decode(html, m.start())
        except ValueError:
            continue
        if 'ytm' in o and 'em' in o:
            out[tk] = o
    return out


def _valida(ytm):
    # Fuera de este rango son bonos en default o precios sin operar.
    return ytm is not None and -5 < ytm < 100


def fetch_byma(fechas_conocidas=()):
    """Baja el último cierre y los días del archivo que todavía no están en el JSON.

    Devuelve (DataFrame diario con columnas tir_*, curva del último día o None).
    """
    print("Descargando TIR de bonos (BYMA)...")
    filas, curva = [], None
    try:
        idx = requests.get(BYMA + 'h/indice.json', headers=HEADERS, timeout=30).json()
        ultimo, ruedas = idx.get('ultimo'), idx.get('ruedas', [])
    except Exception as e:
        print(f"  -> Error índice BYMA: {e}")
        ultimo, ruedas = None, []
    pendientes = [d for d in ruedas if d == ultimo or d not in set(fechas_conocidas)]
    if not ruedas:
        pendientes = [None]  # sin índice: al menos el último cierre
    for d in pendientes:
        url = BYMA if (d is None or d == ultimo) else f'{BYMA}h/{d}/'
        try:
            html = requests.get(url, headers=HEADERS, timeout=60).text
        except Exception as e:
            print(f"  -> Error BYMA {d}: {e}")
            continue
        regs = _registros(html)
        if not regs:
            continue
        if d is None:
            m = re.search(r'"fecha":"(\d{4}-\d{2}-\d{2})"', html)
            d = m.group(1) if m else None
            if d is None:
                continue
        fila = {'fecha': d}
        for tk, o in regs.items():
            if _valida(o.get('ytm')):
                fila[col(tk)] = round(o['ytm'], 4)
        filas.append(fila)
        if d == ultimo or curva is None:
            curva = _curva(d, regs)
    print(f"  -> {len(filas)} ruedas de BYMA")
    df = pd.DataFrame(filas)
    if not df.empty:
        df['fecha'] = pd.to_datetime(df['fecha'])
    return df, curva


def _curva(fecha, regs):
    bonos = []
    for tk, o in regs.items():
        if not _valida(o.get('ytm')) or o.get('dm') is None:
            continue
        if tk in NACION:
            grupo, emisor, nombre = 'Nación', 'Estado Nacional', NACION[tk]
        else:
            grupo, (emisor, nombre) = 'Provincias', PROVINCIAS[tk]
        bonos.append({'tk': tk, 'grupo': grupo, 'emisor': emisor, 'nombre': nombre, 'ley': o.get('ley'),
                      'vto': o.get('fv'), 'tir': round(o['ytm'], 2), 'md': round(o['dm'], 2),
                      'precio': round(o['px'], 2) if o.get('px') is not None else None})
    bonos.sort(key=lambda b: (b['grupo'] != 'Nación', b['md']))
    return {'fecha': fecha, 'fuente': 'BYMA', 'bonos': bonos}


# ---------------------------------------------------------------------------
# 2. Historia de la Nación: precio de data912 + flujo de fondos
# ---------------------------------------------------------------------------
def _semestres(desde, hasta):
    out, (y, m) = [], desde
    while (y, m) <= hasta:
        out.append(date(y, m, 9))
        m += 6
        if m > 12:
            m, y = m - 12, y + 1
    return out


# Amortización (primera y última cuota) y tasas de cupón con el año desde el que rigen
# (cada tasa vale para los períodos que empiezan el 9 de julio de ese año).
_TERMINOS = {
    'GD29': dict(amort=((2025, 1), (2029, 7)), tasas=[(2020, 0.01)]),
    'GD30': dict(amort=((2024, 7), (2030, 7)), primera=4.0,
                 tasas=[(2020, 0.00125), (2021, 0.005), (2023, 0.0075), (2027, 0.0175)]),
    'GD35': dict(amort=((2031, 1), (2035, 7)),
                 tasas=[(2020, 0.00125), (2021, 0.01125), (2022, 0.015), (2023, 0.03625), (2024, 0.04125), (2027, 0.0475), (2028, 0.05)]),
    'GD38': dict(amort=((2027, 7), (2038, 1)),
                 tasas=[(2020, 0.00125), (2021, 0.02), (2022, 0.03875), (2023, 0.0425), (2024, 0.05)]),
    'GD41': dict(amort=((2028, 1), (2041, 7)),
                 tasas=[(2020, 0.00125), (2021, 0.025), (2022, 0.035), (2029, 0.04875)]),
    'GD46': dict(amort=((2025, 1), (2046, 7)),
                 tasas=[(2020, 0.00125), (2021, 0.01125), (2022, 0.015), (2023, 0.03625), (2024, 0.04125), (2027, 0.04375), (2028, 0.05)]),
}
# Ley local: mismo flujo que su par de ley Nueva York.
_PAR = {'GD29': 'GD29', 'GD30': 'GD30', 'GD35': 'GD35', 'GD38': 'GD38', 'GD41': 'GD41', 'GD46': 'GD46',
        'AL29': 'GD29', 'AL30': 'GD30', 'AL35': 'GD35', 'AE38': 'GD38', 'AL41': 'GD41'}


def flujos(tk):
    """Pagos por 100 de valor nominal original: [(fecha, cupón + amortización)]."""
    t = _TERMINOS[_PAR[tk]]
    cuotas = _semestres(*t['amort'])
    if 'primera' in t:
        resto = (100 - t['primera']) / (len(cuotas) - 1)
        amort = {d: (t['primera'] if i == 0 else resto) for i, d in enumerate(cuotas)}
    else:
        amort = {d: 100 / len(cuotas) for d in cuotas}
    vr, out, inicio = 100.0, [], date(2020, 9, 4)
    for d in _semestres((2021, 1), t['amort'][1]):
        if inicio == date(2020, 9, 4):
            cupon = vr * t['tasas'][0][1] * 125 / 360  # primer cupón corto (4/9/2020 a 9/1/2021, 30/360)
        else:
            tasa = [r for y, r in t['tasas'] if date(y, 7, 9) <= inicio][-1]
            cupon = vr * tasa / 2
        a = amort.get(d, 0.0)
        out.append((d, cupon + a))
        vr -= a
        inicio = d
    return out


def _liquidacion(d):
    n = 1 if d >= date(2024, 5, 27) else 2
    while n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def tir(precio, pagos, liq):
    """TIR efectiva anual en %, días corridos / 365. None si no converge."""
    fut = [((d - liq).days / 365, cf) for d, cf in pagos if d > liq]
    if not fut or not precio or precio <= 0:
        return None
    vp = lambda r: sum(cf / (1 + r) ** t for t, cf in fut)
    lo, hi = -0.5, 10.0
    if vp(hi) > precio or vp(lo) < precio:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2
        if vp(mid) > precio:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2 * 100


def fetch_historia_nacion():
    print("Calculando TIR histórica de bonos de la Nación (precios de data912)...")
    df = pd.DataFrame(columns=['fecha'])
    for tk in _PAR:
        try:
            r = requests.get(DATA912 + tk + 'D', headers=HEADERS, timeout=30)
            datos = r.json()
            if not isinstance(datos, list) or not datos:
                continue
        except Exception as e:
            print(f"  -> Error data912 {tk}: {e}")
            continue
        pagos = flujos(tk)
        filas = []
        for x in datos:
            if not x.get('c') or not x.get('v'):
                continue
            d = date.fromisoformat(x['date'])
            v = tir(x['c'], pagos, _liquidacion(d))
            if v is not None and -5 < v < 200:
                filas.append({'fecha': pd.Timestamp(d), col(tk): round(v, 4)})
        if filas:
            df = pd.merge(df, pd.DataFrame(filas), on='fecha', how='outer')
    print(f"  -> {max(len(df) , 0)} días")
    return df
