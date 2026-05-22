// Cargador Supabase de la Conciliación de Utilidades.
//
// Lee:
//   - utilidad contable de `declaraciones`
//   - SUMIFs por prefijo PUC sobre balance de prueba (lado contable PyG)
//   - anexos: ICA, INCRNGO, recuperaciones, donaciones, GMF, intereses
//     presuntivos, diferencia en cambio
//   - flags de la declaración: ica_como_descuento, sub_es_vinculado, dc_*
//   - partidas manuales de `conciliacion_partidas` (clasificadas por
//     categoria NIC 12: temporaria_deducible | temporaria_imponible | permanente)
//
// Devuelve el objeto listo para `computarConcUtilidades`.

import type { SupabaseClient } from "@supabase/supabase-js";
import type { Database } from "@/lib/db/types";
import {
  type CategoriaConc,
  type ConcUtilidadesInput,
  type PartidaConc,
} from "@/engine/conc-utilidades";

type SC = SupabaseClient<Database>;

type DeclMin = {
  id: string;
  ano_gravable?: number | null;
  utilidad_contable?: number | string | null;
  perdida_contable?: number | string | null;
  ica_como_descuento?: boolean | null;
  sub_es_vinculado?: boolean | null;
  sub_deuda_promedio?: number | string | null;
  sub_intereses?: number | string | null;
  patrimonio_bruto_anterior?: number | string | null;
  pasivos_anterior?: number | string | null;
  dc_metodo?: string | null;
  dc_cartera_0_90?: number | string | null;
  dc_cartera_91_180?: number | string | null;
  dc_cartera_181_360?: number | string | null;
  dc_cartera_360_mas?: number | string | null;
  dc_saldo_contable?: number | string | null;
  trm_final?: number | string | null;
};

const num = (v: number | string | null | undefined): number =>
  v == null ? 0 : Number(v);

/**
 * Calcula los saldos contables por prefijo PUC desde el balance de prueba.
 * Replica los `SUMIF` de la hoja Conc Utilidades del .xlsm guía pero con
 * dos correcciones críticas:
 *
 *   1. Filtro anti-duplicación: el balance puede contener tanto la cuenta
 *      resumen (ej. "4155") como sus hijas detalle (ej. "415530", "415550").
 *      Sumar todas duplica el saldo. Solo se incluyen cuentas HOJA, definidas
 *      como aquellas que NO tienen otra cuenta más larga en el mismo balance
 *      con su mismo prefijo.
 *
 *   2. Costo de ventas: el balance del régimen contable colombiano puede
 *      usar clase 6 (Costo de ventas) o clase 7 (Costo de producción/
 *      operación) según el tipo de empresa (comercial vs industrial/
 *      servicios). Sumamos AMBAS clases para no perder saldos reales como
 *      pasaba con Aries que usa clase 7 exclusivamente.
 */
async function calcularContablesPyG(supabase: SC, declId: string) {
  const { data: lineas } = await supabase
    .from("balance_prueba_lineas")
    .select("cuenta, saldo, balance_id, balance_pruebas!inner(declaracion_id)")
    .eq("balance_pruebas.declaracion_id", declId);

  const cuentasSet = new Set((lineas ?? []).map((l) => String(l.cuenta)));
  const esHoja = (cuenta: string): boolean => {
    for (const otra of cuentasSet) {
      if (otra.length > cuenta.length && otra.startsWith(cuenta)) return false;
    }
    return true;
  };

  /**
   * Suma el saldo absoluto de todas las cuentas HOJA cuyo PUC empieza con
   * alguno de los prefijos dados (incluir) y NO empieza con ninguno de los
   * prefijos a excluir.
   */
  const sumByPrefixes = (
    incluir: string[],
    excluir: string[] = [],
  ): number => {
    return (lineas ?? [])
      .filter((l) => {
        const cuenta = String(l.cuenta);
        if (!incluir.some((p) => cuenta.startsWith(p))) return false;
        if (excluir.some((p) => cuenta.startsWith(p))) return false;
        return esHoja(cuenta);
      })
      .reduce((s, l) => s + Math.abs(Number(l.saldo)), 0);
  };

  return {
    // Ingresos operacionales (clase 41) sin devoluciones (4175)
    // para evitar doble conteo cuando se restan abajo.
    ingOperacionales41: sumByPrefixes(["41"], ["4175"]),
    ingNoOperacionales42: sumByPrefixes(["42"]),
    devoluciones4175: sumByPrefixes(["4175"]),
    // Costos: suma clase 6 (costo de ventas) y clase 7 (costo de producción)
    // Aries usa clase 7; otras empresas pueden usar 6 o ambas.
    costoVenta6: sumByPrefixes(["6", "7"]),
    gastosAdmin51: sumByPrefixes(["51"]),
    gastosVentas52: sumByPrefixes(["52"]),
    gastosNoOper53: sumByPrefixes(["53"]),
    gastosOtros54: sumByPrefixes(["54"]),
  };
}

