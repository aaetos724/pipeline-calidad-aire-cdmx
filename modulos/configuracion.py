import json
from pathlib import Path

import pandas as pd


CLAVES_REQUERIDAS = [
    "estaciones", "contaminantes", "anio_inicio", "anio_fin",
    "desfase_utc_simat", "rangos_validos", "carpetas", "red", "graficas",
]


def cargar_configuracion(ruta):
    """Lee el archivo de configuración y prepara las rutas de trabajo."""
    ruta = Path(ruta).resolve()
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el archivo de configuración: {ruta}")

    with open(ruta, encoding="utf-8") as archivo:
        config = json.load(archivo)

    faltantes = [clave for clave in CLAVES_REQUERIDAS if clave not in config]
    if faltantes:
        raise ValueError(f"Faltan claves en la configuración: {', '.join(faltantes)}")
    if config["anio_inicio"] > config["anio_fin"]:
        raise ValueError("El año de inicio es posterior al año final.")
    if len(config["contaminantes"]) < 2:
        raise ValueError("Se requieren al menos dos contaminantes.")

    base = ruta.parent
    config["rutas"] = {}
    for nombre, carpeta in config["carpetas"].items():
        destino = base / carpeta
        destino.mkdir(parents=True, exist_ok=True)
        config["rutas"][nombre] = destino

    inicio_local = pd.Timestamp(f"{config['anio_inicio']}-01-01 01:00")
    fin_local = pd.Timestamp(f"{config['anio_fin'] + 1}-01-01 00:00")
    desfase = pd.Timedelta(hours=config["desfase_utc_simat"])
    config["inicio_utc"] = (inicio_local - desfase).tz_localize("UTC")
    config["fin_utc"] = (fin_local - desfase).tz_localize("UTC")
    return config
