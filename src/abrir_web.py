#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Abre la versión web (carpeta docs/) con un servidor local.

Al abrir docs/index.html directamente desde el disco, el navegador bloquea parte
del programa. El servidor solo atiende a este ordenador. No instala nada."""
import functools
import sys
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from idioma import L

WEB = Path(__file__).resolve().parent.parent / "docs"
# Siempre el mismo puerto: las tablas se guardan en el navegador por dirección y puerto
PUERTO = 8765


class Manejador(SimpleHTTPRequestHandler):
    # algunos Windows dan a .js y .mjs un tipo que el navegador rechaza
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def log_message(self, *args):
        pass


class Servidor(ThreadingHTTPServer):
    # en Windows, reutilizar la dirección dejaría abrir dos servidores en el mismo puerto
    allow_reuse_address = sys.platform != "win32"


def crear_servidor(puerto: int = PUERTO):
    return Servidor(("127.0.0.1", puerto), functools.partial(Manejador, directory=str(WEB)))


def main():
    if not (WEB / "index.html").is_file():
        sys.exit(L("No encuentro: {}", WEB / "index.html"))
    try:
        servidor = crear_servidor()
    except OSError:
        sys.exit(L("[X] El puerto {} está ocupado. ¿Ya está abierta la web? Cierra esa ventana y prueba otra vez.", PUERTO))
    url = f"http://127.0.0.1:{PUERTO}/"
    with servidor:
        print(L("Web abierta en {}", url))
        print(L("Deja esta ventana abierta mientras la uses. Para salir, pulsa Ctrl+C."))
        webbrowser.open(url)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