/**
 * Extrae las partidas automáticas que la app puede derivar sin captura
 * adicional del usuario. Cada partida lleva su categoría NIC 12 ya
 * asignada según la naturaleza tributaria del concepto.
 */
async function calcularPartidasAuto(
  supabase: SC,
  declaracion: DeclMin,
  tasaInteresPresuntivo: number,
): Promise<PartidaConc[]> {
  const declId = declaracion.id;
  const partidas: PartidaConc[] = [];

  const [icaRes, incRes, recRes, donRes, gmfRes, ipRes, dcRes] = await Promise.all([
    supabase.from("anexo_ica").select("valor_pagado").eq("declaracion_id", declId),
    supabase.from("anexo_incrngo").select("valor").eq("declaracion_id", declId),
    supabase.from("anexo_recuperaciones").select("valor").eq("declaracion_id", declId),
    supabase
      .from("anexo_descuentos")
      .select("valor_descuento, categoria")
      .eq("declaracion_id", declId),
    supabase.from("anexo_gmf").select("valor_gmf").eq("declaracion_id", declId),
    supabase
      .from("anexo_intereses_presuntivos")
      .select("saldo_promedio, dias, interes_registrado")
      .eq("declaracion_id", declId),
    supabase
      .from("anexo_diferencia_cambio")
      .select("valor_usd, trm_inicial, tipo")
      .eq("declaracion_id", declId),
  ]);

  // 1. ICA 50% no deducible · permanente · suma (Art. 115 E.T.)
  const totalIca = (icaRes.data ?? []).reduce(
    (s, r) => s + Number(r.valor_pagado),
    0,
  );
  if (totalIca > 0 && declaracion.ica_como_descuento) {
    partidas.push({
      id: "auto-ica-50",
      origen: "auto",
      categoria: "permanente",
      subcategoria: "gastos_no_deducibles",
      signo: "mas",
      concepto: "50% ICA pagado (tomado como descuento tributario)",
      valor: totalIca * 0.5,
      fuente: "Anexo ICA",
      observacion: "Art. 115 E.T.: solo el 50% es deducible cuando se toma como descuento.",
    });
  }

  // 2. INCRNGO · permanente · resta (no es renta gravable)
  const totalIncrngo = (incRes.data ?? []).reduce((s, r) => s + Number(r.valor), 0);
  if (totalIncrngo > 0) {
    partidas.push({
      id: "auto-incrngo",
      origen: "auto",
      categoria: "permanente",
      subcategoria: "ingresos_no_gravados",
      signo: "menos",
      concepto: "Ingresos no constitutivos de renta ni GO (R60)",
      valor: totalIncrngo,
      fuente: "Anexo INCRNGO",
      observacion: "Arts. 36-57-2 E.T. · ingresos contables que la ley excluye.",
    });
  }

  // 3. Recuperación de deducciones · permanente · suma (Art. 195 E.T.)
  const totalRecup = (recRes.data ?? []).reduce((s, r) => s + Number(r.valor), 0);
  if (totalRecup > 0) {
    partidas.push({
      id: "auto-recup",
      origen: "auto",
      categoria: "permanente",
      subcategoria: "ingresos_fiscales_no_contables",
      signo: "mas",
      concepto: "Renta líquida por recuperación de deducciones (R70)",
      valor: totalRecup,
      fuente: "Anexo Recuperaciones",
      observacion: "Art. 195 E.T. · suma a la renta fiscal.",
    });
  }

  // 4. Donaciones × 4 · permanente · suma (Art. 257 E.T.)
  const totalDonaciones = (donRes.data ?? [])
    .filter((d) => /donaci/i.test(String(d.categoria)))
    .reduce((s, d) => s + Number(d.valor_descuento), 0);
  if (totalDonaciones > 0) {
    partidas.push({
      id: "auto-donaciones",
      origen: "auto",
      categoria: "permanente",
      subcategoria: "gastos_no_deducibles",
      signo: "mas",
      concepto: "Donaciones tomadas como descuento (no deducibles como gasto)",
      valor: totalDonaciones * 4, // descuento 25% → gasto base ~4x
      fuente: "Anexo Descuentos",
      observacion: "Art. 257 E.T. · si se toma 25% como descuento, no se deduce como gasto.",
    });
  }

  // 5. GMF 50% no deducible · permanente · suma (Art. 115 E.T.)
  const totalGmf = (gmfRes.data ?? []).reduce(
    (s, r) => s + Number(r.valor_gmf),
    0,
  );
  if (totalGmf > 0) {
    partidas.push({
      id: "auto-gmf-50",
      origen: "auto",
      categoria: "permanente",
      subcategoria: "gastos_no_deducibles",
      signo: "mas",
      concepto: "50% GMF no deducible",
      valor: totalGmf * 0.5,
      fuente: "Anexo GMF",
      observacion: "Art. 115 E.T. · solo 50% del GMF es deducible.",
    });
  }

  // 6. Deterioro de cartera · TEMPORARIA · suma o resta según signo
  const dcMetodo = (declaracion.dc_metodo ?? "general") as
    | "general"
    | "individual"
    | "combinado";
  const dc0 = num(declaracion.dc_cartera_0_90);
  const dc1 = num(declaracion.dc_cartera_91_180);
  const dc2 = num(declaracion.dc_cartera_181_360);
  const dc3 = num(declaracion.dc_cartera_360_mas);
  const dcSaldoCont = num(declaracion.dc_saldo_contable);
  const provGen = dc0 * 0 + dc1 * 0.05 + dc2 * 0.1 + dc3 * 0.15;
  const provInd = dc3 * 0.33;
  const provCombo = Math.max(provGen, provInd);
  const provFiscal =
    dcMetodo === "general" ? provGen : dcMetodo === "individual" ? provInd : provCombo;
  const ajusteDc = provFiscal - dcSaldoCont;
  if (Math.abs(ajusteDc) > 0.01) {
    // Si la fiscal > contable, se acepta más deterioro fiscalmente → resta a la
    // utilidad fiscal (deducción adicional) → temporaria deducible con signo "menos".
    // Si fiscal < contable, el deterioro contable no fue todo deducible → suma
    // (vuelve a la utilidad fiscal el exceso) → temporaria deducible con "mas".
    partidas.push({
      id: "auto-deterioro",
      origen: "auto",
      categoria: "temporaria_deducible",
      subcategoria: "gastos_no_deducibles",
      signo: ajusteDc > 0 ? "menos" : "mas",
      concepto:
        ajusteDc > 0
          ? "Mayor provisión fiscal cartera vs contable"
          : "Menor provisión fiscal cartera vs contable (reverso)",
      valor: Math.abs(ajusteDc),
      fuente: "Deterioro Cartera",
      observacion: `Método ${dcMetodo} · Art. 145 E.T. Provisión fiscal $${Math.round(provFiscal).toLocaleString()} vs contable $${Math.round(dcSaldoCont).toLocaleString()}.`,
    });
  }

  // 7. Interés presuntivo socios · permanente · suma (Art. 35 E.T.)
  //    La tasa la fija la DIAN por año (parametros_anuales.tasa_interes_presuntivo),
  //    el loader la trae y la pasa como argumento.
  const tasaIp = tasaInteresPresuntivo;
  const totalIp = (ipRes.data ?? []).reduce((s, p) => {
    const presunto = Number(p.saldo_promedio) * tasaIp * (Number(p.dias) / 360);
    return s + Math.max(0, presunto - Number(p.interes_registrado));
  }, 0);
  if (totalIp > 0) {
    partidas.push({
      id: "auto-int-presuntivo",
      origen: "auto",
      categoria: "permanente",
      subcategoria: "ingresos_fiscales_no_contables",
      signo: "mas",
      concepto: "Interés presuntivo a socios (Art. 35 E.T.)",
      valor: totalIp,
      fuente: "Anexo Intereses Presuntivos",
    });
  }

  // 8. Subcapitalización · permanente · suma (Art. 118-1 E.T.)
  if (declaracion.sub_es_vinculado) {
    const deuda = num(declaracion.sub_deuda_promedio);
    const intereses = num(declaracion.sub_intereses);
    const plAnt =
      num(declaracion.patrimonio_bruto_anterior) - num(declaracion.pasivos_anterior);
    const limite = plAnt * 2;
    const exceso = Math.max(0, deuda - limite);
    const propExc = deuda > 0 ? exceso / deuda : 0;
    const intNoDed = intereses * propExc;
    if (intNoDed > 0.01) {
      partidas.push({
        id: "auto-subcap",
        origen: "auto",
        categoria: "permanente",
        subcategoria: "gastos_no_deducibles",
        signo: "mas",
        concepto: "Intereses no deducibles por subcapitalización (Art. 118-1)",
        valor: intNoDed,
        fuente: "Subcapitalización",
        observacion: `Exceso $${Math.round(exceso).toLocaleString()} / deuda $${Math.round(deuda).toLocaleString()} (${(propExc * 100).toFixed(2)}%).`,
      });
    }
  }

  // 9. Diferencia en cambio · TEMPORARIA · signo según efecto neto
  const trmFinal = num(declaracion.trm_final);
  const totalDifCambio = (dcRes.data ?? []).reduce((s, d) => {
    const valIni = Number(d.valor_usd) * Number(d.trm_inicial);
    const valFin = Number(d.valor_usd) * trmFinal;
    const dif = valFin - valIni;
    return s + (d.tipo === "pasivo" ? -dif : dif);
  }, 0);
  if (Math.abs(totalDifCambio) > 0.01) {
    // Causación fiscal por TRM final · genera diferencia temporaria
    // imponible (si suma a la renta) o deducible (si resta).
    partidas.push({
      id: "auto-dif-cambio",
      origen: "auto",
      categoria:
        totalDifCambio > 0 ? "temporaria_imponible" : "temporaria_deducible",
      subcategoria:
        totalDifCambio > 0
          ? "ingresos_fiscales_no_contables"
          : "gastos_no_deducibles",
      signo: totalDifCambio > 0 ? "mas" : "menos",
      concepto:
        totalDifCambio > 0
          ? "Diferencia en cambio · ingreso fiscal"
          : "Diferencia en cambio · gasto fiscal",
      valor: Math.abs(totalDifCambio),
      fuente: "Anexo Diferencia en Cambio",
      observacion: "Causación fiscal por TRM final · Art. 285 E.T.",
    });
  }

  return partidas;
}

