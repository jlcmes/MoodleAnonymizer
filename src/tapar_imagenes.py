# -*- coding: utf-8 -*-
"""
--tapar-imagenes: copias de las imágenes leídas con los datos personales y las caras tapados.
Lo usa anonimizar_aules.py.
"""
import difflib
import io
import re
import shutil
from pathlib import Path

from deteccion_facial import buscar_caras
from idioma import L, traducir_etiquetas
from ocr import OCR_FIN, OCR_INI, sentido


class Leido(str):
    """Texto de una imagen, con el enlace a su copia tapada."""
    enlace = ""


class Tapado:
    """--tapar-imagenes: guarda cada imagen leída con un rectángulo blanco y el código
    encima de lo que el anonimizador sustituiría en su texto, y uno gris sobre las caras."""

    def __init__(self, anon, salida: Path, margen: int):
        self.anon, self.margen = anon, margen / 100
        self.carpeta = salida / L("imagenes")
        self.codigo, self.n, self.total = "", 0, 0
        self.copias = {}                  # huella -> última copia de esa imagen

    def alumno(self, codigo: str):
        self.codigo, self.n = codigo, 0

    def _siguiente(self, ext: str) -> Path:
        self.carpeta.mkdir(exist_ok=True)
        self.n += 1
        self.total += 1
        return self.carpeta / f"{self.codigo}-img-{self.n:03d}{ext}"

    def guardar(self, huella: bytes, datos: bytes, im, lineas):
        """Tapa la imagen ya leída. Si algo falla, no se copia."""
        try:
            ext, copia = self._tapar(datos, im, lineas)
            self.copias[huella] = ruta = self._siguiente(ext)
            ruta.write_bytes(copia)
        except Exception:  # noqa: BLE001
            self.copias.pop(huella, None)

    def enlazar(self, texto: str, huella: bytes) -> str:
        """El texto de la imagen, con el enlace a su copia si la hay. Las imágenes
        idénticas de un alumno comparten copia; otro alumno tiene la suya."""
        ruta = self.copias.get(huella)
        if ruta and not ruta.name.startswith(f"{self.codigo}-"):
            self.copias[huella] = ruta = Path(shutil.copy(ruta, self._siguiente(ruta.suffix)))
        leido = Leido(texto)
        if ruta:
            leido.enlace = f"\n![]({self.carpeta.name}/{ruta.name})\n"
        return leido

    def _tapar(self, datos: bytes, im, lineas):
        """(extensión, imagen tapada). Se dibuja sobre lo que ha leído el OCR: ya va
        enderezado y sin metadatos (autor, GPS) ni transparencias."""
        from PIL import Image, ImageDraw, ImageFont
        formato = Image.open(io.BytesIO(datos)).format
        if formato == "MPO":                             # fotos de algunos móviles
            formato = "JPEG"
        elif formato not in ("JPEG", "GIF", "BMP", "TIFF", "WEBP"):
            formato = "PNG"
        caras = buscar_caras(im)
        im = Image.fromarray(im[:, :, ::-1])
        dibujo = ImageDraw.Draw(im)
        for cara in caras:
            dibujo.rectangle(cara, fill=(128, 128, 128))
        for caja, lecturas in lineas:
            for texto, _, letras in lecturas:
                for ini, fin, rotulo in self._sensibles(texto):
                    x0, y0, x1, y1 = self._caja(texto, ini, fin, caja, letras)
                    m = min(x1 - x0, y1 - y0) * self.margen
                    dibujo.rectangle((x0 - m, y0 - m, x1 + m, y1 + m), fill="white")
                    tam = max(int((y1 - y0) * 0.7), 6)
                    largo = dibujo.textlength(rotulo, font=ImageFont.load_default(tam))
                    if largo > x1 - x0:                  # que el código quepa
                        tam = max(int(tam * (x1 - x0) / largo), 6)
                    dibujo.text(((x0 + x1) / 2, (y0 + y1) / 2), rotulo, fill="black",
                                font=ImageFont.load_default(tam), anchor="mm")
        salida = io.BytesIO()
        im.save(salida, format=formato)
        return "." + {"JPEG": "jpg"}.get(formato, formato.lower()), salida.getvalue()

    def _sensibles(self, linea: str):
        """Trozos de la línea que el anonimizador cambia: [(inicio, fin, rótulo)]"""
        limpio = self.anon(OCR_INI + linea + OCR_FIN)[0]
        rotulos = []

        def marca(m):                       # un carácter que no puede estar en el original
            rotulos.append(traducir_etiquetas(m.group(0))[1:-1])
            return chr(0xE000 + len(rotulos) - 1)
        limpio = re.sub(r"\[(?:A\d{3}|ALUMNO|EMAIL|DNI|TELEFONO|NIA)\]", marca, limpio)
        cambios = difflib.SequenceMatcher(None, linea, limpio, autojunk=False).get_opcodes()
        return [(i1, i2, next((rotulos[ord(c) - 0xE000] for c in limpio[j1:j2]
                               if "\ue000" <= c <= "\uf8ff"), ""))
                for op, i1, i2, j1, j2 in cambios if op != "equal" and i2 > i1]

    @staticmethod
    def _caja(linea: str, ini: int, fin: int, caja_linea, letras):
        """Rectángulo de linea[ini:fin]. Si las posiciones de las letras no cuadran
        con el texto, la línea entera."""
        xs, ys = zip(*caja_linea)
        if [c for c, _, _ in letras] == [c for c in linea if not c.isspace()]:
            antes = sum(not c.isspace() for c in linea[:ini])
            dentro = sum(not c.isspace() for c in linea[ini:fin])
            puntos = [p for _, _, caja in letras[antes:antes + dentro] for p in caja]
            if puntos and sentido(letras) in (1, 3):     # línea vertical en una imagen derecha
                ys = [y for _, y in puntos]
            elif puntos:
                xs = [x for x, _ in puntos]
        return float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))
