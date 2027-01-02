# -*- coding: utf-8 -*-
"""
Lectura de imágenes con RapidOCR, en este ordenador: texto, posición de cada letra
y sentido de las líneas. Lo usa anonimizar_aules.py.
"""
import logging
import math

_MOTOR_OCR = None
OCR_INI, OCR_FIN = "\u2063OCR\u2063", "\u2063/OCR\u2063"   # marcas invisibles para el anonimizador


def motor_ocr():
    """Carga RapidOCR la primera vez que hace falta. None si no está disponible."""
    global _MOTOR_OCR
    if _MOTOR_OCR is None:
        try:
            from rapidocr import RapidOCR
            logging.getLogger("RapidOCR").setLevel(logging.CRITICAL)
            _MOTOR_OCR = RapidOCR(params={"Global.log_level": "critical"})
        except Exception:  # noqa: BLE001
            _MOTOR_OCR = False
    return _MOTOR_OCR or None


# Sentidos de lectura: cuartos de vuelta (antihorarios) que hay que girar la imagen para
# enderezar el texto. 0 = derecho, 2 = del revés
def sentido(letras):
    """Sentido de una línea según la posición de la primera letra y de la última."""
    if len(letras) < 2:
        return None
    (x0, y0), (x1, y1) = [[sum(v) / len(v) for v in zip(*caja)] for caja in (letras[0][2], letras[-1][2])]
    return round(math.atan2(y1 - y0, x1 - x0) / (math.pi / 2)) % 4


def girar(puntos, cuartos: int, ancho: int, alto: int):
    """Dónde quedan los puntos de una imagen de ancho x alto al girarla."""
    for _ in range(cuartos):
        puntos, ancho, alto = [(y, ancho - x) for x, y in puntos], alto, ancho
    return puntos


def mayoritario(lineas):
    """(sentido de la mayoría de las líneas, ¿está claro?). Desempata la confianza."""
    votos = {}
    for _, lecturas in lineas:
        _, conf, letras = lecturas[0]
        s = sentido(letras)
        if s is not None:
            n, suma = votos.get(s, (0, 0))
            votos[s] = (n + 1, suma + conf)
    if not votos:
        return 0, True
    gana = max(votos, key=votos.get)
    total = sum(n for n, _ in votos.values())
    return gana, total > 1 and votos[gana][0] * 2 > total


def releer(motor, im, caja, cuartos: int):
    """Lee otra vez una sola línea, en el sentido indicado. None si no hay texto."""
    import numpy as np
    alto, ancho = im.shape[:2]
    girada = np.rot90(im, cuartos)
    xs, ys = zip(*girar(caja, cuartos, ancho, alto))
    x0, y0, x1, y1 = max(int(min(xs)), 0), max(int(min(ys)), 0), int(max(xs)) + 1, int(max(ys)) + 1
    recorte = np.ascontiguousarray(girada[y0:y1, x0:x1])
    r = motor(recorte, use_det=False, use_cls=False, text_score=0.0, return_word_box=True, return_single_char_box=True)
    motor.update_params(use_det=True, use_cls=True)      # RapidOCR recuerda los de la última llamada
    if not r.txts or not r.txts[0].strip():
        return None
    texto, conf, letras = r.txts[0], r.scores[0], []
    if x1 - x0 > y1 - y0:
        esquinas = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=np.float32)
        letras = [(c, p, girar(pts, -cuartos % 4, girada.shape[1], girada.shape[0]))
                  for c, p, pts in motor.calc_word_boxes([recorte], [esquinas], r)[0]]
    return texto, conf, letras


def leer_imagen(motor, datos, enderezada: bool = False):
    """Lee una imagen (bytes). Devuelve (imagen BGR, líneas); cada línea es
    (caja, lecturas) y cada lectura (texto, confianza, letras), la mejor primero.

    RapidOCR decide línea a línea si el texto está del revés, y a veces se equivoca.
    Aquí manda el sentido de la mayoría: solo las líneas que no lo siguen (o todas, si
    no está claro) se leen también en el otro sentido. No se vuelve a buscar el texto
    en la imagen, que es lo lento.
    Si la imagen entera está girada, se endereza y se lee otra vez: RapidOCR trocea el
    texto vertical y se deja partes."""
    import numpy as np
    im = motor.load_img(datos)
    try:
        r = motor(im, text_score=0.0, return_word_box=True, return_single_char_box=True)
    except IndexError:                         # RapidOCR falla si no sitúa las letras de alguna línea
        r = motor(im, text_score=0.0, return_word_box=False)
    if not r.txts:
        return im, []
    letras = r.word_results if len(r.word_results or ()) == len(r.txts) and motor.return_word_box else [()] * len(r.txts)
    lineas = [(caja.tolist(), [(t, conf, ls)]) for caja, t, conf, ls in zip(r.boxes, r.txts, r.scores, letras)]

    gana, claro = mayoritario(lineas)
    if enderezada or not (gana and claro):
        for caja, lecturas in lineas:
            s = sentido(lecturas[0][2])
            if (s == gana and claro) or (s is None and gana == 0):
                continue
            otra = releer(motor, im, caja, gana if s != gana else (s + 2) % 4)
            if otra:
                lecturas.append(otra)
                lecturas.sort(key=lambda l: -l[1])
        gana, _ = mayoritario(lineas)
    if gana and not enderezada:
        return leer_imagen(motor, np.ascontiguousarray(np.rot90(im, gana)), True)
    return im, lineas
