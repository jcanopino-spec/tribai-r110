"""Sube la hoja 'Cuentas 6 Dígitos' del archivo BCP APB WEB1.xlsx
a la declaración AG2025 de APB ACABADOS CONSTRUCCIONES SAS . BIC.

Replica la lógica de uploadBalanceAction + recalcularForm110Valores:
- elimina balance previo + form110_valores
- inserta balance_prueba + balance_prueba_lineas
- resuelve renglón_110 con overrides empresa + catálogo PUC global
- agrega y normaliza signo para R104 (saldo a favor no aplica · solo balance)
"""
import json
import os
import ssl
import sys
import warnings
from pathlib import Path

import certifi
import openpyxl
import urllib.error
import urllib.request

warnings.filterwarnings("ignore")

SOURCE = Path("/Users/jacp/Library/CloudStorage/OneDrive-Personal/CLAUDE/RENTA_110/APB/BCP APB WEB1.xlsx")
SHEET_NAME = "Cuentas 6 Dígitos"
EMPRESA_ID = "611f915f-ad91-4f99-afa0-80ddd383354e"
DECLARACION_ID = "81d5899c-fc68-446d-adfe-bc300f3246a5"
FILENAME = SOURCE.name

URL = os.environ["NEXT_PUBLIC_SUPABASE_URL"]
KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
CTX = ssl.create_default_context(cafile=certifi.where())


def supa(path, method="GET", body=None, prefer=None):
    headers = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
    if prefer:
        headers["Prefer"] = prefer
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"{URL}/rest/v1/{path}", data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, context=CTX) as r:
            txt = r.read().decode("utf-8")
            return json.loads(txt) if txt else None
    except urllib.error.HTTPError as e:
        print(f"HTTPError {e.code}: {e.read().decode('utf-8')}", file=sys.stderr)
        raise


def read_source():
    wb = openpyxl.load_workbook(SOURCE, read_only=True, data_only=True)
    ws = wb[SHEET_NAME]
    lineas = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] is None:
            continue
        cuenta = "".join(c for c in str(row[0]) if c.isdigit())
        if not cuenta:
            continue
        nombre = str(row[1]).strip() if row[1] is not None else None
        # row[3] = "Saldo Final" (col D, index 3)
        saldo_raw = row[3] if len(row) > 3 else None
        try:
            saldo = float(saldo_raw) if saldo_raw is not None and saldo_raw != "" else 0.0
        except (TypeError, ValueError):
            saldo = 0.0
        lineas.append({"cuenta": cuenta, "nombre": nombre, "saldo": saldo})
    return lineas


def fetch_map(table, key_col, val_col, pucs, extra_filter=""):
    if not pucs:
        return {}
    in_list = ",".join(pucs)
    q = f"{table}?select={key_col},{val_col}&{key_col}=in.({in_list}){extra_filter}"
    rows = supa(q)
    return {r[key_col]: r[val_col] for r in rows}


def resolve_renglones(lineas):
    cands = set()
    for l in lineas:
        cands.add(l["cuenta"])
        if len(l["cuenta"]) >= 6:
            cands.add(l["cuenta"][:4])
        if len(l["cuenta"]) >= 4:
            cands.add(l["cuenta"][:2])

    overrides = fetch_map("puc_overrides", "puc", "renglon_110", cands,
                           extra_filter=f"&empresa_id=eq.{EMPRESA_ID}")
    catalog = fetch_map("puc_accounts", "puc", "renglon_110", cands)

    def resolve(puc):
        if puc in overrides:
            return overrides[puc]
        if catalog.get(puc) is not None:
            return catalog[puc]
        if len(puc) >= 6:
            p4 = puc[:4]
            if p4 in overrides:
                return overrides[p4]
            if catalog.get(p4) is not None:
                return catalog[p4]
        if len(puc) >= 4:
            p2 = puc[:2]
            if p2 in overrides:
                return overrides[p2]
            if catalog.get(p2) is not None:
                return catalog[p2]
        return None

    return [resolve(l["cuenta"]) for l in lineas]


def normalizar(renglon, valor):
    """Misma lógica que recalcular-form110.ts."""
    if renglon == 45:
        return abs(valor)
    if 47 <= renglon <= 57:
        return abs(valor)
    if renglon in (59, 60):
        return abs(valor)
    return valor


