import pandas as pd

from modulos.normalizacion import CLAVE, a_utc


VARIABLES_METEO = ["temperatura", "humedad", "precipitacion", "velocidad_viento"]


def crear_malla(estaciones, inicio, fin):
    """Genera una fila por hora del periodo para cada estación."""
    horas = pd.date_range(inicio, fin, freq="h")
    malla = pd.MultiIndex.from_product([estaciones, horas], names=CLAVE).to_frame(index=False)
    malla["estacion"] = malla["estacion"].astype("string")
    malla["fecha_hora_utc"] = a_utc(malla["fecha_hora_utc"])
    return malla


def unir(base, fuente, nombre):
    """Agrega una fuente a la malla horaria y cuenta las horas sin registro."""
    try:
        unido = base.merge(fuente, on=CLAVE, how="left", validate="one_to_one", indicator=True)
    except pd.errors.MergeError as error:
        raise ValueError(f"{nombre}: hay más de un registro por estación y hora.") from error

    encontrados = int(unido["_merge"].eq("both").sum())
    if encontrados != len(fuente):
        raise ValueError(f"{nombre}: {len(fuente) - encontrados} registros no coinciden con la malla.")
    sin_registro = int(unido["_merge"].eq("left_only").sum())
    return unido.drop(columns="_merge"), sin_registro


def integrar_datos(malla, contaminantes, meteorologia, columnas_contaminantes):
    """Combina contaminantes y meteorología en una fila por estación y hora."""
    integrado, horas_sin_simat = unir(malla, contaminantes, "Contaminantes")
    integrado, horas_sin_meteo = unir(integrado, meteorologia, "Meteorología")
    columnas = ["fecha_hora_utc", "estacion", *columnas_contaminantes, *VARIABLES_METEO]
    integrado = integrado[columnas].sort_values(CLAVE).reset_index(drop=True)
    return integrado, horas_sin_simat, horas_sin_meteo
