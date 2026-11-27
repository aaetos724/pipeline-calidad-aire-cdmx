PIPELINE DE CALIDAD DEL AIRE Y METEOROLOGÍA DE LA CIUDAD DE MÉXICO

Descripción
El pipeline descarga los registros horarios de contaminantes del Sistema de Monitoreo
Atmosférico de la Ciudad de México (SIMAT) y los datos meteorológicos históricos de
Open-Meteo, los normaliza a UTC, los valida y los integra en un solo CSV con una fila por
estación y hora. No necesita archivos descargados manualmente.

Estaciones configuradas
  MER  Merced                              19.424610  -99.119594
  CCA  Centro de Ciencias de la Atmósfera  19.326111  -99.176111

Contaminantes: O3 (ppb), PM2.5 (µg/m³), NO2 (ppb) y CO (ppm).
Meteorología: temperatura a 2 m (°C), humedad relativa a 2 m (%), precipitación (mm) y
velocidad del viento a 10 m (km/h).
Periodo: 2023 a 2025.

Requisitos
  Python 3.11 o posterior y conexión a internet.

Instalación
  python -m venv .venv
  En macOS o Linux: source .venv/bin/activate
  En Windows: .venv\Scripts\activate
  python -m pip install -r requirements.txt

Ejecución
  python pipeline.py
  python pipeline.py --config config.json
  python pipeline.py --sin-cache

  --config     Ruta del archivo de configuración. Por omisión usa config.json de esta carpeta.
  --sin-cache  Vuelve a descargar todo aunque los archivos ya existan en datos/crudos.

La primera ejecución tarda varios minutos porque el servidor de datos abiertos del SIMAT
es lento. Las siguientes reutilizan los archivos descargados.

Configuración (config.json)
  estaciones          Identificador, nombre, latitud y longitud de cada estación.
  contaminantes       Claves del SIMAT: O3, PM2.5, PM10, NO2, CO o SO2.
  anio_inicio         Primer año del periodo.
  anio_fin            Último año del periodo.
  desfase_utc_simat   Diferencia de la hora del SIMAT respecto a UTC (hora estándar del centro, -6).
  rangos_validos      Mínimo y máximo físicamente posibles de cada variable.
  carpetas            Carpetas de salida, relativas a la ubicación de config.json.
  red                 Reintentos, esperas y tiempos límite de las solicitudes.
  graficas            Estación, variables y periodo de las gráficas.

Fuentes
  Archivos anuales del SIMAT (2023 y 2024):
    http://datosabiertos.aire.cdmx.gob.mx:8080/opendata/anuales_horarios_gz/contaminantes_AAAA.csv.gz
  Formulario de consulta del SIMAT (años sin archivo anual, como 2025):
    https://www.aire.cdmx.gob.mx/estadisticas-consultas/concentraciones/respuesta.php
  Open-Meteo Historical Weather API:
    https://archive-api.open-meteo.com/v1/archive

Estructura
  pipeline.py                  Ejecuta todas las etapas en orden.
  config.json                  Configuración.
  modulos/configuracion.py     Lectura de la configuración y creación de carpetas.
  modulos/conexion.py          Solicitudes HTTP con reintentos, Retry-After y caché.
  modulos/descarga_simat.py    Adquisición y lectura de los datos del SIMAT.
  modulos/descarga_meteo.py    Consulta y lectura de Open-Meteo.
  modulos/normalizacion.py     Nombres, tipos, fechas en UTC y formato ancho.
  modulos/validacion.py        Unidades, periodo, duplicados, rangos, tipos y disponibilidad.
  modulos/integracion.py       Malla horaria y unión de las fuentes.
  modulos/almacenamiento.py    Escritura segura de los CSV.
  modulos/visualizacion.py     Gráficas.

Salidas
  datos/crudos/                                 Archivos tal como se descargan.
  datos/procesados/contaminantes_simat.csv      Contaminantes validados.
  datos/procesados/meteorologia_open_meteo.csv  Meteorología validada.
  datos/procesados/celdas_open_meteo.csv        Coordenadas consultadas y de la celda.
  datos/procesados/calidad_aire_meteorologia_cdmx.csv  Dataset integrado.
  datos/procesados/disponibilidad.csv           Porcentaje de horas válidas.
  datos/procesados/resumen_validacion.txt       Resumen de la validación.
  datos/procesados/metadatos_adquisicion.json   Procedencia, consultas, unidades y tratamiento.
  graficas/                                     Serie temporal y dispersión.
  logs/pipeline.log                             Bitácora de ejecución (rota a 1 MB).

Tratamiento de los datos
  La hora del SIMAT es la hora estándar del centro y cada registro marca el final de la
  hora promediada. Se suman 6 horas para pasarla a UTC. La hora 24 del formulario se
  interpreta como las 00:00 del día siguiente.
  Los valores "nr" del formulario y las celdas vacías de los archivos anuales se tratan
  como faltantes. Los valores fuera de rango se reemplazan por faltante. Ningún faltante
  se sustituye por cero.
  Las horas sin registro se conservan como filas con valores faltantes para que cada
  estación tenga exactamente una fila por hora.

Ejecución programada
  El pipeline puede lanzarse con un planificador. Cada ejecución reescribe las salidas
  completas, así que repetirla no acumula filas.

  En macOS o Linux con cron (crontab -e), todos los días a las 06:00:
    0 6 * * * cd /ruta/al/proyecto && .venv/bin/python pipeline.py

  En Windows con el Programador de tareas, todos los días a las 06:00:
    schtasks /Create /SC DAILY /ST 06:00 /TN "PipelineCalidadAire" /TR "C:\ruta\al\proyecto\.venv\Scripts\python.exe C:\ruta\al\proyecto\pipeline.py"

  Las rutas son de ejemplo y deben reemplazarse por la ubicación real del proyecto. El
  pipeline resuelve sus propias rutas a partir de config.json, por lo que funciona aunque
  el planificador lo ejecute desde otra carpeta.
