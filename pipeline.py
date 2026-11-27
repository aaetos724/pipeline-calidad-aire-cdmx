"""Pipeline de calidad del aire y meteorología de la Ciudad de México.

Uso:
    python pipeline.py
    python pipeline.py --config config.json
    python pipeline.py --sin-cache
"""

import argparse
import logging
import platform
import sys
from datetime import datetime
from importlib.metadata import version
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pandas as pd

from modulos.almacenamiento import guardar_csv, guardar_json, guardar_texto
from modulos.conexion import ahora_utc, consultas, crear_sesion
from modulos.configuracion import cargar_configuracion
from modulos.descarga_meteo import URL_API, VARIABLES, descargar_meteorologia
from modulos.descarga_simat import (
    UNIDAD_ESPERADA, URL_ANUAL, URL_FORMULARIO, descargar_contaminantes,
)
from modulos.integracion import VARIABLES_METEO, crear_malla, integrar_datos
from modulos.normalizacion import (
    CLAVE, NOMBRES_CONTAMINANTES, normalizar_contaminantes,
    normalizar_meteorologia, pivotar_contaminantes,
)
from modulos.validacion import (
    filtrar_periodo, marcar_fuera_de_rango, quitar_duplicados, quitar_fechas_invalidas,
    resumir_disponibilidad, verificar_estaciones, verificar_integracion,
    verificar_tipos, verificar_unidades,
)
from modulos.visualizacion import graficar_dispersion, graficar_serie, interpretar_graficas


CARPETA_PROYECTO = Path(__file__).resolve().parent


def configurar_registro(carpeta_logs):
    """Escribe la bitácora en la terminal y en un archivo que rota por tamaño."""
    archivo = RotatingFileHandler(
        carpeta_logs / "pipeline.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[archivo, logging.StreamHandler()],
        force=True,
    )


DESCRIPCIONES = {
    "o3": "Concentración horaria de ozono",
    "pm25": "Concentración horaria de partículas PM2.5",
    "pm10": "Concentración horaria de partículas PM10",
    "no2": "Concentración horaria de dióxido de nitrógeno",
    "co": "Concentración horaria de monóxido de carbono",
    "so2": "Concentración horaria de dióxido de azufre",
    "temperatura": "Temperatura del aire a 2 m (reanálisis Open-Meteo)",
    "humedad": "Humedad relativa a 2 m (reanálisis Open-Meteo)",
    "precipitacion": "Precipitación horaria (reanálisis Open-Meteo)",
    "velocidad_viento": "Velocidad del viento a 10 m (reanálisis Open-Meteo)",
}

def armar_diccionario(integrado, config):
    """Describe cada columna del CSV final: tipo, unidad y significado de los faltantes."""
    unidades = {NOMBRES_CONTAMINANTES[c]: UNIDAD_ESPERADA[c] for c in config["contaminantes"]}
    unidades.update({nombre: unidad for nombre, unidad in VARIABLES.values()})
    filas = [
        {"columna": "fecha_hora_utc", "tipo": str(integrado["fecha_hora_utc"].dtype), "unidad": "UTC",
         "descripcion": "Marca de tiempo en UTC. En el SIMAT es el final de la hora promediada (hora local + 6 h); en Open-Meteo es la marca horaria de la API en GMT.",
         "valor_faltante": "No hay faltantes: es la malla horaria completa del periodo."},
        {"columna": "estacion", "tipo": "texto", "unidad": "",
         "descripcion": "Clave de la estación del SIMAT.", "valor_faltante": "No hay faltantes."},
    ]
    for columna in [c for c in integrado.columns if c in unidades]:
        origen = "SIMAT" if columna in unidades and columna not in {v[0] for v in VARIABLES.values()} else "Open-Meteo"
        filas.append({
            "columna": columna, "tipo": "decimal", "unidad": unidades[columna],
            "descripcion": DESCRIPCIONES[columna],
            "valor_faltante": f"Celda vacía: hora sin dato válido de {origen} o valor fuera de rango. No es cero.",
        })
    return pd.DataFrame(filas)


