import logging
import time
from datetime import datetime, timezone

import requests


ENCABEZADOS = {"User-Agent": "Proyecto escolar Recoleccion de datos UAT"}
ESPERA_MAXIMA_429 = 300

consultas = []


def ahora_utc():
    """Devuelve la fecha y hora actual en UTC con formato ISO."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def crear_sesion():
    """Crea una sesión HTTP con encabezados de identificación."""
    sesion = requests.Session()
    sesion.headers.update(ENCABEZADOS)
    return sesion


def registrar_consulta(fuente, url, estado, archivo=None, tamanio=None, origen="en línea", fecha=None):
    """Guarda los datos de una consulta para el archivo de metadatos."""
    consultas.append({
        "fuente": fuente,
        "url": url,
        "estado_http": estado,
        "archivo": archivo,
        "bytes": tamanio,
        "origen": origen,
        "fecha_descarga_utc": fecha or ahora_utc(),
    })


def espera_429(respuesta, intento, red):
    """Calcula la espera ante un 429 usando Retry-After cuando el servidor lo envía."""
    valor = respuesta.headers.get("Retry-After", "")
    if valor.isdigit():
        return min(int(valor), ESPERA_MAXIMA_429)
    return red["espera_segundos"] * intento


def solicitar(sesion, url, red, params=None, fuente=""):
    """Hace una solicitud GET con reintentos y devuelve None si el recurso no existe."""
    for intento in range(1, red["reintentos"] + 1):
        try:
            respuesta = sesion.get(
                url, params=params,
                timeout=(red["timeout_conexion"], red["timeout_lectura"]),
            )
            if respuesta.status_code == 404:
                logging.warning("Recurso no disponible (404): %s", respuesta.url)
                registrar_consulta(fuente, respuesta.url, 404)
                return None
            if respuesta.status_code == 429:
                espera = espera_429(respuesta, intento, red)
                logging.warning(
                    "Demasiadas solicitudes (429) en %s. Intento %d de %d. Nuevo intento en %d s.",
                    url, intento, red["reintentos"], espera,
                )
                time.sleep(espera)
                continue
            respuesta.raise_for_status()
            if not respuesta.content:
                raise requests.RequestException("La respuesta llegó vacía.")
            logging.info("Respuesta %d de %s", respuesta.status_code, respuesta.url)
            time.sleep(red["pausa_entre_solicitudes"])
            return respuesta
        except requests.RequestException as error:
            espera = red["espera_segundos"] * intento
            logging.warning(
                "Intento %d de %d fallido para %s. %s. Nuevo intento en %d s.",
                intento, red["reintentos"], url, error, espera,
            )
            time.sleep(espera)
    raise RuntimeError(f"No se pudo obtener {url} después de {red['reintentos']} intentos.")


def descargar(sesion, url, destino, red, usar_cache, params=None, fuente=""):
    """Guarda la respuesta en disco y reutiliza el archivo si ya existe."""
    if usar_cache and destino.exists() and destino.stat().st_size > 0:
        logging.info("Se reutiliza el archivo en caché: %s", destino.name)
        consulta = requests.Request("GET", url, params=params).prepare().url
        fecha = datetime.fromtimestamp(destino.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        registrar_consulta(fuente, consulta, None, destino.name, destino.stat().st_size, "caché", fecha)
        return destino
    respuesta = solicitar(sesion, url, red, params, fuente)
    if respuesta is None:
        return None
    temporal = destino.with_suffix(destino.suffix + ".tmp")
    temporal.write_bytes(respuesta.content)
    temporal.replace(destino)
    logging.info("Archivo descargado: %s (%d bytes)", destino.name, len(respuesta.content))
    registrar_consulta(fuente, respuesta.url, respuesta.status_code, destino.name, len(respuesta.content))
    return destino