/**
 * Carga las partidas manuales clasificándolas en las 3 categorías NIC 12
 * según el campo `tipo` (legacy: permanente | temporal). Si el legacy está
 * en "temporal" lo asignamos a temporaria_deducible o imponible según signo.
 */
async function calcularPartidasManuales(
  supabase: SC,
  declId: string,
): Promise<PartidaConc[]> {
  const { data } = await supabase
    .from("conciliacion_partidas")
    .select("id, tipo, signo, concepto, valor, observacion, categoria_nic12")
    .eq("declaracion_id", declId);

  return (data ?? []).map((p) => {
    // Si la migración 032 ya asignó categoria_nic12 explícita, úsala.
    let categoria: CategoriaConc;
    const cat = (p as unknown as { categoria_nic12?: string }).categoria_nic12;
    if (cat === "temporaria_deducible" || cat === "temporaria_imponible" || cat === "permanente") {
      categoria = cat;
    } else if (p.tipo === "permanente") {
      categoria = "permanente";
    } else {
      // Legacy "temporal" sin categoría · clasifica por signo
      categoria = p.signo === "mas" ? "temporaria_deducible" : "temporaria_imponible";
    }
    return {
      id: `manual-${p.id}`,
      origen: "manual" as const,
      categoria,
      signo: p.signo as "mas" | "menos",
      concepto: p.concepto,
      valor: Number(p.valor),
      observacion: p.observacion ?? null,
    };
  });
}