def procesar_contaminantes(crudos, config, estaciones):
    """Normaliza y valida los registros del SIMAT."""
    recibidos = len(crudos)
    largo = normalizar_contaminantes(crudos, config["desfase_utc_simat"])
    verificar_unidades(largo)
    verificar_estaciones(largo, estaciones, "SIMAT")
    largo, sin_fecha = quitar_fechas_invalidas(largo)
    largo, fuera = filtrar_periodo(largo, config["inicio_utc"], config["fin_utc"])
    largo, copias = quitar_duplicados(largo, [*CLAVE, "variable"], ["valor"])
    if recibidos != sin_fecha + fuera + copias + len(largo):
        raise RuntimeError("Los conteos de contaminantes no coinciden con el total recibido.")

    ancho = pivotar_contaminantes(largo, config["contaminantes"])
    ancho, fuera_rango = marcar_fuera_de_rango(ancho, config["rangos_validos"])
    logging.info(
        "SIMAT: recibidos %d | sin fecha %d | fuera del periodo %d | copias exactas %d | "
        "procesados %d | horas con registro %d", recibidos, sin_fecha, fuera, copias, len(largo), len(ancho),
    )
    conteos = {
        "recibidos": recibidos, "sin_fecha": sin_fecha, "fuera_periodo": fuera,
        "copias_exactas": copias, "procesados": len(largo), "horas_con_registro": len(ancho),
        "fuera_de_rango": fuera_rango,
    }
    return ancho, conteos


def procesar_meteorologia(crudos, config, estaciones):
    """Normaliza y valida los registros de Open-Meteo."""
    recibidos = len(crudos)
    datos = normalizar_meteorologia(crudos)
    verificar_estaciones(datos, estaciones, "Open-Meteo")
    datos, sin_fecha = quitar_fechas_invalidas(datos)
    datos, fuera = filtrar_periodo(datos, config["inicio_utc"], config["fin_utc"])
    datos, copias = quitar_duplicados(datos, CLAVE, VARIABLES_METEO)
    if recibidos != sin_fecha + fuera + copias + len(datos):
        raise RuntimeError("Los conteos meteorológicos no coinciden con el total recibido.")

    datos, fuera_rango = marcar_fuera_de_rango(datos, config["rangos_validos"])
    logging.info(
        "Open-Meteo: recibidos %d | sin fecha %d | fuera del periodo %d | copias exactas %d | procesados %d",
        recibidos, sin_fecha, fuera, copias, len(datos),
    )
    conteos = {
        "recibidos": recibidos, "sin_fecha": sin_fecha, "fuera_periodo": fuera,
        "copias_exactas": copias, "procesados": len(datos), "fuera_de_rango": fuera_rango,
    }
    return datos, conteos


def escribir_resumen(config, conteos_simat, conteos_meteo, horas, faltan, celdas, disponibilidad, ruta):
    """Redacta el resumen de validación que se consulta al terminar."""
    lineas = [
        "Resumen de validación del pipeline",
        f"Ejecución: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Periodo UTC: {config['inicio_utc']:%Y-%m-%d %H:%M} a {config['fin_utc']:%Y-%m-%d %H:%M}",
        f"Estaciones: {', '.join(e['id'] for e in config['estaciones'])}",
        f"Contaminantes: {', '.join(config['contaminantes'])}",
        f"Horas esperadas por estación: {horas}",
        "",
        "Contaminantes (SIMAT)",
    ]
    for clave, valor in conteos_simat.items():
        lineas.append(f"  {clave}: {valor}")
    lineas += ["", "Meteorología (Open-Meteo)"]
    for clave, valor in conteos_meteo.items():
        lineas.append(f"  {clave}: {valor}")
    lineas += [
        "",
        "Integración",
        f"  Horas sin registro del SIMAT: {faltan['simat']}",
        f"  Horas sin registro de Open-Meteo: {faltan['meteo']}",
        f"  Filas guardadas: {faltan['guardadas']}",
        "  Una fila por estación y hora, sin duplicados y en orden cronológico: correcto",
        "",
        "Celdas de Open-Meteo",
        celdas.to_string(index=False),
        "",
        "Disponibilidad por estación y variable",
        disponibilidad.to_string(index=False),
    ]
    guardar_texto(lineas, ruta)


