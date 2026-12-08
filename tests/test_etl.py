"""
Pruebas del módulo de extracción, transformación y carga.

El ETL es la única pieza del sistema que toca archivos del mundo real, y
por tanto la única donde un fallo entra en forma de dato en lugar de en
forma de excepción. Estas pruebas se concentran en los tres errores que
ninguna verificación contable posterior puede detectar: una unidad mal
declarada, un emisor duplicado y un parámetro que no es un número.
"""

import pytest
from openpyxl import load_workbook

from src import etl


# ═══════════════════════════════════════════════════════════════
#  Lectura de celdas
# ═══════════════════════════════════════════════════════════════

class TestLecturaDeCeldas:

    def test_valor_vacio_es_cero(self, plantilla):
        """En un estado financiero, una partida ausente vale cero."""
        ruta = plantilla(valores={'activos_intangibles': None})
        hoja = load_workbook(ruta, data_only=True)['Balance General']
        fila = next(f for f, c in etl.FILAS_BALANCE.items() if c == 'activos_intangibles')
        assert etl._valor(hoja, fila, 2) == 0.0

    def test_celda_vacia_es_ausencia(self, plantilla):
        """En un parámetro de costo de capital, vacío no es cero: es ausencia."""
        ruta = plantilla(parametros={'rf': 0.04})
        hoja = load_workbook(ruta, data_only=True)[etl.HOJA_PARAMETROS]
        fila_beta = next(f for f, n in etl.FILAS_PARAMETROS.items()
                         if n == 'beta_desapalancado')
        assert etl._celda(hoja, fila_beta, 2) is None

    def test_celda_con_texto_senala_la_celda(self, plantilla):
        """Una beta escrita como texto debe decir en qué celda está."""
        ruta = plantilla(parametros={'beta_desapalancado': '1,43'})
        hoja = load_workbook(ruta, data_only=True)[etl.HOJA_PARAMETROS]
        fila_beta = next(f for f, n in etl.FILAS_PARAMETROS.items()
                         if n == 'beta_desapalancado')
        with pytest.raises(ValueError) as error:
            etl._celda(hoja, fila_beta, 2, 'Emisor X')
        mensaje = str(error.value)
        assert 'Emisor X' in mensaje
        assert f'B{fila_beta}' in mensaje          # referencia de celda
        assert '1,43' in mensaje                    # el valor ofensivo


# ═══════════════════════════════════════════════════════════════
#  Unidad declarada
# ═══════════════════════════════════════════════════════════════

class TestUnidadDeclarada:

    @pytest.mark.parametrize('texto, factor', [
        ('Unidades', 1.0),
        ('unidades (RD$ 1)', 1.0),
        ('Miles', 1_000.0),
        ('miles de pesos dominicanos', 1_000.0),
        ('RD$000', 1_000.0),
        ('Millones', 1_000_000.0),
    ])
    def test_factores(self, plantilla, texto, factor):
        libro = load_workbook(plantilla(unidad=texto), data_only=True)
        assert etl._factor_unidad(libro) == factor

    def test_millones_no_se_confunde_con_miles(self, plantilla):
        """'Millones' contiene 'mil': el orden de comprobación importa."""
        libro = load_workbook(plantilla(unidad='Millones'), data_only=True)
        assert etl._factor_unidad(libro) == 1_000_000.0

    def test_unidad_ausente_se_rechaza(self, plantilla):
        """Suponer una unidad por omisión sería el peor error posible aquí."""
        libro = load_workbook(plantilla(unidad=None), data_only=True)
        with pytest.raises(ValueError, match='no declara la unidad'):
            etl._factor_unidad(libro, 'Emisor X')

    def test_unidad_irreconocible_se_rechaza(self, plantilla):
        libro = load_workbook(plantilla(unidad='pesos'), data_only=True)
        with pytest.raises(ValueError, match='unidad no reconocida'):
            etl._factor_unidad(libro, 'Emisor X')

    def test_escalado_alcanza_los_importes(self, plantilla, referencia):
        ruta = plantilla(unidad='Miles')
        df = etl.leer_plantilla(ruta)
        assert df['ventas_netas'].iloc[0] == referencia['ventas_netas'] * 1_000

    def test_escalado_no_toca_la_tasa_efectiva(self, plantilla, referencia):
        """La tasa es un cociente: escalarla la destruiría."""
        ruta = plantilla(unidad='Miles')
        df = etl.leer_plantilla(ruta)
        assert df['tasa_impuesto_efectiva'].iloc[0] == referencia['tasa_impuesto_efectiva']


# ═══════════════════════════════════════════════════════════════
#  Ejercicios efectivamente llenos
# ═══════════════════════════════════════════════════════════════

