# -*- coding: utf-8 -*-
"""Pruebas del lanzador de la versión web."""
import sys
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import abrir_web  # noqa: E402


class TestAbrirWeb(unittest.TestCase):
    def test_sirve_la_web_solo_en_local(self):
        with abrir_web.crear_servidor(0) as s:      # puerto libre cualquiera
            threading.Thread(target=s.serve_forever, daemon=True).start()
            host, puerto = s.server_address
            self.assertEqual(host, "127.0.0.1")
            for ruta, tipo in [("", "text/html"), ("js/app.js", "text/javascript"),
                               ("vendor/pdf.min.mjs", "text/javascript")]:
                with urlopen(f"http://{host}:{puerto}/{ruta}") as r:
                    self.assertEqual(r.headers.get_content_type(), tipo, ruta)
            s.shutdown()


if __name__ == "__main__":
    unittest.main()
