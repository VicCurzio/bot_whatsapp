"""
Tests de la tanda completa con pywhatkit y la ventana simulados.

No se manda nada: `pywhatkit` se reemplaza por un doble que anota a quien le
habria mandado. La ventana tampoco se abre, asi corren sin pantalla.
"""

import csv
import importlib
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import envio
import envios_log
from contactos import Hoja
from tanda import Tiempos, armar_lista


@pytest.fixture
def pywhatkit(monkeypatch, tmp_path):
    doble = SimpleNamespace(sendwhatmsg_instantly=MagicMock())
    monkeypatch.setitem(sys.modules, "pywhatkit", doble)
    monkeypatch.setattr(envio, "CARPETA_DE_TRABAJO", tmp_path / "trabajo")
    monkeypatch.setattr(envios_log, "CARPETA_REGISTROS", tmp_path / "envios")
    return doble.sendwhatmsg_instantly


@pytest.fixture
def bot(monkeypatch, pywhatkit):
    for modulo in ("customtkinter", "tkinter"):
        monkeypatch.setitem(sys.modules, modulo, MagicMock())
    monkeypatch.delitem(sys.modules, "bot_gui", raising=False)
    bot_gui = importlib.import_module("bot_gui")

    ventana = object.__new__(bot_gui.WhatsAppBotGUI)
    for widget in (
        "progress_bar", "progress_label", "log_text", "status_bar",
        "start_btn", "stop_btn", "test_btn",
    ):
        setattr(ventana, widget, MagicMock())
    ventana.root = SimpleNamespace(after=lambda _ms, f, *args: f(*args))
    ventana.archivo_actual = "contactos.xlsx"
    ventana.running = True
    ventana.stop_requested = False
    ventana.pausas = []
    ventana._esperar_con_stop = ventana.pausas.append
    yield ventana
    sys.modules.pop("bot_gui", None)


def _lista(*telefonos):
    filas = [{"Tel": t} for t in telefonos]
    return armar_lista({"Uno": Hoja("Uno", ["Tel"], filas)}, "Tel")


def _registro(tmp_path):
    (archivo,) = (tmp_path / "envios").glob("*.csv")
    with archivo.open(encoding="utf-8-sig", newline="") as f:
        return [(r["fila"], r["estado"]) for r in csv.DictReader(f)]


TIEMPOS = Tiempos(inicio=1, carga=25, pausa_min=7, pausa_max=7)


def test_manda_a_la_lista_y_anota_cada_fila(bot, pywhatkit, tmp_path):
    bot._ejecutar_bot(_lista("1123456781", "123", "1123456782"), TIEMPOS, "hola")

    assert [c.args[0] for c in pywhatkit.call_args_list] == ["+5491123456781", "+5491123456782"]
    assert _registro(tmp_path) == [("2", "enviado"), ("3", "salteado"), ("4", "enviado")]
    assert bot.pausas == [1, 7]


def test_despues_de_un_error_tambien_espera(bot, pywhatkit, tmp_path):
    pywhatkit.side_effect = [RuntimeError("fallo"), None]

    bot._ejecutar_bot(_lista("1123456781", "1123456782"), TIEMPOS, "hola")

    assert _registro(tmp_path) == [("2", "fallido"), ("3", "enviado")]
    assert bot.pausas == [1, 7]


def test_detener_corta_la_tanda(bot, pywhatkit, tmp_path):
    pywhatkit.side_effect = lambda *_a, **_k: setattr(bot, "stop_requested", True)

    bot._ejecutar_bot(_lista("1123456781", "1123456782"), TIEMPOS, "hola")

    assert _registro(tmp_path) == [("2", "enviado")]


def test_al_terminar_se_puede_volver_a_iniciar(bot, pywhatkit):
    bot._ejecutar_bot(_lista("1123456781"), TIEMPOS, "hola")

    assert bot.running is False
    bot.start_btn.configure.assert_called_with(state="normal")


def test_sin_internet_lo_explica(monkeypatch):
    class InternetException(Exception):
        pass

    class Buscador:
        def find_spec(self, nombre, *_):
            if nombre == "pywhatkit":
                raise InternetException("Error while connecting")

    monkeypatch.delitem(sys.modules, "pywhatkit", raising=False)
    monkeypatch.setattr(sys, "meta_path", [Buscador(), *sys.meta_path])

    with pytest.raises(envio.NoSePuedeEnviar, match="No hay conexión a internet"):
        envio.preparar()
