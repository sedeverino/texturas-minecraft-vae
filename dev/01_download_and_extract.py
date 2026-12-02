"""
Paso 1 — Obtención del dataset.

Orquesta los dos scripts de extracción que viven en esta misma carpeta:

  1. obtener_dataset.py      extrae del cliente de Minecraft Java Edition las texturas
                             de bloques y los recortes frontales de mobs (requiere
                             mob_heads.py) y deja la edición RGBA cruda en
                             data/<version>-con-mobs/
  2. preparar_dataset_vae.py deduplica, reetiqueta y arma la edición final para el VAE
                             en data/<version>-vae/ con textures/, nodes.jsonl,
                             node_labels.csv y manifest.json

Uso (desde la carpeta dev/):

    python 01_download_and_extract.py --download
    python 01_download_and_extract.py --jar "ruta/al/1.21.4.jar"

Sin --download ni --jar se busca el JAR ya instalado en .minecraft. Si la edición
cruda ya existe se saltea la extracción y se corre solo la preparación.

Los scripts se pueden seguir ejecutando por separado; este wrapper solo fija las
rutas de salida dentro de data/ y encadena los dos pasos.

Trabajo Práctico Integrador - Redes Neuronales Profundas - UTN FRM
"""

import argparse
import subprocess
import sys
from pathlib import Path

from obtener_dataset import VERSION

DEV = Path(__file__).resolve().parent
DATA = DEV.parent / "data"


def run(script, arguments):
    command = [sys.executable, str(DEV / script), *map(str, arguments)]
    print(f"\n$ {' '.join(command)}\n", flush=True)
    completed = subprocess.run(command, cwd=DEV)
    if completed.returncode != 0:
        sys.exit(completed.returncode)


def main():
    parser = argparse.ArgumentParser(description="Paso 1 del pipeline: extrae el dataset de texturas.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--jar", type=Path, help="Cliente original instalado, leído localmente")
    source.add_argument("--download", action="store_true", help="Descargar el cliente oficial")
    parser.add_argument("--raw-out", type=Path, default=DATA / f"{VERSION}-con-mobs",
                        help="Destino de la edición RGBA cruda")
    parser.add_argument("--vae-out", type=Path, default=DATA / f"{VERSION}-vae",
                        help="Destino de la edición final para el VAE")
    args = parser.parse_args()

    raw, vae = args.raw_out.resolve(), args.vae_out.resolve()
    if vae.exists():
        parser.error(f"El destino ya existe. Borralo o elegí otro con --vae-out: {vae}")

    if raw.exists():
        print(f"La edición cruda ya existe, se saltea la extracción: {raw}")
    else:
        extract = ["--expanded", "--mob-heads", "--reserve-demo", "--out", raw]
        if args.download:
            extract.append("--download")
        elif args.jar:
            extract += ["--jar", args.jar.resolve()]
        run("obtener_dataset.py", extract)

    run("preparar_dataset_vae.py", ["--source", raw, "--out", vae])
    print(f"\nPaso 1 completo. Dataset para el VAE en {vae}")


if __name__ == "__main__":
    main()
