"""Genera Manual_SistemasAries.docx y Manual_SistemasAries.xlsx
con la información lista para enviar a Sistemas Aries por correo."""

from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = Path(__file__).resolve().parent.parent / "data" / "output"
OUT.mkdir(parents=True, exist_ok=True)

# Identidad visual Tribai
INK = RGBColor(0x0A, 0x16, 0x28)
GOLD = RGBColor(0xC4, 0x95, 0x2A)
DIAN_BLUE = RGBColor(0x1B, 0x5A, 0xAB)
GREY = RGBColor(0x66, 0x66, 0x66)

# ============================================================
# DATOS DEL MANUAL
# ============================================================
URL = "https://tribai-r110.vercel.app/login"
USER_EMAIL = "jcanopino@gmail.com"
PASSWORD = "Jacp1705*"
DEEP_LINK = ("https://tribai-r110.vercel.app/empresas/"
             "b50540f6-4712-4bfc-b325-0c962a26af8d/declaraciones/"
             "6a66c036-904d-4953-8559-38a42ff4909e/dashboard")

ETAPAS = [
    ("1", "Datos del Contribuyente", "NIT, régimen, CIIU, dirección, flags MUISCA", "Encabezado + R30-R41"),
    ("2", "Balance de Prueba", "Cuentas PUC con saldos contables + ajustes fiscales", "R32, R33, R36-R46 (patrimonio)"),
    ("3", "Nómina y Seguridad Social", "Aportes salud / pensión / ARL / parafiscales", "R33-R35 (subset)"),
    ("4", "Patrimonio", "Detalle consolidado de activos y pasivos", "R36-R46"),
    ("5", "Ingresos", "Operacionales, no operacionales, dividendos, INCRNGO, exentas", "R47-R58"),
    ("6", "Costos y Deducciones", "Costos, gastos, descuentos, deterioros", "R59-R67"),
    ("7", "Renta y Ganancias Ocasionales", "Compensaciones, rentas exentas, ganancias ocasionales", "R72-R83"),
    ("8", "Liquidación del Impuesto", "Tarifa, descuentos, anticipo, sanciones, Tasa Mínima TTD", "R86-R99"),
    ("9", "Retenciones", "Retenciones en la fuente + autorretenciones", "R100-R107"),
    ("10", "Conciliación y Auditoría", "F-2516, Conc Patrimonial, Conc Utilidades, Imp. Diferido", "Cuadres y validaciones"),
]

ANEXOS = [
    ("Seguridad Social", "Planillas PILA del año", "R33-R35", "Anexos → Seguridad Social"),
    ("Retenciones", "Certificados de RF + autorretenciones", "R100-R104", "Anexos → Retenciones"),
    ("Descuentos Tributarios", "ICA pagado, GMF deducible, Art. 256-259", "R98", "Anexos → Descuentos"),
    ("Dividendos recibidos", "Certificados de emisores", "R47, R50, R52, R53", "Anexos → Dividendos"),
    ("Compensaciones", "Pérdidas fiscales y excesos renta presuntiva", "R75", "Anexos → Compensaciones"),
    ("Rentas Exentas", "CAN, Decisión 578, ZESE, Naranja, etc.", "R76", "Anexos → Rentas Exentas"),
    ("INCRNGO", "Ingresos no constitutivos de renta ni GO", "R59", "Anexos → INCRNGO"),
    ("Ganancia Ocasional", "Activos > 2 años, herencias, donaciones", "R80-R83", "Anexos → Ganancia Ocasional"),
    ("Venta de Activos Fijos", "Enajenaciones del año", "R65, R80-R83", "Anexos → Venta AF"),
    ("Renta Presuntiva", "Patrimonio líquido año anterior ajustado", "R74", "Anexos → Renta Presuntiva"),
    ("ICA / Predial / GMF", "Pagos del año soportados", "R98, R67", "Anexos → cada uno"),
    ("Diferencia en Cambio", "Realizada vs no realizada", "R49", "Anexos → Dif. Cambio"),
    ("Deterioro Cartera", "Provisiones aceptadas Art. 145 E.T.", "R67", "Anexos → Deterioro Cartera"),
    ("Intereses Presuntivos", "Préstamos a socios (DTF)", "R49", "Anexos → Intereses Presuntivos"),
    ("Subcapitalización", "Endeudamiento con vinculados", "Límite R67", "Anexos → Subcapitalización"),
    ("Precios de Transferencia", "Operaciones con vinculados del exterior", "Validación R30", "Anexos → Precios de Transferencia"),
    ("Beneficios (Megainv./ZESE/ZOMAC)", "Aplicación de tarifas especiales", "Tarifas R86-R88", "Anexos → Beneficios"),
]

