"""Recolector de FRED para el Laboratorio de Liquidez.
Baja 4 series públicas de FRED (sin clave), las valida y guarda fred_liquidez.json.
Si una serie falla, conserva la anterior. Si no hay nada que conservar, termina con error
(GitHub te avisa por correo). Solo usa la librería estándar de Python."""
import csv, io, json, os, sys, time, urllib.request
from datetime import date, datetime, timezone

SERIES = ["WALCL", "WTREGEN", "DTWEXBGS", "DFII10"]
BASE = os.environ.get("FRED_BASE", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=")
SALIDA = os.environ.get("FRED_SALIDA", "fred_liquidez.json")
DESDE = "2016-01-01"      # el Laboratorio usa BTC desde 2017; esto lo deja liviano
MAX_ATRASO_DIAS = 45      # si el último dato es más viejo, se considera sospechoso


def bajar(id_):
    url = BASE + id_
    ultimo = None
    for intento in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (recolector-fred)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8-sig")
        except Exception as e:
            ultimo = e
            time.sleep(3 * (intento + 1))
    raise RuntimeError(f"{id_}: no respondió ({ultimo})")


def leer(texto, id_):
    filas = list(csv.reader(io.StringIO(texto)))
    if len(filas) < 2 or id_ not in [c.strip().upper() for c in filas[0]]:
        raise ValueError(f"{id_}: el CSV no trae la columna esperada")
    out = []
    for f in filas[1:]:
        if len(f) < 2:
            continue
        d, v = f[0].strip(), f[1].strip()
        if d < DESDE or v in ("", "."):
            continue
        try:
            out.append([d, float(v)])
        except ValueError:
            continue
    out.sort(key=lambda p: p[0])
    if len(out) < 100:
        raise ValueError(f"{id_}: muy pocos datos ({len(out)})")
    atraso = (date.today() - date.fromisoformat(out[-1][0])).days
    if atraso > MAX_ATRASO_DIAS:
        raise ValueError(f"{id_}: último dato {out[-1][0]} es muy viejo ({atraso} días)")
    return out


def main():
    previo = {}
    if os.path.exists(SALIDA):
        try:
            previo = json.load(open(SALIDA, encoding="utf-8")).get("series", {})
        except Exception:
            previo = {}
    nuevas, errores = {}, []
    for id_ in SERIES:
        try:
            nuevas[id_] = leer(bajar(id_), id_)
            print(f"OK  {id_}: {len(nuevas[id_])} datos, hasta {nuevas[id_][-1][0]}")
        except Exception as e:
            errores.append(str(e))
            print(f"ERR {e}", file=sys.stderr)
            if id_ in previo:
                nuevas[id_] = previo[id_]
                print(f"    conservo la versión anterior de {id_}")
    if any(s not in nuevas for s in SERIES):
        print("Faltan series y no hay versión anterior. Termino con error.", file=sys.stderr)
        sys.exit(1)
    if nuevas == previo:
        print("Sin cambios: no se reescribe el archivo.")
    else:
        datos = {"actualizado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "series": nuevas}
        with open(SALIDA, "w", encoding="utf-8") as f:
            json.dump(datos, f, separators=(",", ":"))
        print("Archivo escrito:", SALIDA)
    if errores:
        sys.exit(1)  # marca la corrida en rojo para que te enteres, aunque se conservó lo anterior


if __name__ == "__main__":
    main()
