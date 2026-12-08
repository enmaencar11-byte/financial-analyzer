"""
Pruebas del catálogo de razones financieras.

Cada uno de los treinta y tres indicadores se contrasta contra un valor
calculado a mano sobre el emisor de referencia de conftest.py. Las cifras
de ese emisor están elegidas para que los resultados salgan exactos: una
razón corriente de 2.0000, un ROE de 0.2000, noventa y un días y cuarto
de inventario. Cuando una de estas pruebas falla, el valor esperado se
puede recalcular con una hoja de papel, que es la única forma de saber si
el error está en el sistema o en la prueba.

Se prueban además las tres situaciones en que un cociente correctamente
programado produciría un resultado engañoso: denominador nulo, patrimonio
negativo y numerador negativo legítimo.
"""

import math

import pandas as pd
import pytest

from src.ratios import (
    CATALOGO, CATEGORIAS, IDENTIFICADORES,
    calcular_todos, calcular_largo, resumen,
)
from src.ratios import activity, leverage, liquidity, profitability


# ═══════════════════════════════════════════════════════════════
#  Valores esperados, con su aritmética a la vista
# ═══════════════════════════════════════════════════════════════

ESPERADO = {
    # Liquidez
    'Razón corriente':                  2.0,          # 400,000 ÷ 200,000
    'Prueba ácida':                     1.25,         # (400,000 − 150,000) ÷ 200,000
    'Razón de efectivo':                0.25,         # 50,000 ÷ 200,000
    'Capital de trabajo neto':          200_000.0,    # 400,000 − 200,000
    'Capital de trabajo / Activos':     0.20,         # 200,000 ÷ 1,000,000
    'Deuda CP / Deuda total':           0.25,         # 50,000 ÷ 200,000
    # Rentabilidad
    'Margen bruto':                     0.40,         # 400,000 ÷ 1,000,000
    'Margen operativo':                 0.20,         # 200,000 ÷ 1,000,000
    'Margen EBITDA':                    0.25,         # 250,000 ÷ 1,000,000
    'Margen neto':                      0.12,         # 120,000 ÷ 1,000,000
    'Margen NOPAT':                     0.15,         # 150,000 ÷ 1,000,000
    'ROA':                              0.12,         # 120,000 ÷ 1,000,000
    'ROE':                              0.20,         # 120,000 ÷ 600,000
    'ROIC':                             0.1875,       # 150,000 ÷ 800,000
    'ROCE':                             0.25,         # 200,000 ÷ (1,000,000 − 200,000)
    # Apalancamiento
    'Endeudamiento total':              0.40,         # 400,000 ÷ 1,000,000
    'Endeudamiento financiero':         1 / 3,        # 200,000 ÷ 600,000
    'Deuda / Patrimonio':               2 / 3,        # 400,000 ÷ 600,000
    'Apalancamiento financiero':        5 / 3,        # 1,000,000 ÷ 600,000
    'Cobertura de intereses (EBIT)':    5.0,          # 200,000 ÷ 40,000
    'Cobertura de intereses (EBITDA)':  6.25,         # 250,000 ÷ 40,000
    'Deuda financiera / EBITDA':        0.80,         # 200,000 ÷ 250,000
    'Deuda neta / EBITDA':              0.60,         # (200,000 − 50,000) ÷ 250,000
    'Calidad de la deuda':              0.50,         # 200,000 ÷ 400,000
    # Actividad
    'Rotación de activos':              1.0,          # 1,000,000 ÷ 1,000,000
    'Rotación de inventarios':          4.0,          # 600,000 ÷ 150,000
    'Días de inventario':               91.25,        # 365 × 150,000 ÷ 600,000
    'Rotación de cuentas por cobrar':   5.0,          # 1,000,000 ÷ 200,000
    'Días de cobro (DSO)':              73.0,         # 365 × 200,000 ÷ 1,000,000
    'Rotación de cuentas por pagar':    6.0,          # 600,000 ÷ 100,000
    'Días de pago (DPO)':               365 * 100_000 / 600_000,
    'Ciclo operativo':                  164.25,       # 91.25 + 73.00
    'Ciclo de conversión de efectivo':  164.25 - 365 * 100_000 / 600_000,
}


@pytest.fixture
def marco(referencia):
    """El emisor de referencia como DataFrame de un solo ejercicio."""
    return pd.DataFrame([{'empresa': 'Referencia', 'anio': 2024, **referencia}])


def _un_valor(funcion, marco):
    return float(funcion(marco).iloc[0])


# ═══════════════════════════════════════════════════════════════
#  Los treinta y tres valores
# ═══════════════════════════════════════════════════════════════

