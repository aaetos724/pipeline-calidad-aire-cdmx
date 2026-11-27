"""Parte 1: compara la disponibilidad de varias estaciones del SIMAT.

Descarga los registros horarios de las estaciones candidatas con los mismos módulos del
pipeline, calcula el porcentaje de horas válidas por estación y contaminante (total y por
año) y guarda la tabla comparativa. No es necesario ejecutarlo para obtener el dataset
final; sirve para justificar la elección de estaciones.

Uso:
    python seleccion_estaciones.py
    python seleccion_estaciones.py --estaciones MER CCA PED TLA UAX
    python seleccion_estaciones.py --contaminantes O3 PM2.5 NO2 CO
"""

import argparse
import logging
from pathlib import Path

import pandas as pd

from modulos.almacenamiento import guardar_csv, guardar_texto
from modulos.conexion import crear_sesion
from modulos.configuracion import cargar_configuracion
from modulos.descarga_simat import CLAVES_FORMULARIO, descargar_contaminantes
from modulos.integracion import crear_malla
from modulos.normalizacion import (
    CLAVE, NOMBRES_CONTAMINANTES, normalizar_contaminantes, pivotar_contaminantes,
)
from modulos.validacion import filtrar_periodo, marcar_fuera_de_rango, quitar_fechas_invalidas


CARPETA_PROYECTO = Path(__file__).resolve().parent
ESTACIONES_CANDIDATAS = ["MER", "CCA", "PED", "TLA", "UAX"]
UMBRAL_PCT = 75


def mayor_hueco(validos):
    """Devuelve la mayor cantidad de horas consecutivas sin dato válido."""
    faltante = ~validos
    if not faltante.any():
        return 0
    grupos = (faltante != faltante.shift()).cumsum()
    return int(faltante.groupby(grupos).sum().max())


def calcular_tabla(integrado, variables, desfase_horas):
    """Calcula disponibilidad total, por año local y mayor hueco por estación y contaminante."""
    filas = []
    for estacion, grupo in integrado.groupby("estacion"):
        grupo = grupo.sort_values("fecha_hora_utc")
        # Año local del inicio de la hora: la hora 00:00 del 1 de enero cierra el año anterior.
        anios = (grupo["fecha_hora_utc"] + pd.Timedelta(hours=desfase_horas - 1)).dt.year
        for variable in variables:
            validos = grupo[variable].notna()
            fila = {
                "estacion": estacion,
                "contaminante": variable,
                "horas_esperadas": len(grupo),
                "horas_validas": int(validos.sum()),
                "disponibilidad_pct": round(100 * validos.mean(), 2),
            }
            for anio, parte in validos.groupby(anios):
                fila[f"pct_{anio}"] = round(100 * parte.mean(), 2)
            fila["mayor_hueco_horas"] = mayor_hueco(validos.reset_index(drop=True))
            fila["cumple_umbral"] = bool(fila["disponibilidad_pct"] >= UMBRAL_PCT)
            filas.append(fila)
    return pd.DataFrame(filas)


def resumir(tabla):
    """Cuenta por estación cuántos contaminantes superan el umbral de cobertura."""
    resumen = tabla.groupby("estacion").agg(
        contaminantes_con_datos=("horas_validas", lambda s: int((s > 0).sum())),
        contaminantes_sobre_umbral=("cumple_umbral", "sum"),
        disponibilidad_media_pct=("disponibilidad_pct", "mean"),
    ).round(2).reset_index()
    resumen["contaminantes_sobre_umbral"] = resumen["contaminantes_sobre_umbral"].astype(int)
    return resumen.sort_values(
        ["contaminantes_sobre_umbral", "disponibilidad_media_pct"], ascending=False,
    )


def main():
    parser = argparse.ArgumentParser(description="Compara la disponibilidad de estaciones del SIMAT.")
    parser.add_argument("--config", type=Path, default=CARPETA_PROYECTO / "config.json",
                        help="Archivo de configuración (se usan el periodo, la red y las carpetas).")
    parser.add_argument("--estaciones", nargs="+", default=ESTACIONES_CANDIDATAS,
                        help="Claves de las estaciones candidatas (mínimo tres).")
    parser.add_argument("--contaminantes", nargs="+", default=list(CLAVES_FORMULARIO),
                        help="Contaminantes por revisar. Por defecto, todos los del SIMAT.")
    parser.add_argument("--sin-cache", action="store_true", help="Vuelve a descargar los archivos.")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if len(args.estaciones) < 3:
        logging.error("Se requieren al menos tres estaciones.")
        return 1
    try:
        config = cargar_configuracion(args.config)
        config["estaciones"] = [{"id": e.strip().upper()} for e in args.estaciones]
        config["contaminantes"] = args.contaminantes
        estaciones = [e["id"] for e in config["estaciones"]]

        crudos = descargar_contaminantes(crear_sesion(), config, usar_cache=not args.sin_cache)
        largo = normalizar_contaminantes(crudos, config["desfase_utc_simat"])
        largo, _ = quitar_fechas_invalidas(largo)
        largo, _ = filtrar_periodo(largo, config["inicio_utc"], config["fin_utc"])
        largo = largo.drop_duplicates(subset=[*CLAVE, "variable"])

        ancho = pivotar_contaminantes(largo, config["contaminantes"])
        ancho, _ = marcar_fuera_de_rango(ancho, config["rangos_validos"])
        malla = crear_malla(estaciones, config["inicio_utc"], config["fin_utc"])
        integrado = malla.merge(ancho, on=CLAVE, how="left")

        variables = [NOMBRES_CONTAMINANTES[c] for c in config["contaminantes"]]
        tabla = calcular_tabla(integrado, variables, config["desfase_utc_simat"])
        resumen = resumir(tabla)
    except (ValueError, TypeError, OSError, RuntimeError) as error:
        logging.error("Ejecución fallida. %s", error)
        return 1

    procesados = config["rutas"]["procesados"]
    guardar_csv(tabla, procesados / "seleccion_estaciones_detalle.csv")
    guardar_csv(resumen, procesados / "seleccion_estaciones_resumen.csv")
    lineas = [
        "Comparación de estaciones del SIMAT",
        f"Periodo: {config['anio_inicio']} a {config['anio_fin']}. Umbral de referencia: {UMBRAL_PCT} % de horas válidas.",
        "", "Resumen por estación", resumen.to_string(index=False),
        "", "Detalle por estación y contaminante", tabla.to_string(index=False),
    ]
    guardar_texto(lineas, procesados / "seleccion_estaciones.txt")
    print("\n".join(lineas))
    logging.info("Tablas guardadas en %s", procesados)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
