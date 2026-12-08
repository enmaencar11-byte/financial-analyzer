"""
Fixtures compartidas por la batería de pruebas de FinAnalyzer Pro.

Dos piezas:

1. ``EMISOR_REFERENCIA``, un juego de cifras elegidas para que todos los
   indicadores salgan en valores exactos y verificables a mano. Un activo
   total de un millón, ventas de un millón y un patrimonio de seiscientos
   mil producen una razón corriente de 2.0000, un ROE de 0.2000, un Zʺ de
   8.2960 y un EVA de 40,500 clavados. Cuando una prueba falla, el valor
   esperado se puede recalcular con una hoja de papel, que es la única
   forma de distinguir un error del sistema de un error de la prueba.

2. ``construir_plantilla``, que fabrica un .xlsx con la estructura que el
   ETL espera. Escribe valores literales y ninguna fórmula: openpyxl no
   calcula, y el ETL lee con ``data_only=True``, de modo que una plantilla
   con fórmulas se leería vacía. Esto mantiene la batería ejecutable sin
   Excel ni LibreOffice instalados.
"""

import pytest
from openpyxl import Workbook

from src.etl import (
    FILAS_BALANCE,
    FILAS_RESULTADOS,
    FILAS_PARAMETROS,
    FILA_ENCABEZADO_ANIOS,
    FILA_NOMBRE_REAL,
    FILA_NOMBRE_TRABAJO,
    FILA_SECTOR,
    FILA_UNIDAD,
    FILA_CUADRE,
    FILA_DISTRIBUCION,
    HOJA_PARAMETROS,
)

# ── Emisor de referencia ─────────────────────────────────────────
#
# Verificación a mano de las cifras que de aquí se derivan:
#
#   Razón corriente       400,000 ÷ 200,000             = 2.0000
#   Prueba ácida      (400,000 − 150,000) ÷ 200,000     = 1.2500
#   Margen neto           120,000 ÷ 1,000,000           = 0.1200
#   Rotación de activo  1,000,000 ÷ 1,000,000           = 1.0000
#   Multiplicador       1,000,000 ÷ 600,000             = 1.6667
#   ROE  (DuPont n2)    0.12 × 1.0000 × 1.6667          = 0.2000
#   Cobertura           200,000 ÷ 40,000                = 5.0000
#   Tasa efectiva        40,000 ÷ 160,000               = 0.2500
#   NOPAT               200,000 × (1 − 0.25)            = 150,000
#   EBITDA              200,000 + 50,000                = 250,000
#   Capital invertido   200,000 + 600,000               = 800,000
#   ROIC                150,000 ÷ 800,000               = 0.1875
#
#   Zʺ = 3.25 + 6.56(0.20) + 3.26(0.25) + 6.72(0.20) + 1.05(1.50)
#      = 3.25 + 1.3120 + 0.8150 + 1.3440 + 1.5750 = 8.2960
#
#   Con Rf 4%, ERP 5%, CRP 3%, beta desapalancada 1.00:
#   βL   = 1.00 × [1 + 0.75 × 0.333333]   = 1.2500
#   Ke   = 0.04 + 1.25 × 0.05 + 0.03      = 0.132500
#   Kd   = 40,000 ÷ 200,000               = 0.2000
#   WACC = 0.75 × 0.1325 + 0.25 × 0.15    = 0.136875
#   EVA  = 150,000 − 800,000 × 0.136875   = 40,500
#        = (0.1875 − 0.136875) × 800,000  = 40,500
#
EMISOR_REFERENCIA = {
    # Balance
    'efectivo_equivalentes':             50_000,
    'cuentas_por_cobrar':               200_000,
    'inventarios':                      150_000,
    'otros_activos_corrientes':               0,
    'activo_corriente_total':           400_000,
    'propiedad_planta_equipo_neto':     500_000,
    'activos_intangibles':                    0,
    'otros_activos_no_corrientes':      100_000,
    'activo_no_corriente_total':        600_000,
    'activo_total':                   1_000_000,
    'cuentas_por_pagar':                100_000,
    'deuda_financiera_corto_plazo':      50_000,
    'otros_pasivos_corrientes':          50_000,
    'pasivo_corriente_total':           200_000,
    'deuda_financiera_largo_plazo':     150_000,
    'otros_pasivos_no_corrientes':       50_000,
    'pasivo_no_corriente_total':        200_000,
    'pasivo_total':                     400_000,
    'capital_social':                   300_000,
    'utilidades_retenidas':             250_000,
    'otras_reservas':                    50_000,
    'patrimonio_controladora':          600_000,
    'participaciones_no_controladoras':       0,
    'patrimonio_total':                 600_000,
    'deuda_financiera_total':           200_000,
    'capital_trabajo_neto':             200_000,
    # Resultados
    'ventas_netas':                   1_000_000,
    'costo_ventas':                     600_000,
    'utilidad_bruta':                   400_000,
    'gastos_ventas':                    100_000,
    'gastos_administracion':            100_000,
    'depreciacion_amortizacion':         50_000,
    'otros_gastos_operativos':                0,
    'total_gastos_operativos':          200_000,
    'utilidad_operativa':               200_000,
    'ingresos_financieros':                   0,
    'gastos_financieros':                40_000,
    'otros_ingresos_netos':                   0,
    'utilidad_antes_impuestos':         160_000,
    'impuesto_renta':                    40_000,
    'utilidad_neta':                    120_000,
    'utilidad_neta_controladora':       120_000,
    'utilidad_neta_no_controladoras':         0,
    'ebitda':                           250_000,
    'tasa_impuesto_efectiva':              0.25,
    'nopat':                            150_000,
}

