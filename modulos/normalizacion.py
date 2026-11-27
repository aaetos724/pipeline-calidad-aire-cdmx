import pandas as pd


NOMBRES_CONTAMINANTES = {
    "O3": "o3", "PM2.5": "pm25", "PM10": "pm10", "NO2": "no2", "CO": "co", "SO2": "so2",
}
CLAVE = ["estacion", "fecha_hora_utc"]


def normalizar_id(identificadores):
    """Elimina espacios externos, convierte a mayúsculas y marca vacíos."""
    return identificadores.astype("string").str.strip().str.upper().replace("", pd.NA)


def a_utc(fechas):
    """Unifica la resolución de las fechas en UTC."""
    return fechas.astype("datetime64[ns, UTC]")


def normalizar_contaminantes(datos, desfase_horas):
    """Unifica identificadores, tipos y fechas de los registros del SIMAT."""
    datos = datos.copy()
    datos["estacion"] = normalizar_id(datos["estacion"])
    datos["parametro"] = normalizar_id(datos["parametro"])
    datos["valor"] = pd.to_numeric(datos["valor"], errors="coerce").astype("Float64")
    desfase = pd.Timedelta(hours=desfase_horas)
    datos["fecha_hora_utc"] = a_utc((datos["fecha_local"] - desfase).dt.tz_localize("UTC"))
    datos["variable"] = datos["parametro"].map(NOMBRES_CONTAMINANTES).astype("string")
    return datos[["estacion", "fecha_hora_utc", "parametro", "variable", "valor", "unidad", "fuente"]]


def pivotar_contaminantes(largo, contaminantes):
    """Convierte los registros a una columna por contaminante."""
    ancho = largo.pivot(index=CLAVE, columns="variable", values="valor").reset_index()
    ancho.columns.name = None
    columnas = [NOMBRES_CONTAMINANTES[c] for c in contaminantes]
    for columna in columnas:
        if columna not in ancho.columns:
            ancho[columna] = pd.NA
    ancho[columnas] = ancho[columnas].astype("Float64")
    return ancho[[*CLAVE, *columnas]]


def normalizar_meteorologia(datos):
    """Unifica identificadores, tipos y fechas de los registros de Open-Meteo."""
    datos = datos.copy()
    datos["estacion"] = normalizar_id(datos["estacion"])
    datos["fecha_hora_utc"] = a_utc(pd.to_datetime(datos["fecha_hora_utc"], errors="coerce", utc=True))
    for columna in ["temperatura", "humedad", "precipitacion", "velocidad_viento"]:
        datos[columna] = pd.to_numeric(datos[columna], errors="coerce").astype("Float64")
    return datos
