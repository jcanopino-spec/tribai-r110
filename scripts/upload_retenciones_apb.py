"""Carga las retenciones y autorretenciones de APB ACABADOS al anexo
anexo_retenciones de la declaración AG 2025.

Política: usar la columna CERTIFICADO (legalmente claimable). Filas sin
certificado se reportan pero NO se cargan."""
import json
import os
import ssl
import sys
import urllib.error
import urllib.request

import certifi

DECL = "81d5899c-fc68-446d-adfe-bc300f3246a5"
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


# (tipo, concepto, agente, nit, retenido_certificado, retenido_libros)
DATA = [
    # RT por ventas de productos
    ("retencion", "RF por ventas de productos", "URBANIZA S.A.S.", "811027681", 30909, 30909),

    # RT por servicios
    ("retencion", "RF por servicios", "COOPERATIVA NACIONAL DE TRABAJADORES", "890905085", 118910, 118910),
    ("retencion", "RF por servicios", "DISEÑO ARQUITECTURA Y CONSTRUCCION - INNODARC S.A.S.", "901724804", 11878709, 11153445),
    ("retencion", "RF por servicios", "FUNDACION PINTUCO", "890982573", 0, 6939505),  # sin certificado
    ("retencion", "RF por servicios", "MENSULA S.A.S.", "800027617", 7945099, 7945099),

    # RT servicio de obra
    ("retencion", "RF servicio de obra", "B & B CONSTRUCTORES S.A.S", "811040443", 525352, 525352),
    ("retencion", "RF servicio de obra", "CANTAGIRONE S.A.S.", "900929864", 3397464, 3397463),
    ("retencion", "RF servicio de obra", "CONINSA S.A.S", "890911431", 46575936, 46537663),
    ("retencion", "RF servicio de obra", "CONSTRUCTORA CAPITAL MEDELLIN S.A.S", "811032292", 708950, 708950),
    ("retencion", "RF servicio de obra", "CONSTRUCTORA CONCONCRETO S.A.", "890901110", 4377920, 4377919),
    ("retencion", "RF servicio de obra", "CONSTRUCTORA MONSERRATE DE COLOMBIA S.A.S", "890942766", 472378, 472377),
    ("retencion", "RF servicio de obra", "CONVEL S.A.S", "890905022", 3121810, 3121810),
    ("retencion", "RF servicio de obra", "DISEÑO ARQUITECTURA Y CONSTRUCCION - INNODARC S.A.S.", "901724804", 2490707, 2853340),
    ("retencion", "RF servicio de obra", "INGENIERIA Y SOLUCIONES INSOL SAS", "900139747", 8288839, 8288839),
    ("retencion", "RF servicio de obra", "INMOBILIARIA CONSTRUCTORA SERVING S.A.S.", "900462403", 3142301, 3142302),
    ("retencion", "RF servicio de obra", "INVERSIONES CAMPOAMALIA S.A.", "811000555", 340265, 340265),
    ("retencion", "RF servicio de obra", "PROMOTORA DE PROYECTOS GAITA S.A.S.", "901328109", 14624095, 14624098),
    ("retencion", "RF servicio de obra", "PROMOTORA PBB S.A.S", "901170221", 683937, 683937),
    ("retencion", "RF servicio de obra", "PROMOTORA URBANICA S.A.S.", "901447652", 1873114, 1873115),
    ("retencion", "RF servicio de obra", "SOMATEC S.A.S BIC", "811032640", 626894, 626894),
    ("retencion", "RF servicio de obra", "TERRAH S.A.S", "901335234", 6227941, 6227941),
    ("retencion", "RF servicio de obra", "URBANIZA S.A.S.", "811027681", 2214775, 2214775),

    # RT rendimientos financieros
    ("retencion", "RF por rendimientos financieros",
     "FONDO DE INVERSION COLECTIVA ABIERTO FIDUCUENTA", "800180687", 39000, 39000),

    # Autorretención
    ("autorretencion", "Autorretención renta · venta de servicios SS Obra",
     "APB ACABADOS CONSTRUCCIONES SAS . BIC", "900013239", 64074085, 64074085),
]


def main():
    # 1. Limpiar retenciones previas para esta declaración
    print("Eliminando retenciones previas (si las hay)...")
    supa(f"anexo_retenciones?declaracion_id=eq.{DECL}", method="DELETE")

    rows = []
    omitidas = []
    for tipo, concepto, agente, nit, cert, wo in DATA:
        if cert <= 0:
            omitidas.append((tipo, agente, nit, wo, "sin certificado"))
            continue
        rows.append({
            "declaracion_id": DECL,
            "tipo": tipo,
            "concepto": concepto,
            "agente": agente,
            "nit": nit,
            "retenido": cert,
            "base": 0,
        })

    print(f"Insertando {len(rows)} retenciones (omitidas {len(omitidas)})...")
    supa("anexo_retenciones", method="POST", body=rows, prefer="return=minimal")

    # Toque updated_at + revalidar
    supa(
        f"declaraciones?id=eq.{DECL}",
        method="PATCH",
        body={"updated_at": "now()"},
        prefer="return=minimal",
    )

    print("\nResumen:")
    by_concepto = {}
    for r in rows:
        k = (r["tipo"], r["concepto"])
        by_concepto.setdefault(k, [0, 0])
        by_concepto[k][0] += 1
        by_concepto[k][1] += r["retenido"]
    for (tipo, concepto), (n, total) in by_concepto.items():
        print(f"  {tipo:<14} · {concepto:<40} · {n:>2d} · ${total:>14,}")
    total_ret = sum(r["retenido"] for r in rows if r["tipo"] == "retencion")
    total_auto = sum(r["retenido"] for r in rows if r["tipo"] == "autorretencion")
    print(f"\n  TOTAL R106 (retenciones)    = ${total_ret:,}")
    print(f"  TOTAL R105 (autorretenciones) = ${total_auto:,}")
    print(f"  TOTAL R107 (suma)            = ${total_ret + total_auto:,}")

    if omitidas:
        print(f"\nOMITIDAS ({len(omitidas)}) · sin certificado, no claimable:")
        for o in omitidas:
            print(f"  {o}")


if __name__ == "__main__":
    main()