PARAMETROS_REFERENCIA = {
    'rf': 0.04,
    'erp': 0.05,
    'crp': 0.03,
    'beta_desapalancado': 1.00,
}


def construir_plantilla(ruta, *, emisor='Emisor de Prueba', unidad='Unidades',
                        sector='Sector de prueba', anios=(2022, 2023),
                        valores=None, por_anio=None, parametros=PARAMETROS_REFERENCIA,
                        hoja_parametros=True, cuadre=0.0, distribucion=0.0):
    """
    Fabrica una plantilla .xlsx con la estructura que espera el ETL.

    ``valores`` sustituye campos del emisor de referencia en todos los
    ejercicios; ``por_anio`` los sustituye en uno concreto, con la forma
    {año: {campo: valor}}. Un valor ``None`` deja la celda vacía, que es
    como se simula un ejercicio sin llenar.

    ``cuadre`` y ``distribucion`` alimentan las filas de verificación del
    balance y del estado de resultados. Un valor distinto de cero permite
    comprobar que el ETL rechaza una plantilla descuadrada.
    """
    base = dict(EMISOR_REFERENCIA)
    base.update(valores or {})
    por_anio = por_anio or {}

    libro = Workbook()

    generales = libro.active
    generales.title = 'Datos Generales'
    generales.cell(row=FILA_NOMBRE_REAL, column=2, value=emisor)
    generales.cell(row=FILA_NOMBRE_TRABAJO, column=2, value=emisor)
    generales.cell(row=FILA_SECTOR, column=2, value=sector)
    generales.cell(row=FILA_UNIDAD, column=2, value=unidad)

    balance = libro.create_sheet('Balance General')
    resultados = libro.create_sheet('Estado de Resultados')
    hojas = ((balance, FILAS_BALANCE), (resultados, FILAS_RESULTADOS))

    for desplazamiento, anio in enumerate(anios):
        columna = 2 + desplazamiento
        del_anio = dict(base)
        del_anio.update(por_anio.get(anio, {}))

        balance.cell(row=FILA_ENCABEZADO_ANIOS, column=columna, value=anio)
        resultados.cell(row=FILA_ENCABEZADO_ANIOS, column=columna, value=anio)

        for hoja, mapeo in hojas:
            for fila, campo in mapeo.items():
                if campo in del_anio:
                    hoja.cell(row=fila, column=columna, value=del_anio[campo])

        balance.cell(row=FILA_CUADRE, column=columna, value=cuadre)
        resultados.cell(row=FILA_DISTRIBUCION, column=columna, value=distribucion)

    if hoja_parametros:
        hoja = libro.create_sheet(HOJA_PARAMETROS)
        for desplazamiento, anio in enumerate(anios):
            columna = 2 + desplazamiento
            for fila, nombre in FILAS_PARAMETROS.items():
                if parametros and nombre in parametros:
                    hoja.cell(row=fila, column=columna, value=parametros[nombre])

    libro.save(ruta)
    return ruta


@pytest.fixture
def plantilla(tmp_path):
    """Devuelve una función que crea plantillas dentro del tmp_path de la prueba."""
    def crear(nombre='emisor.xlsx', **kwargs):
        return construir_plantilla(tmp_path / nombre, **kwargs)
    crear.directorio = tmp_path
    return crear


@pytest.fixture
def referencia():
    """Copia del emisor de referencia, para que una prueba no contamine a otra."""
    return dict(EMISOR_REFERENCIA)