VERIFICACION = [
    ("Dashboard", "Vista consolidada con KPIs (R46, R79, R99, R113/R114), progreso por etapa y alertas."),
    ("Editor", "Tabla de los 88 renglones del F-110 con valor calculado y origen (anexo / fórmula)."),
    ("Validaciones", "Chequeos automáticos del motor fiscal · niveles error / warn / info."),
    ("Checklist Normativo", "Cumplimiento de requisitos formales (firmas, RUT, anexos obligatorios)."),
    ("Conciliaciones → F-2516", "Las 7 hojas H1-H7 con cuadre contable vs fiscal."),
    ("Conciliaciones → Patrimonial", "Cuadre patrimonio contable vs fiscal · Art. 236-239."),
    ("Conciliaciones → Utilidades", "Utilidad contable → renta fiscal partida por partida."),
    ("Conciliaciones → Imp. Diferido", "ATD/PTD por diferencia temporaria · NIC 12 / Art. 290 E.T."),
]

HOJAS_EXPEDIENTE = [
    ("1", "PRESENTACIÓN", "Carátula con resumen ejecutivo y firma RF"),
    ("2", "Datos Básicos", "Razón social, NIT, régimen, dirección, AG"),
    ("3", "Datos Informativos", "22 flags MUISCA + marco normativo y tarifa"),
    ("4", "Balance de Prueba", "Cuentas PUC con saldo, ajustes y saldo fiscal"),
    ("5", "Hoja Sumaria", "Pivote · cuenta → renglón H2/H3 · formulada"),
    ("6", "Impuesto Diferido", "ATD/PTD detallado por categoría (NIC 12 · Art. 290 E.T.)"),
    ("7", "Liquidacion Privada", "Cálculo final del impuesto y saldo"),
    ("8", "Σ Patrimonio", "Totalizador patrimonio fiscal por renglón H2"),
    ("9", "Σ Ingresos", "Totalizador ingresos fiscales por renglón H3"),
    ("10", "Σ Costos y Deducciones", "Totalizador costos/gastos por renglón H3"),
    ("11", "Σ Renta", "Cálculo renta líquida final"),
    ("12", "Anexo 1 Renta Presuntiva", "Art. 188 E.T. · tarifa AG 2025 = 0%"),
    ("13", "Anexo 3 Retenciones y Auto", "RF + autorretención + anticipo"),
    ("14", "Anexo 5 Venta AF", "Enajenación de activos fijos"),
    ("15", "Anexo 16 Conci Patr", "Patrimonio contable vs fiscal"),
    ("16", "Anexo 17 Conci Utilidad", "Utilidad contable → renta fiscal"),
    ("17", "Anexo 20 Comp Pérdidas", "Pérdidas fiscales por compensar (Art. 147)"),
    ("18", "Anexo 21 Pagos Seg. Social", "Aportes salud/pensión/ARL/parafiscales"),
    ("19", "Tasa Mínima - TTD", "Art. 240 par. 6 E.T. · Ley 2277/2022"),
    ("20", "Formulario 110", "88 renglones con valor (plantilla oficial)"),
    ("21", "H1 (Caratula)", "F-2516 H1 · Carátula reporte conciliación fiscal"),
    ("22", "H2 (ESF - Patrimonio)", "F-2516 H2 · Estado situación financiera"),
    ("23", "H3 (ERI - Renta Liquida)", "F-2516 H3 · Estado resultados integrales"),
    ("24", "H4 (Impuesto Diferido)", "F-2516 H4 · Impuesto diferido"),
    ("25", "H5 (Ingresos y Facturación)", "F-2516 H5 · Ingresos y facturación"),
    ("26", "H6 (Activos fijos)", "F-2516 H6 · Activos fijos · depreciación fiscal"),
    ("27", "H7 (Resumen ESF-ERI)", "F-2516 H7 · Resumen y conexiones"),
    ("28", "F110_2516", "Cruce F-110 ↔ F-2516 H7"),
    ("29", "F110_Conciliación", "Cruce F-110 contable vs fiscal partida por partida"),
    ("30", "Audi_F-110", "Checklist liviano de cuadres críticos"),
    ("31", "Auditoría_F-110", "Checklist extenso + validaciones + firma RF"),
]