def armar_metadatos(config, inicio_ejecucion, celdas, archivos):
    """Reúne la procedencia, la consulta, las unidades y el tratamiento de los datos."""
    unidades = {NOMBRES_CONTAMINANTES[c]: UNIDAD_ESPERADA[c] for c in config["contaminantes"]}
    unidades.update({nombre: unidad for nombre, unidad in VARIABLES.values()})
    return {
        "dataset": "Calidad del aire y meteorología horaria de la Ciudad de México",
        "inicio_ejecucion_utc": inicio_ejecucion,
        "fin_ejecucion_utc": ahora_utc(),
        "comando": " ".join(["python", *sys.argv]),
        "entorno": {
            "python": platform.python_version(),
            "pandas": version("pandas"),
            "requests": version("requests"),
            "beautifulsoup4": version("beautifulsoup4"),
        },
        "periodo": {
            "anio_inicio": config["anio_inicio"],
            "anio_fin": config["anio_fin"],
            "inicio_utc": config["inicio_utc"].isoformat(),
            "fin_utc": config["fin_utc"].isoformat(),
            "desfase_utc_simat_horas": config["desfase_utc_simat"],
        },
        "estaciones": config["estaciones"],
        "celdas_open_meteo": celdas.to_dict(orient="records"),
        "fuentes": [
            {
                "nombre": "SIMAT, archivos anuales de datos abiertos",
                "url": URL_ANUAL,
                "tecnica": "Descarga automatizada de archivos por HTTP",
                "formato": "ZIP con CSV en formato largo",
            },
            {
                "nombre": "SIMAT, formulario de consulta de concentraciones",
                "url": URL_FORMULARIO + "respuesta.php",
                "tecnica": "Solicitud HTTP al formulario y extracción del enlace con Beautiful Soup",
                "formato": "CSV en formato ancho, un archivo por contaminante y mes",
            },
            {
                "nombre": "Open-Meteo Historical Weather API",
                "url": URL_API,
                "tecnica": "Consulta a API REST",
                "formato": "JSON",
            },
        ],
        "unidades": unidades,
        "tratamiento": [
            "La hora del SIMAT es la hora estándar del centro y marca el final de la hora promediada; se convierte a UTC.",
            "La hora 24 del formulario se interpreta como las 00:00 del día siguiente.",
            "Los valores nr y las celdas vacías se tratan como faltantes.",
            "Los valores fuera de los rangos válidos se reemplazan por faltante.",
            "Las copias exactas se eliminan y las claves con valores distintos detienen la ejecución.",
            "Las horas sin registro se conservan como filas con valores faltantes.",
        ],
        "rangos_validos": config["rangos_validos"],
        "archivos_generados": archivos,
        "consultas": consultas,
    }


