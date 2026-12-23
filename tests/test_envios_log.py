"""Tests del registro y de lo que se lee de el para retomar."""

from envios_log import ENVIADO, FALLIDO, INICIADO, RegistroDeTanda, leer_historial

A, B = "+5491123456781", "+5491123456782"


def _tanda(carpeta, *filas, mensaje="hola", id_envio=""):
    registro = RegistroDeTanda("c.xlsx", carpeta, mensaje, id_envio)
    for estado, numero in filas:
        registro._anotar(numero, estado)
    registro.cerrar()
    return registro


def test_dos_tandas_en_el_mismo_segundo_no_se_pisan(tmp_path):
    rutas = {_tanda(tmp_path, (ENVIADO, A)).ruta for _ in range(3)}
    assert len(rutas) == len(list(tmp_path.glob("*.csv"))) == 3


def test_sin_registros(tmp_path):
    assert leer_historial("hola", tmp_path / "no-existe").estados == {}


def test_otro_mensaje_no_cuenta(tmp_path):
    _tanda(tmp_path, (ENVIADO, A))
    assert leer_historial("chau", tmp_path).estados == {}
    assert leer_historial("  hola\n", tmp_path).estados == {"1123456781": ENVIADO}


def test_queda_el_ultimo_estado(tmp_path):
    _tanda(tmp_path, (INICIADO, A), (FALLIDO, A), (INICIADO, B))
    assert leer_historial("hola", tmp_path).estados == {
        "1123456781": FALLIDO,
        "1123456782": INICIADO,
    }


def test_mandar_de_nuevo_a_todos_empieza_de_cero(tmp_path):
    """Si no, retomar el segundo envio saltearia a los del primero."""
    _tanda(tmp_path, (ENVIADO, A), (ENVIADO, B))
    segundo = _tanda(tmp_path, (ENVIADO, A))

    historial = leer_historial("hola", tmp_path)

    assert historial.id_envio == segundo.id_envio
    assert historial.estados == {"1123456781": ENVIADO}


def test_registro_guardado_desde_excel_se_avisa(tmp_path):
    (tmp_path / "20260101-000000.csv").write_text("id_tanda;numero\n1;2\n", encoding="utf-8")
    assert leer_historial("hola", tmp_path).ilegibles == ["20260101-000000.csv"]


def test_registro_de_una_version_vieja_se_ignora(tmp_path):
    (tmp_path / "20260101-000000.csv").write_text(
        f"id_tanda,numero,estado\n1,{A},enviado\n", encoding="utf-8"
    )
    historial = leer_historial("hola", tmp_path)
    assert historial.estados == {} and historial.ilegibles == []
