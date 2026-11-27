PIPELINE DE CALIDAD DEL AIRE Y METEOROLOGÍA DE LA CDMX

¿De qué se trata?
El objetivo de la actividad es construir un pipeline en Python que, con un solo comando,
descargue los datos horarios de contaminantes del SIMAT (Sistema de Monitoreo Atmosférico
de la Ciudad de México) y el clima histórico de Open-Meteo, los limpie, los valide y los
junte en un solo CSV con una fila por hora. Todo sin descargar nada a mano.

Lo armé para las estaciones Merced (MER) y Centro de Ciencias de la Atmósfera (CCA),
con O3, PM2.5, NO2 y CO, de 2023 a 2025.

Para correrlo
  pip install -r requirements.txt
  python pipeline.py

La primera vez tarda unos minutos porque el servidor del SIMAT es lento. Los datos,
gráficas y logs se crean solos; por eso no están en el repositorio.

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