class TestEjercicios:

    def test_lee_los_ejercicios_declarados(self, plantilla):
        df = etl.leer_plantilla(plantilla(anios=(2022, 2023, 2024)))
        assert list(df['anio']) == [2022, 2023, 2024]

    def test_columna_sin_activo_se_descarta(self, plantilla):
        """
        Un ejercicio con año pero sin cifras produciría una fila entera en
        ceros, que no interrumpe nada y contamina los indicadores con
        divisiones por cero. Es peor que un error.
        """
        ruta = plantilla(anios=(2022, 2023), por_anio={2023: {'activo_total': 0}})
        df = etl.leer_plantilla(ruta)
        assert list(df['anio']) == [2022]

    def test_plantilla_sin_ningun_ejercicio_se_rechaza(self, plantilla):
        ruta = plantilla(anios=(2022,), por_anio={2022: {'activo_total': 0}})
        with pytest.raises(ValueError, match='ningún ejercicio con datos'):
            etl.leer_plantilla(ruta)

    def test_un_solo_ejercicio_es_valido(self, plantilla):
        """Una plantilla se llena por partes; media plantilla debe cargar."""
        df = etl.leer_plantilla(plantilla(anios=(2022,)))
        assert len(df) == 1


# ═══════════════════════════════════════════════════════════════
#  Verificaciones contables de la plantilla
# ═══════════════════════════════════════════════════════════════

class TestVerificaciones:

    def test_balance_descuadrado_se_rechaza(self, plantilla):
        ruta = plantilla(cuadre=5_000.0)
        with pytest.raises(ValueError, match='Descuadre en el balance'):
            etl.leer_plantilla(ruta)

    def test_distribucion_inconsistente_se_rechaza(self, plantilla):
        ruta = plantilla(distribucion=5_000.0)
        with pytest.raises(ValueError, match='Distribución del resultado'):
            etl.leer_plantilla(ruta)

    def test_descuadre_dentro_de_tolerancia_se_acepta(self, plantilla):
        """La tolerancia existe por el redondeo de la unidad declarada."""
        ruta = plantilla(cuadre=etl.TOLERANCIA_CUADRE / 2)
        assert len(etl.leer_plantilla(ruta)) == 2

    def test_hojas_faltantes_se_senalan(self, tmp_path):
        from openpyxl import Workbook
        ruta = tmp_path / 'incompleta.xlsx'
        libro = Workbook()
        libro.active.title = 'Datos Generales'
        libro.save(ruta)
        with pytest.raises(ValueError, match='faltan las hojas'):
            etl.leer_plantilla(ruta)


# ═══════════════════════════════════════════════════════════════
#  Parámetros de costo de capital
# ═══════════════════════════════════════════════════════════════

class TestParametros:

    def test_se_leen_de_la_plantilla(self, plantilla):
        df = etl.leer_plantilla(plantilla(anios=(2022,)))
        por_anio = df.attrs['parametros']['por_anio']
        assert por_anio[2022]['beta_desapalancado'] == 1.00
        assert por_anio[2022]['rf'] == 0.04

    def test_el_sector_viaja_con_el_emisor(self, plantilla):
        df = etl.leer_plantilla(plantilla(sector='Siderurgia'))
        assert df.attrs['parametros']['sector'] == 'Siderurgia'

    def test_hoja_de_parametros_es_opcional(self, plantilla):
        """Una plantilla sin la hoja no interrumpe la consolidación."""
        df = etl.leer_plantilla(plantilla(hoja_parametros=False))
        assert df.attrs['parametros']['por_anio'] == {}

    def test_parametro_ausente_no_se_inventa(self, plantilla):
        ruta = plantilla(anios=(2022,), parametros={'rf': 0.04})
        df = etl.leer_plantilla(ruta)
        assert 'beta_desapalancado' not in df.attrs['parametros']['por_anio'][2022]


# ═══════════════════════════════════════════════════════════════
#  Generación de los CSV de parámetros
# ═══════════════════════════════════════════════════════════════

