"""Tests de lo que se decide antes de mandar: a quien, tiempos y mensaje."""

import pytest

from contactos import Hoja
from tanda import (
    MENSAJE_EJEMPLO,
    TODAS_LAS_PESTANAS,
    armar_lista,
    leer_tiempos,
    validar_mensaje,
)


def _hojas():
    def hoja(nombre, *telefonos):
        filas = [{"Nombre": f"N{i}", "Tel": t} for i, t in enumerate(telefonos)]
        return Hoja(nombre=nombre, columnas=["Nombre", "Tel"], filas=filas)

    return {
        "Uno": hoja("Uno", "1123456781", "mandar 1123456785", None, "123"),
        "Dos": hoja("Dos", "1123456783"),
    }


class TestArmarLista:
    def test_solo_la_pestana_elegida(self):
        lista = armar_lista(_hojas(), "Tel", "Dos")
        assert [c.numero for c in lista] == ["+5491123456783"]

    def test_todas_las_pestanas(self):
        lista = armar_lista(_hojas(), "Tel", TODAS_LAS_PESTANAS)
        assert [c.numero for c in lista if c.numero] == ["+5491123456781", "+5491123456783"]

    def test_las_que_no_se_mandan_dicen_fila_y_motivo(self):
        lista = armar_lista(_hojas(), "Tel", "Uno")
        assert [(c.fila, c.motivo) for c in lista if not c.numero] == [
            (3, "marcado como 'mandar'"),
            (4, "sin telefono"),
            (5, "numero invalido"),
        ]

    def test_el_repetido_se_manda_una_sola_vez(self):
        """Con y sin el 9 es el mismo telefono, y tambien entre pestanas."""
        hojas = _hojas()
        hojas["Dos"].filas.append({"Nombre": "Otra vez", "Tel": "54 11 2345-6781"})
        lista = armar_lista(hojas, "Tel")
        assert [c.numero for c in lista if c.numero] == ["+5491123456781", "+5491123456783"]
        assert lista[-1].motivo == "repetido (Uno, fila 2)"

    def test_marcado_en_una_fila_no_se_manda_por_ninguna(self):
        """Tampoco si la marca esta en una pestana que no se eligio."""
        hojas = _hojas()
        hojas["Dos"].filas.append({"Nombre": "Sin marca", "Tel": "1123456785"})
        lista = armar_lista(hojas, "Tel", "Dos")
        assert [c.numero for c in lista] == ["+5491123456783", None]
        assert lista[1].motivo == "marcado como 'mandar' en otra fila"

    def test_columna_que_no_existe(self):
        assert armar_lista(_hojas(), "Celular") == []


class TestLeerTiempos:
    def test_validos(self):
        assert leer_tiempos("10", "25", "25", "40").pausa_max == 40

    @pytest.mark.parametrize(
        "valores",
        [
            ("10", "25", "40", "25"),
            ("10", "3", "25", "40"),
            ("-1", "25", "25", "40"),
            ("10", "25", "-5", "40"),
            ("", "25", "25", "40"),
            ("10", "25", "2.5", "40"),
        ],
    )
    def test_invalidos(self, valores):
        with pytest.raises(ValueError):
            leer_tiempos(*valores)


@pytest.mark.parametrize("mensaje", ["", "  \n", MENSAJE_EJEMPLO, MENSAJE_EJEMPLO + " a"])
def test_mensaje_que_no_se_puede_mandar(mensaje):
    with pytest.raises(ValueError):
        validar_mensaje(mensaje)


def test_mensaje_propio():
    validar_mensaje("Hola, el turno es mañana.")
