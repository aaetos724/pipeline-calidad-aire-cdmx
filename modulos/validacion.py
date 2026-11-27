import pandas as pd

from modulos.descarga_simat import UNIDAD_ESPERADA
from modulos.normalizacion import CLAVE


def verificar_unidades(largo):
    """Comprueba que cada contaminante tenga una sola unidad y que sea la esperada."""
    for parametro, unidades in largo.groupby("parametro")["unidad"]:
        encontradas = set(unidades.dropna().unique())
        if unidades.isna().any() or encontradas != {UNIDAD_ESPERADA[parametro]}:
            raise ValueError(
                f"Unidades inconsistentes para {parametro}: {sorted(encontradas)}. "
                f"Se esperaba {UNIDAD_ESPERADA[parametro]}."
            )


def verificar_estaciones(datos, estaciones, fuente):
    """Comprueba que los datos correspondan solo a las estaciones configuradas."""
    encontradas = set(datos["estacion"].dropna().unique())
    faltantes = set(estaciones) - encontradas
    extra = encontradas - set(estaciones)
    if faltantes:
        raise ValueError(f"{fuente}: no hay registros de {', '.join(sorted(faltantes))}.")
    if extra:
        raise ValueError(f"{fuente}: aparecen estaciones no configuradas: {', '.join(sorted(extra))}.")


def quitar_fechas_invalidas(datos):
    """Descarta registros sin fecha interpretable."""
    validas = datos["fecha_hora_utc"].notna()
    return datos.loc[validas], int((~validas).sum())


def filtrar_periodo(datos, inicio, fin):
    """Conserva los registros dentro del periodo configurado."""
    dentro = datos["fecha_hora_utc"].between(inicio, fin)
    return datos.loc[dentro], int((~dentro).sum())


def quitar_duplicados(datos, clave, valores):
    """Elimina copias exactas y detiene el proceso si una clave tiene valores distintos."""
    sin_copias = datos.drop_duplicates(subset=[*clave, *valores])
    copias = len(datos) - len(sin_copias)
    if sin_copias.duplicated(subset=clave).any():
        raise ValueError("Hay registros con la misma clave y valores distintos.")
    return sin_copias, copias


def marcar_fuera_de_rango(datos, rangos):
    """Reemplaza por faltante los valores físicamente imposibles y los cuenta."""
    datos = datos.copy()
    conteos = {}
    for columna, (minimo, maximo) in rangos.items():
        if columna not in datos.columns:
            continue
        invalidos = datos[columna].notna() & ~datos[columna].between(minimo, maximo)
        conteos[columna] = int(invalidos.sum())
        datos.loc[invalidos, columna] = pd.NA
    return datos, conteos


def verificar_tipos(datos, numericas):
    """Comprueba los tipos de la clave y de las columnas numéricas."""
    tipo_fecha = datos["fecha_hora_utc"].dtype
    if not isinstance(tipo_fecha, pd.DatetimeTZDtype) or str(tipo_fecha.tz) != "UTC":
        raise TypeError("La columna fecha_hora_utc no es una fecha en UTC.")
    if not pd.api.types.is_string_dtype(datos["estacion"]):
        raise TypeError("La columna estacion no es de texto.")
    for columna in numericas:
        if not pd.api.types.is_float_dtype(datos[columna]):
            raise TypeError(f"La columna {columna} no es numérica.")


def verificar_integracion(integrado, estaciones, inicio, fin):
    """Comprueba que haya exactamente una fila por hora y estación, en orden."""
    esperadas = len(pd.date_range(inicio, fin, freq="h"))
    if integrado.duplicated(subset=CLAVE).any():
        raise ValueError("El dataset integrado tiene fechas y horas duplicadas.")
    if integrado["fecha_hora_utc"].min() < inicio or integrado["fecha_hora_utc"].max() > fin:
        raise ValueError("El dataset integrado tiene fechas fuera del periodo.")
    for estacion in estaciones:
        fechas = integrado.loc[integrado["estacion"] == estacion, "fecha_hora_utc"]
        if len(fechas) != esperadas:
            raise ValueError(f"{estacion} tiene {len(fechas)} horas y se esperaban {esperadas}.")
        if not (fechas.diff().dropna() == pd.Timedelta(hours=1)).all():
            raise ValueError(f"Las horas de {estacion} no son consecutivas o no están ordenadas.")
    return esperadas


def resumir_disponibilidad(integrado, variables):
    """Calcula las horas válidas y faltantes de cada variable por estación."""
    filas = []
    for estacion, grupo in integrado.groupby("estacion"):
        for variable in variables:
            validas = int(grupo[variable].notna().sum())
            filas.append({
                "estacion": estacion,
                "variable": variable,
                "horas_esperadas": len(grupo),
                "horas_validas": validas,
                "horas_faltantes": len(grupo) - validas,
                "disponibilidad_pct": round(100 * validas / len(grupo), 2),
            })
    return pd.DataFrame(filas)
