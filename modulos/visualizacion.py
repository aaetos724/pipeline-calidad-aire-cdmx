import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from modulos.almacenamiento import guardar_texto


ETIQUETAS = {
    "o3": "Ozono (ppb)",
    "pm25": "PM2.5 (µg/m³)",
    "pm10": "PM10 (µg/m³)",
    "no2": "Dióxido de nitrógeno (ppb)",
    "co": "Monóxido de carbono (ppm)",
    "so2": "Dióxido de azufre (ppb)",
    "temperatura": "Temperatura a 2 m (°C)",
    "humedad": "Humedad relativa a 2 m (%)",
    "precipitacion": "Precipitación (mm)",
    "velocidad_viento": "Velocidad del viento a 10 m (km/h)",
}


def graficar_serie(integrado, ajustes, nombres, ruta):
    """Dibuja la evolución horaria de una variable en el periodo indicado."""
    estacion, variable = ajustes["estacion"], ajustes["variable"]
    inicio = pd.Timestamp(ajustes["inicio"], tz="UTC")
    fin = pd.Timestamp(ajustes["fin"], tz="UTC") + pd.Timedelta(hours=23)
    datos = integrado[
        (integrado["estacion"] == estacion) & integrado["fecha_hora_utc"].between(inicio, fin)
    ]
    figura, eje = plt.subplots(figsize=(11, 4.5))
    eje.plot(datos["fecha_hora_utc"], datos[variable].astype(float), linewidth=0.8, color="#1f6f8b")
    eje.set_title(f"{ETIQUETAS[variable].split(' (')[0]} horario en {nombres[estacion]} ({estacion}), "
                  f"{ajustes['inicio']} a {ajustes['fin']}")
    eje.set_xlabel("Fecha y hora (UTC)")
    eje.set_ylabel(ETIQUETAS[variable])
    eje.grid(alpha=0.3)
    figura.autofmt_xdate()
    figura.tight_layout()
    figura.savefig(ruta, dpi=150)
    plt.close(figura)


def graficar_dispersion(integrado, ajustes, nombres, ruta):
    """Dibuja la relación entre una variable meteorológica y un contaminante."""
    estacion, x, y = ajustes["estacion"], ajustes["x"], ajustes["y"]
    datos = integrado.loc[integrado["estacion"] == estacion, [x, y]].dropna().astype(float)
    figura, eje = plt.subplots(figsize=(7, 5.5))
    eje.scatter(datos[x], datos[y], s=4, alpha=0.25, color="#c0504d")
    eje.set_title(f"{ETIQUETAS[y].split(' (')[0]} y {ETIQUETAS[x].split(' (')[0].lower()} "
                  f"en {nombres[estacion]} ({estacion})")
    eje.set_xlabel(ETIQUETAS[x])
    eje.set_ylabel(ETIQUETAS[y])
    eje.grid(alpha=0.3)
    figura.tight_layout()
    figura.savefig(ruta, dpi=150)
    plt.close(figura)


def interpretar_graficas(integrado, config_graficas, nombres, ruta):
    """Redacta una interpretación descriptiva de cada gráfica a partir de los datos graficados."""
    serie, disp = config_graficas["serie"], config_graficas["dispersion"]
    lineas = ["Interpretación descriptiva de las gráficas", ""]

    est, var = serie["estacion"], serie["variable"]
    inicio = pd.Timestamp(serie["inicio"], tz="UTC")
    fin = pd.Timestamp(serie["fin"], tz="UTC") + pd.Timedelta(hours=23)
    datos = integrado[(integrado["estacion"] == est) & integrado["fecha_hora_utc"].between(inicio, fin)]
    valores = datos[var].astype(float)
    lineas.append(f"Gráfica 1. Evolución temporal de {ETIQUETAS[var]} en {nombres[est]} ({est}), "
                  f"{serie['inicio']} a {serie['fin']}.")
    if valores.notna().sum() == 0:
        lineas.append("  No hay datos válidos en el periodo graficado.")
    else:
        maximo = valores.idxmax()
        por_hora = valores.groupby(datos["fecha_hora_utc"].dt.hour).mean()
        lineas.append(f"  Se graficaron {int(valores.notna().sum())} de {len(valores)} horas con dato válido "
            f"({100 * valores.notna().mean():.1f} %). El promedio fue {valores.mean():.1f}, "
            f"el mínimo {valores.min():.1f} y el máximo {valores.max():.1f}, este último el "
            f"{datos.loc[maximo, 'fecha_hora_utc']:%Y-%m-%d %H:%M} UTC."
        )
        lineas.append(f"  En promedio, la hora UTC con valores más altos fue la {int(por_hora.idxmax()):02d}:00 "
            f"({por_hora.max():.1f}) y la más baja la {int(por_hora.idxmin()):02d}:00 ({por_hora.min():.1f}). "
            "Los huecos de la línea corresponden a horas sin dato válido, no a valores en cero."
        )

    est, x, y = disp["estacion"], disp["x"], disp["y"]
    pares = integrado.loc[integrado["estacion"] == est, [x, y]].dropna().astype(float)
    lineas += ["", f"Gráfica 2. Dispersión de {ETIQUETAS[y]} contra {ETIQUETAS[x]} en {nombres[est]} ({est})."]
    if len(pares) < 3:
        lineas.append("  No hay suficientes pares de datos válidos para describir la relación.")
    else:
        r = pares[x].corr(pares[y])
        fuerza = "débil" if abs(r) < 0.3 else "moderada" if abs(r) < 0.6 else "fuerte"
        sentido = "positiva" if r > 0 else "negativa"
        lineas.append(f"  Se graficaron {len(pares)} horas con ambos datos válidos. El coeficiente de correlación "
            f"de Pearson fue {r:.2f}, es decir, una relación {sentido} {fuerza}."
        )
        lineas.append("  Es una descripción de asociación y no implica causalidad. La temperatura proviene de "
            "un reanálisis en una celda de la API, no de un sensor en la estación."
        )
    guardar_texto(lineas, ruta)