/**
 * Loader principal · ensambla los inputs para el engine.
 */
export async function loadConcUtilidades(
  supabase: SC,
  declaracion: DeclMin,
  valoresF110: Map<number, number>,
): Promise<ConcUtilidadesInput> {
  // Tasa de interés presuntivo del Art. 35 E.T. · la DIAN la fija anual
  // y vive en parametros_anuales (codigo='tasa_interes_presuntivo').
  let tasaInteresPresuntivo = 0;
  if (declaracion.ano_gravable != null) {
    const { data: tasaRow } = await supabase
      .from("parametros_anuales")
      .select("valor")
      .eq("ano_gravable", declaracion.ano_gravable)
      .eq("codigo", "tasa_interes_presuntivo")
      .maybeSingle();
    tasaInteresPresuntivo = tasaRow ? Number(tasaRow.valor) : 0;
  }

  const [contables, partidasAuto, partidasManuales] = await Promise.all([
    calcularContablesPyG(supabase, declaracion.id),
    calcularPartidasAuto(supabase, declaracion, tasaInteresPresuntivo),
    calcularPartidasManuales(supabase, declaracion.id),
  ]);

  const utilidadContableNeta =
    num(declaracion.utilidad_contable) - num(declaracion.perdida_contable);

  return {
    utilidadContableNeta,
    contables,
    valoresF110,
    partidas: [...partidasAuto, ...partidasManuales],
  };
}
