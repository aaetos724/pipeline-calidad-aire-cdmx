import logging
import zipfile
from urllib.parse import urljoin

import pandas as pd
from bs4 import BeautifulSoup

from modulos.conexion import descargar, solicitar


URL_ANUAL = (
    "http://datosabiertos.aire.cdmx.gob.mx:8080/opendata/"
    "anuales_horarios_gz/contaminantes_{anio}.csv.gz"
)
URL_FORMULARIO = "https://www.aire.cdmx.gob.mx/estadisticas-consultas/concentraciones/"

CLAVES_FORMULARIO = {
    "O3": "o3", "PM2.5": "pm2", "PM10": "pm10", "NO2": "no2", "CO": "co", "SO2": "so2",
}
UNIDADES_ARCHIVO = {1: "ppb", 2: "µg/m³", 15: "ppm"}
UNIDAD_ESPERADA = {
    "O3": "ppb", "NO2": "ppb", "SO2": "ppb", "CO": "ppm", "PM10": "µg/m³", "PM2.5": "µg/m³",
}
COLUMNAS = ["fecha_local", "estacion", "parametro", "valor", "unidad", "fuente"]


def leer_archivo_anual(ruta, estaciones, contaminantes):
    """Extrae del ZIP anual los registros de las estaciones y contaminantes configurados."""
    with zipfile.ZipFile(ruta) as archivo_zip:
        nombre = archivo_zip.namelist()[0]
        with archivo_zip.open(nombre) as archivo:
            datos = pd.read_csv(archivo, skiprows=9, encoding="latin-1", dtype="string")

    esperadas = {"date", "id_station", "id_parameter", "value", "unit"}
    if not esperadas.issubset(datos.columns):
        raise ValueError(f"El archivo {ruta.name} no tiene las columnas esperadas.")

    datos = datos[
        datos["id_station"].str.strip().isin(estaciones)
        & datos["id_parameter"].str.strip().isin(contaminantes)
    ]
    codigos = pd.to_numeric(datos["unit"], errors="coerce")
    return pd.DataFrame({
        "fecha_local": pd.to_datetime(datos["date"], format="ISO8601", errors="coerce"),
        "estacion": datos["id_station"],
        "parametro": datos["id_parameter"],
        "valor": datos["value"],
        "unidad": codigos.map(UNIDADES_ARCHIVO).astype("string"),
        "fuente": "archivo anual",
    })


def leer_pagina_formulario(respuesta):
    """Extrae de la página de resultados el enlace de descarga y la unidad declarada."""
    sopa = BeautifulSoup(respuesta.content, "html.parser", from_encoding="latin-1")
    boton = sopa.select_one("a#descargar-csv")
    enlace = urljoin(respuesta.url, boton.get("href")) if boton is not None else None
    titulo = sopa.select_one("table.td_tabla_difusion span.textoscentradosblancobold")
    unidad = titulo.get_text().strip().rstrip(".").split()[-1] if titulo is not None else None
    return enlace, unidad


def leer_csv_formulario(ruta, estaciones, contaminante, unidad):
    """Convierte el CSV ancho del formulario a formato largo."""
    ancho = pd.read_csv(ruta, skiprows=1, encoding="latin-1", dtype="string")
    ancho = ancho.loc[:, ~ancho.columns.str.startswith("Unnamed")]
    if not {"Fecha", "Hora"}.issubset(ancho.columns):
        raise ValueError(f"El archivo {ruta.name} no tiene las columnas Fecha y Hora.")

    presentes = [estacion for estacion in estaciones if estacion in ancho.columns]
    largo = ancho.melt(
        id_vars=["Fecha", "Hora"], value_vars=presentes,
        var_name="estacion", value_name="valor",
    )
    fecha = pd.to_datetime(largo["Fecha"], format="%d-%m-%Y", errors="coerce")
    hora = pd.to_timedelta(pd.to_numeric(largo["Hora"], errors="coerce"), unit="h")
    return pd.DataFrame({
        "fecha_local": fecha + hora,
        "estacion": largo["estacion"],
        "parametro": contaminante,
        "valor": largo["valor"],
        "unidad": unidad,
        "fuente": "formulario",
    })


def descargar_formulario(sesion, anio, config, usar_cache):
    """Consulta el formulario mes por mes para cada contaminante."""
    estaciones = [estacion["id"] for estacion in config["estaciones"]]
    partes = []
    for contaminante in config["contaminantes"]:
        clave = CLAVES_FORMULARIO[contaminante]
        for mes in range(1, 13):
            destino = config["rutas"]["crudos"] / f"simat_{anio}_{clave}_{mes:02d}.csv"
            unidad_destino = destino.with_suffix(".unidad")
            if not (usar_cache and destino.exists() and unidad_destino.exists()):
                pagina = solicitar(sesion, URL_FORMULARIO + "respuesta.php", config["red"], {
                    "qtipo": "HORARIOS", "parametro": clave, "anio": anio, "qmes": f"{mes:02d}",
                }, fuente="SIMAT formulario")
                if pagina is None:
                    raise RuntimeError(f"El formulario no respondió para {contaminante} {anio}-{mes:02d}.")
                enlace, unidad = leer_pagina_formulario(pagina)
                if enlace is None:
                    raise RuntimeError(f"No hay enlace de descarga para {contaminante} {anio}-{mes:02d}.")
                unidad_destino.write_text(unidad or "", encoding="utf-8")
                descargar(sesion, enlace, destino, config["red"], usar_cache=False, fuente="SIMAT formulario")
            else:
                descargar(sesion, URL_FORMULARIO + "respuesta.php", destino, config["red"], usar_cache=True, params={
                    "qtipo": "HORARIOS", "parametro": clave, "anio": anio, "qmes": f"{mes:02d}",
                }, fuente="SIMAT formulario")
            unidad = unidad_destino.read_text(encoding="utf-8") or pd.NA
            partes.append(leer_csv_formulario(destino, estaciones, contaminante, unidad))
    return pd.concat(partes, ignore_index=True)


def descargar_contaminantes(sesion, config, usar_cache):
    """Obtiene cada año del archivo anual y, si no existe, del formulario de consulta."""
    estaciones = [estacion["id"] for estacion in config["estaciones"]]
    partes = []
    for anio in range(config["anio_inicio"], config["anio_fin"] + 1):
        destino = config["rutas"]["crudos"] / f"simat_contaminantes_{anio}.zip"
        ruta = descargar(
            sesion, URL_ANUAL.format(anio=anio), destino, config["red"], usar_cache,
            fuente="SIMAT archivo anual",
        )
        if ruta is not None and zipfile.is_zipfile(ruta):
            datos = leer_archivo_anual(ruta, estaciones, config["contaminantes"])
        else:
            logging.info("Año %d sin archivo anual. Se consulta el formulario.", anio)
            datos = descargar_formulario(sesion, anio, config, usar_cache)
        if datos.empty:
            raise RuntimeError(f"El año {anio} no tiene registros de las estaciones y contaminantes configurados.")
        logging.info("Año %d: %d registros (%s).", anio, len(datos), datos["fuente"].iloc[0])
        partes.append(datos)
    return pd.concat(partes, ignore_index=True)[COLUMNAS]