# ============================================================
# WORD (.docx)
# ============================================================
def _shade(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _set_run(run, *, bold=False, italic=False, size=11, color=None, name="Calibri"):
    run.bold = bold
    run.italic = italic
    run.font.size = Pt(size)
    run.font.name = name
    if color is not None:
        run.font.color.rgb = color


def _add_heading(doc, text, *, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    _set_run(run, bold=True, size=16 if level == 1 else 13,
             color=INK if level == 1 else DIAN_BLUE)
    return p


def _add_para(doc, text, *, bold=False, italic=False, color=None, size=11):
    p = doc.add_paragraph()
    run = p.add_run(text)
    _set_run(run, bold=bold, italic=italic, size=size, color=color)
    p.paragraph_format.space_after = Pt(4)
    return p


def _add_table(doc, headers, rows, *, widths_cm=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.autofit = False

    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        run = p.add_run(h)
        _set_run(run, bold=True, size=10, color=RGBColor(0xFF, 0xFF, 0xFF))
        _shade(hdr[i], "1B5AAB")
        hdr[i].vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    for ri, row in enumerate(rows, start=1):
        cells = table.rows[ri].cells
        for ci, val in enumerate(row):
            cells[ci].text = ""
            p = cells[ci].paragraphs[0]
            run = p.add_run(str(val))
            _set_run(run, size=10)
            if ri % 2 == 0:
                _shade(cells[ci], "F4F6FA")

    if widths_cm:
        for col_idx, w in enumerate(widths_cm):
            for row in table.rows:
                row.cells[col_idx].width = Cm(w)
    return table


def build_docx():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)

    # Encabezado
    h = doc.add_paragraph()
    h.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = h.add_run("Tribai · El Estatuto, la calculadora y el criterio.")
    _set_run(r, bold=True, size=10, color=GOLD)

    t = doc.add_paragraph()
    rt = t.add_run("Manual de revisión · Declaración de Renta 110 · Sistemas Aries")
    _set_run(rt, bold=True, size=18, color=INK)
    t.paragraph_format.space_after = Pt(2)

    s = doc.add_paragraph()
    rs = s.add_run("Año Gravable 2025 · Acceso y verificación en la plataforma Tribai")
    _set_run(rs, italic=True, size=11, color=GREY)
    rs.italic = True
    s.paragraph_format.space_after = Pt(12)

    _add_para(doc,
              "Guía corta para que el equipo de Sistemas Aries verifique en la "
              "plataforma Tribai la información que sustenta la Declaración de "
              "Renta y Complementarios (Formulario 110) del año gravable 2025 "
              "antes de su presentación.")

    # 1. Acceso
    _add_heading(doc, "1. Acceso")
    _add_para(doc, f"URL: {URL}", bold=True)
    _add_para(doc, f"Usuario: {USER_EMAIL}", bold=True)
    _add_para(doc, f"Contraseña: {PASSWORD}", bold=True)
    _add_para(doc,
              "El usuario tiene acceso a varias empresas. Por favor revisar "
              "únicamente la empresa Sistemas Aries; las demás no son de su "
              "competencia y los datos son confidenciales.",
              italic=True, color=GREY)

    # 2. Atajo directo
    _add_heading(doc, "2. Cómo ubicar Sistemas Aries")
    _add_para(doc,
              "Después del login: Empresas → Sistemas Aries → Declaración AG "
              "2025 → botón Dashboard. O ingresar directamente al dashboard "
              "con el atajo:")
    _add_para(doc, DEEP_LINK, color=DIAN_BLUE, size=9)

    # 3. Estructura
    _add_heading(doc, "3. Estructura de la declaración (10 etapas)")
    _add_para(doc,
              "El Dashboard organiza la declaración en 10 etapas en orden de "
              "auditoría. Cada etapa muestra estado (✓ completa / pendiente) "
              "y enlaza al módulo correspondiente.")
    _add_table(
        doc,
        ["#", "Etapa", "Contenido", "Renglones F-110"],
        ETAPAS,
        widths_cm=[1.0, 4.5, 6.5, 4.0],
    )

    # 4. Anexos
    _add_heading(doc, "4. Cómo se alimentan los anexos")
    _add_para(doc,
              "Los anexos son hojas detalladas que se consolidan al F-110. "
              "Accesibles desde el menú Anexos en el Editor o desde la etapa "
              "correspondiente del Dashboard. Cada anexo es editable y el "
              "F-110 recalcula en cascada al guardar.")
    _add_table(
        doc,
        ["Anexo", "Fuente de información", "Renglón F-110", "Dónde consultarlo"],
        ANEXOS,
        widths_cm=[4.5, 5.5, 3.0, 4.0],
    )

    # 5. Verificación
    _add_heading(doc, "5. Cómo verificar valores en la plataforma")
    _add_table(
        doc,
        ["Módulo", "Para qué sirve"],
        VERIFICACION,
        widths_cm=[5.0, 12.0],
    )

    # 6. Expediente Renta
    _add_heading(doc, "6. Descarga del Expediente Renta")
    _add_para(doc,
              "Para revisión offline o archivo histórico, botón “🏛️ Expediente "
              "Renta” en el Dashboard. Genera un libro Excel de 31 hojas "
              "alineado al modelo guía DIAN (modelo110.xlsm) con fórmulas "
              "conectadas: modificar una celda del Balance recalcula Sumaria, "
              "H2/H3, totalizadores y F-110 dentro del propio Excel.")
    _add_para(doc,
              "El botón “🔄 Actualizar cálculos” (al lado de la descarga) "
              "fuerza un recálculo en cascada antes de generar el Excel. Útil "
              "si acaban de modificar un anexo o el balance.",
              italic=True, color=GREY)

    # 7. Reportar hallazgos
    _add_heading(doc, "7. Cómo reportar hallazgos")
    _add_para(doc,
              "Por favor consoliden las observaciones en un único correo a "
              f"{USER_EMAIL} con:")
    for line in (
        "1. Renglón F-110 o anexo donde se observa la diferencia.",
        "2. Valor esperado (con soporte: balance, certificado, comprobante).",
        "3. Valor encontrado en la plataforma.",
        "4. Comentario / norma aplicable si corresponde.",
    ):
        _add_para(doc, line)
    _add_para(doc,
              "Para dudas técnicas de la plataforma (no de fondo fiscal): "
              "mismo correo.",
              italic=True, color=GREY)

    # Pie
    foot = doc.add_paragraph()
    foot.paragraph_format.space_before = Pt(20)
    rf = foot.add_run(
        "© 2026 INPLUX SAS · NIT 901.784.448-8 · Marca Tribai · tribai.co"
    )
    _set_run(rf, size=8, color=GREY)

    out = OUT / "Manual_SistemasAries.docx"
    doc.save(out)
    return out


# ============================================================
# EXCEL (.xlsx)
# ============================================================
DIAN = "FF1B5AAB"
DIAN_LIGHT = "FFE8F1FA"
GOLD_FILL = "FFC4952A"
GOLD_LIGHT = "FFFFF8E1"
WHITE = "FFFFFFFF"
INK_HEX = "FF0A1628"
GREY_HEX = "FF666666"

THIN = Side(style="thin", color="FFCCCCCC")
THIN_BLACK = Side(style="thin", color="FF000000")


def _header(cell):
    cell.fill = PatternFill("solid", fgColor=DIAN)
    cell.font = Font(name="Calibri", size=11, bold=True, color=WHITE)
    cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    cell.border = Border(top=THIN_BLACK, bottom=THIN_BLACK, left=THIN_BLACK, right=THIN_BLACK)


def _col_header(cell):
    cell.fill = PatternFill("solid", fgColor=DIAN)
    cell.font = Font(name="Calibri", size=10, bold=True, color=WHITE)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = Border(top=THIN_BLACK, bottom=THIN_BLACK, left=THIN_BLACK, right=THIN_BLACK)


def _label(cell, *, bold=False, color=INK_HEX, indent=1, wrap=True):
    cell.font = Font(name="Calibri", size=10, bold=bold, color=color)
    cell.alignment = Alignment(horizontal="left", vertical="center", indent=indent, wrap_text=wrap)
    cell.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)


def _zebra(ws, start_row, end_row, start_col, end_col):
    for r in range(start_row, end_row + 1):
        if (r - start_row) % 2 == 1:
            for c in range(start_col, end_col + 1):
                cell = ws.cell(row=r, column=c)
                cell.fill = PatternFill("solid", fgColor="FFF6F8FB")


def _banner(ws, row, text, cols=4):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=cols)
    cell = ws.cell(row=row, column=1, value=text)
    cell.fill = PatternFill("solid", fgColor=DIAN)
    cell.font = Font(name="Calibri", size=14, bold=True, color=WHITE)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[row].height = 28


