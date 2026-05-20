"""Limpia el balance de prueba de Rotorr y lo sube a la plataforma Tribai.

Source: /Users/jacp/Downloads/BALANCE DE PRUEBA ENERO A DICIEMBRE 2025 (EXOGENAS)  ROTORR.xlsx
Empresa: ROTORR-MOTOR DE INNOVACION (id 88a1b22c-06e8-435e-98db-3ee5c75dda58)
Declaración: AG 2025 (id 91b3a20e-7cdc-401c-a29f-8f84ebc7a7bf)

Replica la lógica de uploadBalanceAction (src/app/(app)/.../importar/actions.ts):
- elimina balance_pruebas previo de la declaración
- inserta balance_prueba + balance_prueba_lineas
- resuelve renglón_110 (overrides empresa → catálogo global → padre 4d → padre 2d)
- agrega por renglón y hace upsert a form110_valores con signo normalizado
"""
import json
import os
import ssl
import sys
import warnings
from pathlib import Path

import certifi
import openpyxl
import urllib.parse
import urllib.request

warnings.filterwarnings("ignore")

# ---------------- Config ----------------
SOURCE = Path("/Users/jacp/Downloads/BALANCE DE PRUEBA ENERO A DICIEMBRE 2025 (EXOGENAS)  ROTORR.xlsx")
CLEANED_OUT = Path(__file__).resolve().parent.parent / "data" / "output" / "Balance_Rotorr_AG2025_cleaned.xlsx"
EMPRESA_ID = "88a1b22c-06e8-435e-98db-3ee5c75dda58"
DECLARACION_ID = "91b3a20e-7cdc-401c-a29f-8f84ebc7a7bf"
FILENAME = SOURCE.name

URL = os.environ["NEXT_PUBLIC_SUPABASE_URL"]
KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
CTX = ssl.create_default_context(cafile=certifi.where())

# Columnas del archivo source (header en R16)
COL_CUENTA = 2     # B · "CODIGO CUENTA"
COL_NOMBRE = 5     # E · "NOMBRE CUENTA"
COL_SALDO = 19     # S · "SALDO FINAL"
HEADER_ROW = 16


# Renglones COMPUTADOS (no se deben sobreescribir por balance) — extracto de
# src/engine/form110.ts. Si el catálogo PUC asigna estos, se ignoran al agregar.
RENGLONES_COMPUTADOS = {
    46,   # patrimonio líquido
    58,   # total ingresos brutos
    67,   # total costos y deducciones
    72,   # renta líquida
    74,   # renta presuntiva (la calcula el motor)
    75,   # compensaciones
    76,   # rentas exentas
    78,   # renta líquida gravable
    79,   # renta líquida gravable (segunda)
    86,   # impuesto sobre renta líquida
    91, 92, 93, 94, 95,  # TTD
    96, 99,
    100, 101, 102,
    104, 111, 113, 114,
}

# Renglones donde el saldo "natural" tiene signo invertido al cargar desde
# balance (ej. ingresos en cuentas crédito → mostrar positivo). Tomado de
# normalizarSigno en src/engine/utils.ts (simplificado al subset relevante).
# Como referencia el action ya aplica normalizarSigno al valor agregado.