@pytest.mark.parametrize(
    'categoria, modulo, funcion, etiqueta',
    [(c, m, f, e) for c, m, f, e, _ in CATALOGO],
    ids=[e[3] for e in CATALOGO],
)
def test_valor_calculado_a_mano(marco, categoria, modulo, funcion, etiqueta):
    obtenido = _un_valor(getattr(modulo, funcion), marco)
    assert obtenido == pytest.approx(ESPERADO[etiqueta], rel=1e-12)


# ═══════════════════════════════════════════════════════════════
#  Integridad del catálogo
# ═══════════════════════════════════════════════════════════════

class TestCatalogo:

    def test_son_treinta_y_tres(self):
        assert len(CATALOGO) == 33

    def test_reparto_por_categoria(self):
        assert resumen() == {'Liquidez': 6, 'Rentabilidad': 9,
                             'Apalancamiento': 9, 'Actividad': 9, 'TOTAL': 33}

    def test_sin_etiquetas_repetidas(self):
        """Una etiqueta repetida sobrescribiría una columna en la tabla ancha."""
        etiquetas = [e[3] for e in CATALOGO]
        assert len(set(etiquetas)) == len(etiquetas)

    def test_sin_funciones_repetidas(self):
        pares = [(e[1].__name__, e[2]) for e in CATALOGO]
        assert len(set(pares)) == len(pares)

    def test_cada_funcion_existe(self):
        for _, modulo, funcion, etiqueta, _ in CATALOGO:
            assert callable(getattr(modulo, funcion, None)), etiqueta

    def test_categorias_declaradas_coinciden(self):
        assert sorted({e[0] for e in CATALOGO}) == sorted(CATEGORIAS)

    def test_decimales_no_negativos(self):
        assert all(isinstance(e[4], int) and e[4] >= 0 for e in CATALOGO)


# ═══════════════════════════════════════════════════════════════
#  Denominadores que invalidan el cociente
# ═══════════════════════════════════════════════════════════════

class TestDenominadoresProblematicos:

    def test_denominador_nulo_no_devuelve_cero(self, marco):
        """
        Un cociente con denominador cero carece de definición.
        Representarlo como cero introduciría un valor falso en las medias
        y en los análisis de tendencia.
        """
        marco.loc[0, 'pasivo_corriente_total'] = 0
        assert math.isnan(_un_valor(liquidity.razon_corriente, marco))

    def test_sin_deuda_financiera_la_concentracion_no_es_cero(self, marco):
        marco.loc[0, 'deuda_financiera_total'] = 0
        assert math.isnan(_un_valor(liquidity.razon_deuda_corto_plazo, marco))

    def test_sin_gastos_financieros_la_cobertura_no_es_cero(self, marco):
        """Una empresa sin deuda no tiene cobertura infinita: no aplica."""
        marco.loc[0, 'gastos_financieros'] = 0
        assert math.isnan(_un_valor(leverage.cobertura_interes, marco))

    def test_patrimonio_negativo_no_produce_roe_positivo(self, marco):
        """
        Con pérdidas acumuladas superiores al capital, dividir una pérdida
        entre un patrimonio negativo devuelve un número positivo por doble
        negación, y presentaría como rentable a una empresa técnicamente
        insolvente.
        """
        marco.loc[0, 'patrimonio_total'] = -100_000
        marco.loc[0, 'utilidad_neta'] = -50_000
        assert math.isnan(_un_valor(profitability.retorno_sobre_patrimonio, marco))

    @pytest.mark.parametrize('funcion', [
        profitability.retorno_sobre_patrimonio,
        leverage.endeudamiento_financiero,
        leverage.deuda_sobre_patrimonio,
        leverage.apalancamiento_financiero,
    ])
    def test_patrimonio_negativo_invalida_los_indicadores_patrimoniales(self, marco, funcion):
        marco.loc[0, 'patrimonio_total'] = -100_000
        assert math.isnan(_un_valor(funcion, marco))

    def test_ebitda_negativo_invalida_los_multiplos_de_deuda(self, marco):
        """Años de generación necesarios para pagar la deuda: con EBITDA
        negativo la pregunta no tiene respuesta numérica."""
        marco.loc[0, 'ebitda'] = -50_000
        assert math.isnan(_un_valor(leverage.deuda_financiera_ebitda, marco))

    def test_caja_neta_se_conserva_como_valor_negativo(self, marco):
        """
        Cuando el efectivo supera a la deuda financiera, la deuda neta es
        negativa. Ese valor es informativo y debe conservarse: indica
        posición de caja neta, no un error.
        """
        marco.loc[0, 'efectivo_equivalentes'] = 300_000
        obtenido = _un_valor(leverage.deuda_neta_ebitda, marco)
        assert obtenido == pytest.approx((200_000 - 300_000) / 250_000)
        assert obtenido < 0


# ═══════════════════════════════════════════════════════════════
#  Relaciones que deben cumplirse entre indicadores
# ═══════════════════════════════════════════════════════════════