class TestEscrituraDeParametros:

    def _rutas(self, tmp_path, monkeypatch):
        sector = tmp_path / 'parametros_sector.csv'
        mercado = tmp_path / 'parametros_mercado.csv'
        monkeypatch.setattr(etl, 'ARCHIVO_SECTOR', sector)
        monkeypatch.setattr(etl, 'ARCHIVO_MERCADO', mercado)
        return sector, mercado

    def test_escribe_ambos_archivos(self, tmp_path, monkeypatch):
        sector, mercado = self._rutas(tmp_path, monkeypatch)
        etl._escribir_parametros({
            'Emisor A, S.A.': {'sector': 'Acero',
                               'por_anio': {2022: dict(rf=.04, erp=.05, crp=.03,
                                                       beta_desapalancado=1.1)}}})
        assert sector.exists() and mercado.exists()
        assert 'Emisor A, S.A.' in sector.read_text(encoding='utf-8-sig')

    def test_el_nombre_con_coma_queda_entrecomillado(self, tmp_path, monkeypatch):
        """Sin comillas, 'Emisor A, S.A.' se parte en dos campos."""
        sector, _ = self._rutas(tmp_path, monkeypatch)
        etl._escribir_parametros({
            'Emisor A, S.A.': {'sector': 'Acero',
                               'por_anio': {2022: {'beta_desapalancado': 1.1}}}})
        import pandas as pd
        leido = pd.read_csv(sector)
        assert leido['empresa'].iloc[0] == 'Emisor A, S.A.'

    def test_sector_ausente_no_se_inventa(self, tmp_path, monkeypatch):
        """El dato pertenece a la plantilla, no al código."""
        sector, _ = self._rutas(tmp_path, monkeypatch)
        filas, _, avisos = etl._escribir_parametros({
            'Emisor A': {'sector': None,
                         'por_anio': {2022: {'beta_desapalancado': 1.1}}}})
        assert filas[0]['sector'] is None
        assert any('no declara sector' in a for a in avisos)

    def test_emisor_sin_beta_no_entra(self, tmp_path, monkeypatch):
        self._rutas(tmp_path, monkeypatch)
        filas, _, _ = etl._escribir_parametros({
            'Emisor A': {'sector': 'Acero', 'por_anio': {2022: {'rf': 0.04}}}})
        assert filas == []

    def test_betas_distintas_entre_ejercicios_avisan(self, tmp_path, monkeypatch):
        self._rutas(tmp_path, monkeypatch)
        filas, _, avisos = etl._escribir_parametros({
            'Emisor A': {'sector': 'Acero', 'por_anio': {
                2022: {'beta_desapalancado': 1.1},
                2023: {'beta_desapalancado': 1.4}}}})
        assert any('betas distintas' in a for a in avisos)
        assert filas[0]['beta_desapalancado'] == 1.4      # la del más reciente

    def test_insumos_de_mercado_discrepantes_avisan(self, tmp_path, monkeypatch):
        """Una discrepancia indica que una plantilla no se actualizó."""
        self._rutas(tmp_path, monkeypatch)
        _, mercado, avisos = etl._escribir_parametros({
            'Emisor A': {'sector': 'A', 'por_anio': {2022: {'rf': 0.04}}},
            'Emisor B': {'sector': 'B', 'por_anio': {2022: {'rf': 0.09}}}})
        assert any('difiere entre emisores' in a for a in avisos)
        assert mercado[2022]['tasa_libre_riesgo'] == 0.04   # prevalece el primero


# ═══════════════════════════════════════════════════════════════
#  Consolidación
# ═══════════════════════════════════════════════════════════════

class TestConsolidacion:

    def _preparar(self, plantilla, monkeypatch, tmp_path):
        monkeypatch.setattr(etl, 'ARCHIVO_SECTOR', tmp_path / 'sector.csv')
        monkeypatch.setattr(etl, 'ARCHIVO_MERCADO', tmp_path / 'mercado.csv')
        return plantilla.directorio, tmp_path / 'consolidado.csv'

    def test_consolida_varios_emisores(self, plantilla, monkeypatch, tmp_path):
        entrada, salida = self._preparar(plantilla, monkeypatch, tmp_path)
        plantilla('a.xlsx', emisor='Emisor A', anios=(2022, 2023))
        plantilla('b.xlsx', emisor='Emisor B', anios=(2022,))
        df = etl.consolidar(entrada, salida)
        assert len(df) == 3
        assert sorted(df['empresa'].unique()) == ['Emisor A', 'Emisor B']
        assert salida.exists()

    def test_emisor_duplicado_se_rechaza(self, plantilla, monkeypatch, tmp_path):
        """
        Cada copia cuadra por separado y el consolidado trae sus ejercicios
        dos veces. Ninguna verificación contable lo detecta.
        """
        entrada, salida = self._preparar(plantilla, monkeypatch, tmp_path)
        plantilla('uno.xlsx', emisor='Emisor A')
        plantilla('dos.xlsx', emisor='Emisor A')
        with pytest.raises(ValueError, match='mismo emisor'):
            etl.consolidar(entrada, salida)

    def test_ignora_temporales_de_excel(self, plantilla, monkeypatch, tmp_path):
        entrada, salida = self._preparar(plantilla, monkeypatch, tmp_path)
        plantilla('a.xlsx', emisor='Emisor A')
        plantilla('~$a.xlsx', emisor='Emisor A')
        assert len(etl.consolidar(entrada, salida)) == 2

    def test_carpeta_vacia_se_senala(self, tmp_path, monkeypatch):
        vacia = tmp_path / 'vacia'
        vacia.mkdir()
        with pytest.raises(FileNotFoundError, match='No hay archivos'):
            etl.consolidar(vacia, tmp_path / 'salida.csv')

    def test_el_consolidado_sale_ordenado(self, plantilla, monkeypatch, tmp_path):
        entrada, salida = self._preparar(plantilla, monkeypatch, tmp_path)
        plantilla('z.xlsx', emisor='Zeta', anios=(2023, 2022))
        plantilla('a.xlsx', emisor='Alfa', anios=(2022, 2023))
        df = etl.consolidar(entrada, salida)
        assert list(zip(df['empresa'], df['anio'])) == [
            ('Alfa', 2022), ('Alfa', 2023), ('Zeta', 2022), ('Zeta', 2023)]
