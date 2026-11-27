PIPELINE DE CALIDAD DEL AIRE Y METEOROLOGÍA DE LA CDMX
=======================================================================================================================

El objetivo de la actividad es construir un pipeline en Python que, con un solo comando,
descargue los datos horarios de contaminantes del SIMAT (Sistema de Monitoreo Atmosférico
de la Ciudad de México) y el clima histórico de Open-Meteo, los limpie, los valide y los
junte en un solo CSV con una fila por hora. 
Lo armé para las estaciones Merced (MER) y Centro de Ciencias de la Atmósfera (CCA),
con O3, PM2.5, NO2 y CO, de 2023 a 2025.

1. REQUISITOS
-------------
- Python 3.11 o superior (probado con Python 3.12).
- Conexión a internet.
- Las dependencias de requirements.txt: pandas, requests, matplotlib y beautifulsoup4.


2. INSTALACIÓN
--------------
  python -m venv .venv
  Windows:      .venv\Scripts\activate
  Linux/macOS:  source .venv/bin/activate
  pip install -r requirements.txt

3. EJECUCIÓN
------------
  python pipeline.py

Parámetros de terminal (todos opcionales):
  --config RUTA    Archivo de configuración. Por defecto, config.json junto a pipeline.py.
  --sin-cache      Vuelve a descargar todo aunque ya existan archivos en datos/crudos.

Ejemplos:
  python pipeline.py
  python pipeline.py --sin-cache
  python pipeline.py --config otra_configuracion.json

Códigos de salida: 0 si terminó bien, 1 si hubo un error (el motivo queda en la terminal y
en logs/pipeline.log).

La primera ejecución descarga los tres años y puede tardar varios minutos, porque el
pipeline espera entre solicitudes para respetar a los servidores. Las siguientes reutilizan
datos/crudos si existen (caché).

Para cambiar la estación, los contaminantes o el periodo solo se edita config.json; no hace
falta tocar el código.


Los módulos
  pipeline.py           Es el que se ejecuta. Llama a los demás módulos en orden.
  configuracion.py      Lee config.json y crea las carpetas.
  conexion.py           Hace las solicitudes a internet, con reintentos si algo falla.
  descarga_simat.py     Baja los contaminantes: archivos anuales para 2023 y 2024, y el
                        formulario de la página mes por mes para 2025.
  descarga_meteo.py     Consulta la API de Open-Meteo para cada estación.
  normalizacion.py      Ordena los datos y pasa la hora del SIMAT (hora local) a UTC.
  validacion.py         Revisa unidades, fechas, duplicados y valores imposibles.
  integracion.py        Junta contaminantes y clima en una fila por estación y hora.
  almacenamiento.py     Guarda los CSV sin riesgo de dejarlos a medias.
  visualizacion.py      Hace las dos gráficas que pide la actividad.

Lo que tiene config.json
Es donde se cambia todo sin tocar el código:
  estaciones          Clave, nombre y coordenadas de cada estación.
  contaminantes       Los contaminantes que se descargan.
  anio_inicio y anio_fin   El periodo.
  desfase_utc_simat   Las horas de diferencia entre el SIMAT y UTC (-6).
  rangos_validos      Mínimo y máximo aceptable de cada variable.
  carpetas            Dónde se guardan datos, gráficas y logs.
  red                 Reintentos y tiempos de espera de las descargas.
  graficas            Qué estación, variables y fechas se grafican.
