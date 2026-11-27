import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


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