def ejecutar_pipeline(config, usar_cache):
    """Orquesta las etapas y registra los conteos de la ejecución."""
    inicio_ejecucion = ahora_utc()
    consultas.clear()
    estaciones = [estacion["id"] for estacion in config["estaciones"]]
    nombres = {estacion["id"]: estacion["nombre"] for estacion in config["estaciones"]}
    procesados = config["rutas"]["procesados"]
    logging.info(
        "Inicio. Estaciones: %s. Contaminantes: %s. Años: %d a %d. Caché: %s.",
        ", ".join(estaciones), ", ".join(config["contaminantes"]),
        config["anio_inicio"], config["anio_fin"], "sí" if usar_cache else "no",
    )

    sesion = crear_sesion()
    crudos_simat = descargar_contaminantes(sesion, config, usar_cache)
    crudos_meteo, celdas = descargar_meteorologia(sesion, config, usar_cache)

    contaminantes, conteos_simat = procesar_contaminantes(crudos_simat, config, estaciones)
    meteorologia, conteos_meteo = procesar_meteorologia(crudos_meteo, config, estaciones)

    columnas = [NOMBRES_CONTAMINANTES[c] for c in config["contaminantes"]]
    verificar_tipos(contaminantes, columnas)
    verificar_tipos(meteorologia, VARIABLES_METEO)
    guardar_csv(contaminantes, procesados / "contaminantes_simat.csv")
    guardar_csv(meteorologia, procesados / "meteorologia_open_meteo.csv")
    guardar_csv(celdas, procesados / "celdas_open_meteo.csv")

    malla = crear_malla(estaciones, config["inicio_utc"], config["fin_utc"])
    integrado, sin_simat, sin_meteo = integrar_datos(malla, contaminantes, meteorologia, columnas)
    horas = verificar_integracion(integrado, estaciones, config["inicio_utc"], config["fin_utc"])
    verificar_tipos(integrado, [*columnas, *VARIABLES_METEO])
    if sin_simat or sin_meteo:
        logging.warning("Horas sin registro. SIMAT: %d | Open-Meteo: %d", sin_simat, sin_meteo)

    disponibilidad = resumir_disponibilidad(integrado, [*columnas, *VARIABLES_METEO])
    for fila in disponibilidad.itertuples():
        nivel = logging.WARNING if fila.disponibilidad_pct < 75 else logging.INFO
        logging.log(nivel, "Disponibilidad %s %s: %.2f %%", fila.estacion, fila.variable, fila.disponibilidad_pct)

    salida = procesados / "calidad_aire_meteorologia_cdmx.csv"
    guardar_csv(integrado, salida)
    guardar_csv(disponibilidad, procesados / "disponibilidad.csv")
    guardar_csv(armar_diccionario(integrado, config), procesados / "diccionario_datos.csv")
    faltan = {"simat": sin_simat, "meteo": sin_meteo, "guardadas": len(integrado)}
    escribir_resumen(
        config, conteos_simat, conteos_meteo, horas, faltan, celdas, disponibilidad,
        procesados / "resumen_validacion.txt",
    )

    graficas = config["rutas"]["graficas"]
    graficar_serie(integrado, config["graficas"]["serie"], nombres, graficas / "serie_temporal.png")
    graficar_dispersion(integrado, config["graficas"]["dispersion"], nombres, graficas / "dispersion.png")
    interpretar_graficas(integrado, config["graficas"], nombres, graficas / "interpretacion_graficas.txt")

    archivos = {
        "calidad_aire_meteorologia_cdmx.csv": len(integrado),
        "contaminantes_simat.csv": len(contaminantes),
        "meteorologia_open_meteo.csv": len(meteorologia),
        "disponibilidad.csv": len(disponibilidad),
        "diccionario_datos.csv": len(columnas) + len(VARIABLES_METEO) + 2,
    }
    metadatos = armar_metadatos(config, inicio_ejecucion, celdas, archivos)
    guardar_json(metadatos, procesados / "metadatos_adquisicion.json")
    logging.info("Metadatos guardados: %d consultas registradas.", len(consultas))

    logging.info("Filas guardadas: %d. Archivo: %s", len(integrado), salida)
    logging.info("Ejecución completada.")


def main():
    parser = argparse.ArgumentParser(description="Pipeline de calidad del aire y meteorología de la CDMX.")
    parser.add_argument(
        "--config", type=Path, default=CARPETA_PROYECTO / "config.json",
        help="Ruta del archivo de configuración.",
    )
    parser.add_argument(
        "--sin-cache", action="store_true",
        help="Vuelve a descargar todos los archivos aunque ya existan.",
    )
    args = parser.parse_args()

    try:
        config = cargar_configuracion(args.config)
    except (ValueError, OSError) as error:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        logging.error("Configuración inválida. %s", error)
        return 1

    configurar_registro(config["rutas"]["logs"])
    try:
        ejecutar_pipeline(config, usar_cache=not args.sin_cache)
    except (ValueError, TypeError, OSError, RuntimeError) as error:
        logging.error("Ejecución fallida. %s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