def _subbanner(ws, row, text, cols=4):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=cols)
    cell = ws.cell(row=row, column=1, value=text)
    cell.fill = PatternFill("solid", fgColor=DIAN_LIGHT)
    cell.font = Font(name="Calibri", size=10, italic=True, color="FF103E7B")
    cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[row].height = 22


def _sheet_table(ws, headers, rows, *, start_row=4, widths=None):
    # Header row
    for i, h in enumerate(headers, start=1):
        _col_header(ws.cell(row=start_row, column=i, value=h))
    ws.row_dimensions[start_row].height = 24
    # Data rows
    for ri, row in enumerate(rows, start=start_row + 1):
        for ci, val in enumerate(row, start=1):
            cell = ws.cell(row=ri, column=ci, value=val)
            _label(cell, indent=1, wrap=True)
    _zebra(ws, start_row + 1, start_row + len(rows), 1, len(headers))
    if widths:
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w


def build_xlsx():
    wb = Workbook()

    # ---- Sheet 1: Acceso ----
    ws = wb.active
    ws.title = "01_Acceso"
    ws.sheet_view.showGridLines = False
    for i, w in enumerate([34, 50, 30, 18], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    _banner(ws, 1, "MANUAL DE REVISIÓN · DECLARACIÓN DE RENTA 110 · SISTEMAS ARIES")
    _subbanner(ws, 2, "Año Gravable 2025 · Acceso y verificación en la plataforma Tribai")

    rows = [
        ("URL de acceso", URL),
        ("Usuario", USER_EMAIL),
        ("Contraseña", PASSWORD),
        ("Empresa a revisar", "Sistemas Aries (única)"),
        ("Año gravable", "2025"),
        ("Atajo directo al dashboard", DEEP_LINK),
    ]
    for i, (k, v) in enumerate(rows, start=4):
        cell_k = ws.cell(row=i, column=1, value=k)
        cell_k.font = Font(name="Calibri", size=10, bold=True, color="FF103E7B")
        cell_k.fill = PatternFill("solid", fgColor=DIAN_LIGHT)
        cell_k.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        cell_k.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=4)
        cell_v = ws.cell(row=i, column=2, value=v)
        _label(cell_v, bold=False, indent=1, wrap=True)
    ws.row_dimensions[9].height = 32  # URL deep link

    # Aviso
    aviso_row = 4 + len(rows) + 2
    ws.merge_cells(start_row=aviso_row, start_column=1, end_row=aviso_row, end_column=4)
    cell = ws.cell(row=aviso_row, column=1,
                   value="Por favor revisar únicamente la empresa Sistemas Aries. Las demás empresas en la cuenta son confidenciales.")
    cell.fill = PatternFill("solid", fgColor=GOLD_LIGHT)
    cell.font = Font(name="Calibri", size=10, italic=True, color=INK_HEX)
    cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[aviso_row].height = 32

    # ---- Sheet 2: 10 Etapas ----
    ws = wb.create_sheet("02_Etapas")
    ws.sheet_view.showGridLines = False
    for i, w in enumerate([4, 32, 50, 26], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    _banner(ws, 1, "LAS 10 ETAPAS DE LA DECLARACIÓN")
    _subbanner(ws, 2, "Cada etapa es un módulo navegable desde el Dashboard")
    _sheet_table(ws, ["#", "Etapa", "Contenido", "Renglones F-110"], ETAPAS, start_row=4)

    # ---- Sheet 3: Anexos ----
    ws = wb.create_sheet("03_Anexos")
    ws.sheet_view.showGridLines = False
    for i, w in enumerate([28, 38, 22, 30], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    _banner(ws, 1, "ANEXOS · CÓMO SE ALIMENTAN Y A QUÉ RENGLÓN LLEGAN")
    _subbanner(ws, 2, "Editables · F-110 recalcula en cascada al guardar")
    _sheet_table(ws, ["Anexo", "Fuente de información", "Renglón F-110", "Dónde consultarlo"], ANEXOS, start_row=4)

    # ---- Sheet 4: Cómo verificar ----
    ws = wb.create_sheet("04_Verificar")
    ws.sheet_view.showGridLines = False
    for i, w in enumerate([32, 70], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    _banner(ws, 1, "CÓMO VERIFICAR LOS VALORES EN LA PLATAFORMA", cols=2)
    _subbanner(ws, 2, "Módulos disponibles para auditoría", cols=2)
    _sheet_table(ws, ["Módulo", "Para qué sirve"], VERIFICACION, start_row=4)

    # ---- Sheet 5: Expediente Renta ----
    ws = wb.create_sheet("05_Expediente_Renta")
    ws.sheet_view.showGridLines = False
    for i, w in enumerate([4, 30, 60], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    _banner(ws, 1, "EXPEDIENTE RENTA · 31 HOJAS ALINEADAS AL MODELO GUÍA DIAN", cols=3)
    _subbanner(ws, 2, "Descarga desde el Dashboard · botón 🏛️ Expediente Renta", cols=3)
    _sheet_table(ws, ["#", "Hoja", "Contenido"], HOJAS_EXPEDIENTE, start_row=4)

    # ---- Sheet 6: Reportar hallazgos ----
    ws = wb.create_sheet("06_Reportar")
    ws.sheet_view.showGridLines = False
    for i, w in enumerate([4, 30, 70], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    _banner(ws, 1, "CÓMO REPORTAR HALLAZGOS", cols=3)
    _subbanner(ws, 2, f"Consolidar todas las observaciones en un correo a {USER_EMAIL}", cols=3)

    campos = [
        ("1", "Renglón F-110 o anexo", "Identificar dónde se observa la diferencia (ej. R67, Anexo Retenciones)."),
        ("2", "Valor esperado", "Con soporte: balance, certificado, comprobante, papel de trabajo."),
        ("3", "Valor encontrado", "El que muestra la plataforma."),
        ("4", "Comentario o norma", "Artículo del E.T. o referencia técnica que respalda la observación."),
    ]
    _sheet_table(ws, ["#", "Campo del reporte", "Descripción"], campos, start_row=4)

    # Footer
    ws_foot_row = 10
    ws.merge_cells(start_row=ws_foot_row, start_column=1, end_row=ws_foot_row, end_column=3)
    cell = ws.cell(row=ws_foot_row, column=1,
                   value="© 2026 INPLUX SAS · NIT 901.784.448-8 · Marca Tribai · tribai.co")
    cell.font = Font(name="Calibri", size=9, italic=True, color=GREY_HEX)
    cell.alignment = Alignment(horizontal="center", vertical="center")

    out = OUT / "Manual_SistemasAries.xlsx"
    wb.save(out)
    return out


if __name__ == "__main__":
    p1 = build_docx()
    p2 = build_xlsx()
    print(f"Word: {p1}")
    print(f"Excel: {p2}")
