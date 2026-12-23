"""
Tests de la tanda completa con pywhatkit y la ventana simulados.

No se manda nada: `pywhatkit` se reemplaza por un doble que anota a quien le
habria mandado. La ventana tampoco se abre, asi corren sin pantalla.
"""

import csv
import importlib
import runpy
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import envio
import envios_log
from contactos import Hoja
from tanda import Tiempos, armar_lista, contar_previos, saltear_previos


@pytest.fixture
def pywhatkit(monkeypatch, tmp_path):
    doble = SimpleNamespace(sendwhatmsg_instantly=MagicMock(), whats=SimpleNamespace())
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
    ventana._en_ventana = lambda f, *args: f(*args)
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
    assert _registro(tmp_path) == [
        ("2", "iniciado"), ("2", "enviado"),
        ("3", "salteado"),
        ("4", "iniciado"), ("4", "enviado"),
    ]
    assert bot.pausas == [1, 7]


def test_despues_de_un_error_tambien_espera(bot, pywhatkit, tmp_path):
    pywhatkit.side_effect = [RuntimeError("fallo"), None]

    bot._ejecutar_bot(_lista("1123456781", "1123456782"), TIEMPOS, "hola")

    assert _registro(tmp_path) == [
        ("2", "iniciado"), ("2", "fallido"), ("3", "iniciado"), ("3", "enviado"),
    ]
    assert bot.pausas == [1, 7]


def test_detener_corta_la_tanda(bot, pywhatkit, tmp_path):
    pywhatkit.side_effect = lambda *_a, **_k: setattr(bot, "stop_requested", True)

    bot._ejecutar_bot(_lista("1123456781", "1123456782"), TIEMPOS, "hola")

    # Se detuvo mientras se mandaba: no se sabe si salio, no puede decir enviado.
    assert _registro(tmp_path) == [("2", "iniciado")]


def test_detener_corta_antes_de_mandar(bot, pywhatkit, tmp_path):
    """Como pywhatkit: espera la carga y recien despues aprieta Enter."""
    enters = []

    def envio_lento(numero, _mensaje, wait_time, **_):
        threading.Timer(0.3, setattr, (bot, "stop_requested", True)).start()
        sys.modules["pywhatkit"].whats.time.sleep(wait_time)
        enters.append(numero)

    pywhatkit.side_effect = envio_lento
    lista = _lista("1123456781", "1123456782")
    antes = time.monotonic()

    bot._ejecutar_bot(lista, TIEMPOS, "hola")

    assert time.monotonic() - antes < 5
    assert enters == []
    assert _registro(tmp_path) == [("2", "iniciado"), ("2", "no enviado")]
    # Al retomar sigue pendiente, sin preguntar.
    assert contar_previos(lista, envios_log.leer_historial("hola").estados) == (0, 0)


def test_al_terminar_se_puede_volver_a_iniciar(bot, pywhatkit):
    bot._ejecutar_bot(_lista("1123456781"), TIEMPOS, "hola")

    assert bot.running is False
    bot.start_btn.configure.assert_called_with(state="normal")


def test_se_frena_tras_cinco_fallos_seguidos(bot, pywhatkit):
    # Uno que sale bien en el medio vuelve la cuenta a cero.
    pywhatkit.side_effect = [RuntimeError("x")] * 4 + [None] + [RuntimeError("x")] * 20

    bot._ejecutar_bot(_lista(*range(1123456701, 1123456721)), TIEMPOS, "hola")

    assert pywhatkit.call_count == 10


def _destinos(pywhatkit):
    return [c.args[0] for c in pywhatkit.call_args_list]


def test_retoma_donde_se_corto(bot, pywhatkit):
    """Lo que se corta es el proceso: el que estaba en curso queda en duda."""
    lista = _lista("1123456781", "1123456782", "1123456783")
    pywhatkit.side_effect = [None, KeyboardInterrupt]
    with pytest.raises(KeyboardInterrupt):
        bot._ejecutar_bot(lista, TIEMPOS, "hola")

    historial = envios_log.leer_historial("hola")
    assert contar_previos(lista, historial.estados) == (1, 1)

    pywhatkit.reset_mock(side_effect=True)
    faltan = saltear_previos(lista, historial.estados, reintentar_dudosos=False)
    bot._ejecutar_bot(faltan, TIEMPOS, "hola", historial.id_envio)
    assert _destinos(pywhatkit) == ["+5491123456783"]

    # La segunda tanda suma a la primera en vez de taparla.
    historial = envios_log.leer_historial("hola")
    assert contar_previos(lista, historial.estados) == (2, 1)


@pytest.mark.parametrize(
    "respuestas, destinos",
    [
        ([True, True], ["+5491123456782", "+5491123456783"]),
        ([True, False], ["+5491123456783"]),
        ([False], ["+5491123456781", "+5491123456782", "+5491123456783"]),
        ([None], None),
        ([True, None], None),
    ],
)
def test_la_ventana_pregunta_como_seguir(bot, pywhatkit, monkeypatch, respuestas, destinos):
    lista = _lista("1123456781", "1123456782", "1123456783")
    pywhatkit.side_effect = [None, RuntimeError("x")]
    bot._ejecutar_bot(lista[:2], TIEMPOS, "hola")
    caja = MagicMock()
    caja.askyesnocancel.side_effect = respuestas
    monkeypatch.setattr(sys.modules["bot_gui"], "messagebox", caja)

    decidido = bot._decidir_previos(lista, "hola")

    if destinos is None:
        assert decidido is None
    else:
        assert [c.numero for c in decidido[0] if c.numero] == destinos


def test_la_consola_retoma(pywhatkit, monkeypatch, tmp_path, capsys):
    from openpyxl import Workbook

    libro = Workbook()
    for fila in (["Tel"], ["1123456781"], ["1123456782"]):
        libro.active.append(fila)
    libro.save(tmp_path / "contactos.xlsx")
    codigo = Path(envio.__file__).with_name("ejecutar_bot.py").read_text(encoding="utf-8")
    codigo = codigo.replace("mensaje_plantilla = MENSAJE_EJEMPLO", 'mensaje_plantilla = "hola"')
    script = tmp_path / "ejecutar_bot.py"
    script.write_text(codigo, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [str(script)])
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr("builtins.input", lambda _t: "n")
    monkeypatch.setattr("version.STATE_DIR", tmp_path)
    monkeypatch.setattr("version.STATE_FILE", tmp_path / "last_version")

    pywhatkit.side_effect = [None, KeyboardInterrupt]
    runpy.run_path(str(script))
    assert "Cortado" in capsys.readouterr().out

    pywhatkit.reset_mock(side_effect=True)
    with pytest.raises(SystemExit):
        runpy.run_path(str(script))
    assert "1 enviados, 1 sin confirmar" in capsys.readouterr().out
    assert _destinos(pywhatkit) == []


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