class TestRelaciones:

    def test_el_ciclo_operativo_es_la_suma_de_sus_partes(self, marco):
        assert _un_valor(activity.ciclo_operativo, marco) == pytest.approx(
            _un_valor(activity.dias_inventario, marco)
            + _un_valor(activity.dias_cuentas_por_cobrar, marco))

    def test_el_ciclo_de_efectivo_descuenta_el_plazo_de_pago(self, marco):
        assert _un_valor(activity.ciclo_conversion_efectivo, marco) == pytest.approx(
            _un_valor(activity.ciclo_operativo, marco)
            - _un_valor(activity.dias_cuentas_por_pagar, marco))

    def test_los_dias_son_el_inverso_de_la_rotacion(self, marco):
        assert _un_valor(activity.dias_inventario, marco) == pytest.approx(
            365 / _un_valor(activity.rotacion_inventarios, marco))

    def test_la_prueba_acida_descuenta_el_inventario(self, marco):
        corriente = _un_valor(liquidity.razon_corriente, marco)
        acida = _un_valor(liquidity.prueba_acida, marco)
        inventario_sobre_pasivo = 150_000 / 200_000
        assert corriente - acida == pytest.approx(inventario_sobre_pasivo)

    def test_el_roic_no_es_el_roa_del_nopat(self, marco):
        """
        El ROIC excluye el financiamiento espontáneo de proveedores, que
        no tiene costo explícito. Si coincidiera con NOPAT sobre activo
        total, el capital invertido estaría mal construido.
        """
        roic = _un_valor(profitability.roic, marco)
        nopat_sobre_activo = 150_000 / 1_000_000
        assert roic == pytest.approx(0.1875)
        assert roic != pytest.approx(nopat_sobre_activo)

    def test_el_endeudamiento_financiero_excluye_a_proveedores(self, marco):
        """Distingue la deuda con costo del pasivo total."""
        financiero = _un_valor(leverage.endeudamiento_financiero, marco)
        total = _un_valor(leverage.deuda_sobre_patrimonio, marco)
        assert financiero < total

    def test_la_cobertura_con_ebitda_supera_a_la_de_ebit(self, marco):
        """El EBITDA añade la depreciación, que no consume efectivo."""
        assert (_un_valor(leverage.cobertura_interes_ebitda, marco)
                > _un_valor(leverage.cobertura_interes, marco))


# ═══════════════════════════════════════════════════════════════
#  Tablas de salida
# ═══════════════════════════════════════════════════════════════

class TestTablaAncha:

    def test_una_columna_por_indicador(self, marco):
        tabla = calcular_todos(marco)
        assert list(tabla.columns) == IDENTIFICADORES + [e[3] for e in CATALOGO]

    def test_una_fila_por_emisor_y_ejercicio(self, referencia):
        marco = pd.DataFrame([
            {'empresa': 'A', 'anio': 2023, **referencia},
            {'empresa': 'A', 'anio': 2024, **referencia},
            {'empresa': 'B', 'anio': 2024, **referencia},
        ])
        assert len(calcular_todos(marco)) == 3

    def test_aplica_los_decimales_del_catalogo(self, marco):
        """El catálogo fija la precisión de presentación de cada indicador."""
        tabla = calcular_todos(marco)
        assert tabla['Días de pago (DPO)'].iloc[0] == pytest.approx(60.8)
        assert tabla['Apalancamiento financiero'].iloc[0] == pytest.approx(1.67)
        assert tabla['Endeudamiento financiero'].iloc[0] == pytest.approx(0.333)

    def test_filtra_por_categoria(self, marco):
        tabla = calcular_todos(marco, categoria='Liquidez')
        assert len(tabla.columns) == len(IDENTIFICADORES) + 6

    def test_categoria_desconocida_se_rechaza(self, marco):
        with pytest.raises(ValueError, match='Categoría desconocida'):
            calcular_todos(marco, categoria='Solvencia')


class TestTablaLarga:

    def test_treinta_y_tres_filas_por_observacion(self, marco):
        assert len(calcular_largo(marco)) == 33

    def test_conserva_la_categoria_y_el_nombre_de_funcion(self, marco):
        largo = calcular_largo(marco)
        assert {'categoria', 'indicador', 'funcion', 'valor'} <= set(largo.columns)
        assert sorted(largo['categoria'].unique()) == sorted(CATEGORIAS)

    def test_coincide_con_la_tabla_ancha(self, marco):
        """Las dos formas presentan los mismos números."""
        ancha = calcular_todos(marco)
        largo = calcular_largo(marco).set_index('indicador')['valor']
        for _, _, _, etiqueta, _ in CATALOGO:
            assert ancha[etiqueta].iloc[0] == pytest.approx(largo[etiqueta])
