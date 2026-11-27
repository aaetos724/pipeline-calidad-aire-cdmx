import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def guardar_csv(datos, ruta):
    """Publica el CSV completo solo después de escribirlo en un archivo temporal."""
    temporal = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=ruta.parent,
            suffix=".tmp", delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            datos.to_csv(archivo, index=False, date_format="%Y-%m-%d %H:%M:%S")
        temporal.replace(ruta)
    finally:
        if temporal is not None:
            temporal.unlink(missing_ok=True)


def guardar_texto(lineas, ruta):
    """Guarda un resumen de texto con el mismo cuidado que los CSV."""
    temporal = ruta.with_suffix(ruta.suffix + ".tmp")
    temporal.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    temporal.replace(ruta)


def guardar_json(datos, ruta):
    """Guarda los metadatos en JSON con el mismo cuidado que los CSV."""
    temporal = ruta.with_suffix(ruta.suffix + ".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporal.replace(ruta)
