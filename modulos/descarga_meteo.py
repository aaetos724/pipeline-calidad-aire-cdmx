import json
import logging

import pandas as pd

from modulos.conexion import descargar


URL_API = "https://archive-api.open-meteo.com/v1/archive"
VARIABLES = {
    "temperature_2m": ("temperatura", "°C"),
    "relative_humidity_2m": ("humedad", "%"),
    "precipitation": ("precipitacion", "mm"),
    "wind_speed_10m": ("velocidad_viento", "km/h"),
}


def leer_respuesta(ruta, estacion):
    """Interpreta el JSON de Open-Meteo y comprueba sus unidades."""
    with open(ruta, encoding="utf-8") as archivo:
        respuesta = json.load(archivo)

    if respuesta.get("error"):
        raise RuntimeError(f"Open-Meteo devolvió un error: {respuesta.get('reason')}")
    if "hourly" not in respuesta or "time" not in respuesta["hourly"]:
        raise ValueError(f"La respuesta de {estacion['id']} no contiene datos horarios.")
    if respuesta.get("utc_offset_seconds") != 0:
        raise ValueError("La respuesta de Open-Meteo no está en UTC.")

    unidades = respuesta.get("hourly_units", {})
    for variable, (nombre, unidad) in VARIABLES.items():
        if unidades.get(variable) != unidad:
            raise ValueError(f"Unidad inesperada para {nombre}: {unidades.get(variable)}")

    datos = pd.DataFrame(respuesta["hourly"]).rename(columns={
        "time": "fecha_hora_utc", **{v: nombre for v, (nombre, _) in VARIABLES.items()},
    })
    datos.insert(0, "estacion", estacion["id"])
    celda = {
        "estacion": estacion["id"],
        "latitud_consulta": estacion["latitud"],
        "longitud_consulta": estacion["longitud"],
        "latitud_celda": respuesta.get("latitude"),
        "longitud_celda": respuesta.get("longitude"),
        "elevacion_celda_m": respuesta.get("elevation"),
    }
    return datos, celda


def descargar_meteorologia(sesion, config, usar_cache):
    """Consulta la API histórica de Open-Meteo para cada estación configurada."""
    inicio = config["inicio_utc"].strftime("%Y-%m-%d")
    fin = config["fin_utc"].strftime("%Y-%m-%d")
    partes, celdas = [], []
    for estacion in config["estaciones"]:
        params = {
            "latitude": estacion["latitud"],
            "longitude": estacion["longitud"],
            "start_date": inicio,
            "end_date": fin,
            "hourly": ",".join(VARIABLES),
            "timezone": "GMT",
            "wind_speed_unit": "kmh",
            "temperature_unit": "celsius",
            "precipitation_unit": "mm",
        }
        destino = config["rutas"]["crudos"] / f"open_meteo_{estacion['id']}_{inicio}_{fin}.json"
        ruta = descargar(sesion, URL_API, destino, config["red"], usar_cache, params, fuente="Open-Meteo")
        if ruta is None:
            raise RuntimeError(f"Open-Meteo no devolvió datos para {estacion['id']}.")
        datos, celda = leer_respuesta(ruta, estacion)
        logging.info(
            "Open-Meteo %s: %d registros. Celda %.4f, %.4f, elevación %s m.",
            estacion["id"], len(datos), celda["latitud_celda"],
            celda["longitud_celda"], celda["elevacion_celda_m"],
        )
        partes.append(datos)
        celdas.append(celda)
    return pd.concat(partes, ignore_index=True), pd.DataFrame(celdas)