def main():
    print(f"Leyendo {SOURCE.name} sheet={SHEET_NAME!r}...")
    lineas = read_source()
    print(f"  {len(lineas)} cuentas leídas")

    # Totales por clase para validar
    from collections import defaultdict
    g = defaultdict(lambda: [0, 0.0])
    for l in lineas:
        c0 = l["cuenta"][:1]
        g[c0][0] += 1
        g[c0][1] += l["saldo"]
    labels = {'1':'Activos','2':'Pasivos','3':'Patrimonio','4':'Ingresos','5':'Gastos','6':'Costos Vta','7':'Costos Prod'}
    print("  Totales por clase:")
    for k in sorted(g):
        n, s = g[k]
        print(f"    {k} {labels.get(k,'?'):<14} {n:>3d} ctas  ${s:>20,.0f}")

    print("Resolviendo renglones contra catálogo PUC + overrides APB...")
    renglones = resolve_renglones(lineas)
    mapeadas = sum(1 for r in renglones if r is not None)
    sin_mapear = [(l["cuenta"], l["nombre"], l["saldo"]) for l, r in zip(lineas, renglones) if r is None]
    print(f"  {mapeadas}/{len(lineas)} mapeadas")
    if sin_mapear:
        sin_mapear.sort(key=lambda x: -abs(x[2]))
        print(f"  Top sin mapear por monto:")
        for c, n, s in sin_mapear[:15]:
            print(f"    {c:<8} {n:<40} ${s:>16,.0f}")

    # ---- DELETE previo ----
    print("Eliminando balance previo + form110_valores...")
    supa(f"balance_pruebas?declaracion_id=eq.{DECLARACION_ID}", method="DELETE")
    supa(f"form110_valores?declaracion_id=eq.{DECLARACION_ID}", method="DELETE")

    # ---- INSERT balance_prueba ----
    print("Insertando balance_prueba...")
    bal = supa(
        "balance_pruebas",
        method="POST",
        body={"declaracion_id": DECLARACION_ID, "filename": FILENAME},
        prefer="return=representation",
    )
    balance_id = bal[0]["id"]

    # ---- INSERT líneas ----
    payload = [
        {"balance_id": balance_id, "cuenta": l["cuenta"], "nombre": l["nombre"],
         "saldo": l["saldo"], "renglon_110": r}
        for l, r in zip(lineas, renglones)
    ]
    print(f"Insertando {len(payload)} líneas...")
    for i in range(0, len(payload), 500):
        supa("balance_prueba_lineas", method="POST", body=payload[i:i + 500], prefer="return=minimal")

    # ---- Recálculo cascada (matches recalcularForm110Valores) ----
    todas = {l["cuenta"] for l in lineas}
    def es_hoja(c):
        return not any(o != c and o.startswith(c) for o in todas if len(o) > len(c))
    agg = {}
    for l, r in zip(lineas, renglones):
        if r is None or not es_hoja(l["cuenta"]):
            continue
        agg[r] = agg.get(r, 0) + l["saldo"]
    rows = []
    for numero, valor in agg.items():
        v = normalizar(numero, valor)
        if v != 0:
            rows.append({"declaracion_id": DECLARACION_ID, "numero": numero, "valor": round(v)})
    if rows:
        print(f"Insertando {len(rows)} renglones en form110_valores...")
        supa("form110_valores", method="POST", body=rows, prefer="return=minimal")

    # ---- Actualizar declaración ----
    supa(
        f"declaraciones?id=eq.{DECLARACION_ID}",
        method="PATCH",
        body={"modo_carga": "balance", "updated_at": "now()"},
        prefer="return=minimal",
    )

    print("\nOK · Resumen:")
    print(f"  balance_id        = {balance_id}")
    print(f"  cuentas insertadas = {len(payload)}")
    print(f"  cuentas mapeadas   = {mapeadas} / {len(lineas)}")
    print(f"  renglones F-110    = {len(rows)}")
    print("\nValores en form110_valores:")
    for r in sorted(rows, key=lambda x: x["numero"]):
        print(f"  R{r['numero']:>3d}: ${r['valor']:>20,}")


if __name__ == "__main__":
    main()