# ---------------- Supabase helpers ----------------
def supa(path, method="GET", body=None, prefer=None):
    headers = {
        "apikey": KEY,
        "Authorization": f"Bearer {KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{URL}/rest/v1/{path}", data=data, method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(req, context=CTX) as r:
            txt = r.read().decode("utf-8")
            return json.loads(txt) if txt else None
    except urllib.error.HTTPError as e:
        print(f"HTTPError {e.code}: {e.read().decode('utf-8')}", file=sys.stderr)
        raise


# ---------------- Lectura del archivo ----------------
def read_source():
    wb = openpyxl.load_workbook(SOURCE, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    lineas = []
    for row in ws.iter_rows(min_row=HEADER_ROW + 1, values_only=True):
        def get(idx):
            return row[idx - 1] if len(row) >= idx else None

        cuenta_raw = get(COL_CUENTA)
        if cuenta_raw is None or str(cuenta_raw).strip() == "":
            continue
        cuenta = "".join(c for c in str(cuenta_raw) if c.isdigit())
        if not cuenta:
            continue
        nombre_raw = get(COL_NOMBRE)
        nombre = str(nombre_raw).strip() if nombre_raw is not None else None
        if nombre == "":
            nombre = None
        saldo_raw = get(COL_SALDO)
        try:
            saldo = float(saldo_raw) if saldo_raw is not None and saldo_raw != "" else 0.0
        except (TypeError, ValueError):
            saldo = 0.0
        # Skip filas decorativas: cuenta corta sin saldo ni nombre
        if saldo == 0 and not nombre and len(cuenta) < 4:
            continue
        lineas.append({"cuenta": cuenta, "nombre": nombre, "saldo": saldo})
    return lineas


# ---------------- Limpieza · genera xlsx auditable ----------------
def write_cleaned(lineas):
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    CLEANED_OUT.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Balance"
    ws.sheet_view.showGridLines = False
    for i, w in enumerate([18, 60, 22], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # Banner
    ws.merge_cells("A1:C1")
    c = ws["A1"]
    c.value = "ROTORR-MOTOR DE INNOVACION · NIT 901.699.676 · Balance de Prueba AG 2025"
    c.fill = PatternFill("solid", fgColor="FF1B5AAB")
    c.font = Font(name="Calibri", size=12, bold=True, color="FFFFFFFF")
    c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24

    # Headers
    thin_black = Side(style="thin", color="FF000000")
    thin = Side(style="thin", color="FFCCCCCC")
    hdr_fill = PatternFill("solid", fgColor="FF103E7B")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFFFF")
    headers = ["CUENTA", "NOMBRE", "SALDO"]
    for i, h in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=i, value=h)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = Border(top=thin_black, bottom=thin_black, left=thin_black, right=thin_black)
    ws.row_dimensions[3].height = 22

    money_fmt = '"$"#,##0;[Red]"($"#,##0")";"-"'
    for i, l in enumerate(lineas, start=4):
        ws.cell(row=i, column=1, value=l["cuenta"]).font = Font(name="Consolas", size=10)
        ws.cell(row=i, column=1).alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.cell(row=i, column=1).border = Border(top=thin, bottom=thin, left=thin, right=thin)
        ws.cell(row=i, column=2, value=l["nombre"]).font = Font(name="Calibri", size=10)
        ws.cell(row=i, column=2).alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.cell(row=i, column=2).border = Border(top=thin, bottom=thin, left=thin, right=thin)
        saldo_cell = ws.cell(row=i, column=3, value=l["saldo"])
        saldo_cell.font = Font(name="Calibri", size=10)
        saldo_cell.alignment = Alignment(horizontal="right", vertical="center", indent=1)
        saldo_cell.number_format = money_fmt
        saldo_cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)

    wb.save(CLEANED_OUT)
    return CLEANED_OUT


# ---------------- Resolver renglón ----------------
def candidatos(cuenta):
    out = {cuenta}
    if len(cuenta) >= 6:
        out.add(cuenta[:4])
    if len(cuenta) >= 4:
        out.add(cuenta[:2])
    return out


def fetch_map(table, key_col, val_col, pucs, extra_filter=""):
    """Trae key→val desde Supabase para los PUCs dados."""
    if not pucs:
        return {}
    # PostgREST: in.(a,b,c)
    in_list = ",".join(pucs)
    q = f"{table}?select={key_col},{val_col}&{key_col}=in.({in_list}){extra_filter}"
    rows = supa(q)
    return {r[key_col]: r[val_col] for r in rows}


def resolve_renglones(lineas):
    all_cands = set()
    for l in lineas:
        all_cands.update(candidatos(l["cuenta"]))

    overrides = fetch_map(
        "puc_overrides", "puc", "renglon_110", all_cands,
        extra_filter=f"&empresa_id=eq.{EMPRESA_ID}",
    )
    catalog = fetch_map("puc_accounts", "puc", "renglon_110", all_cands)

    def resolve(puc):
        if puc in overrides:
            return overrides[puc]
        if puc in catalog and catalog[puc] is not None:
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


# ---------------- Signo (matches normalizarSigno) ----------------
# Replicado de src/engine/utils.ts. Patrón: cuentas de pasivos/patrimonio/
# ingresos vienen en crédito (negativo) y la plataforma las invierte para
# mostrar positivas. Hago el mismo signo flip:
#   - Patrimonio y Pasivos (R33-R45): positivar
#   - Ingresos / GO (R47-R58, R80-R83): positivar
SIGNO_FLIP_RENGLONES = set(
    list(range(33, 46))     # pasivos + patrimonio detalle
    + list(range(47, 59))   # ingresos
    + list(range(80, 84))   # ganancia ocasional
)


def normalizar_signo(numero, valor):
    if numero in SIGNO_FLIP_RENGLONES and valor < 0:
        return -valor
    return valor


# ---------------- Upload ----------------
def upload(lineas, renglones):
    # 1. Delete previo
    print("Eliminando balance previo...")
    supa(f"balance_pruebas?declaracion_id=eq.{DECLARACION_ID}", method="DELETE")
    supa(f"form110_valores?declaracion_id=eq.{DECLARACION_ID}", method="DELETE")

    # 2. Insert balance_prueba
    print("Insertando balance_prueba...")
    bal = supa(
        "balance_pruebas",
        method="POST",
        body={"declaracion_id": DECLARACION_ID, "filename": FILENAME},
        prefer="return=representation",
    )
    balance_id = bal[0]["id"]
    print(f"  balance_id = {balance_id}")

    # 3. Insert líneas
    payload = [
        {
            "balance_id": balance_id,
            "cuenta": l["cuenta"],
            "nombre": l["nombre"],
            "saldo": l["saldo"],
            "renglon_110": r,
        }
        for l, r in zip(lineas, renglones)
    ]
    print(f"Insertando {len(payload)} líneas en chunks de 500...")
    for i in range(0, len(payload), 500):
        chunk = payload[i:i + 500]
        supa("balance_prueba_lineas", method="POST", body=chunk, prefer="return=minimal")
        print(f"  inserted {i + len(chunk)}/{len(payload)}")

    # 4. Aggregate por renglón
    agg = {}
    mapeadas = 0
    for l, r in zip(lineas, renglones):
        is_aux = len(l["cuenta"]) >= 6
        if r is not None:
            mapeadas += 1
        if r is not None and is_aux and r not in RENGLONES_COMPUTADOS:
            agg[r] = agg.get(r, 0) + l["saldo"]

    # 5. Upsert form110_valores
    if agg:
        valores = [
            {
                "declaracion_id": DECLARACION_ID,
                "numero": numero,
                "valor": round(normalizar_signo(numero, valor)),
            }
            for numero, valor in agg.items()
        ]
        print(f"Insertando {len(valores)} renglones agregados a form110_valores...")
        supa(
            "form110_valores",
            method="POST",
            body=valores,
            prefer="return=minimal,resolution=merge-duplicates",
        )

    # 6. Update declaracion
    supa(
        f"declaraciones?id=eq.{DECLARACION_ID}",
        method="PATCH",
        body={"modo_carga": "balance", "updated_at": "now()"},
        prefer="return=minimal",
    )

    return {
        "balance_id": balance_id,
        "total_lineas": len(lineas),
        "mapeadas": mapeadas,
        "sin_mapear_aux": sum(
            1 for l, r in zip(lineas, renglones)
            if r is None and len(l["cuenta"]) >= 6
        ),
        "renglones_actualizados": len(agg),
    }


# ---------------- MAIN ----------------
if __name__ == "__main__":
    print(f"Leyendo {SOURCE.name}...")
    lineas = read_source()
    print(f"  {len(lineas)} líneas leídas")

    total_saldo = sum(l["saldo"] for l in lineas if len(l["cuenta"]) >= 6)
    print(f"  suma saldo final cuentas auxiliares: {total_saldo:,.0f}")

    print("Resolviendo renglones contra catálogo PUC + overrides...")
    renglones = resolve_renglones(lineas)
    mapeadas = sum(1 for r in renglones if r is not None)
    print(f"  {mapeadas}/{len(lineas)} cuentas mapeadas")

    cleaned = write_cleaned(lineas)
    print(f"Archivo limpio escrito: {cleaned}")

    print("Subiendo a Supabase...")
    result = upload(lineas, renglones)
    print("OK:")
    print(json.dumps(result, indent=2))
