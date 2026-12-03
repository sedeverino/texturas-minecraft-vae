# %%
"""
Paso 2 — Preprocesamiento: lee la edición para el VAE generada en el paso 1
(data/<version>-vae/: textures/ + nodes.jsonl), arma los tensores de imagen RGBA
16x16 y los vectores de condición (mean_rgb, is_head, is_brick, is_planks) respetando
el split del catálogo. Guarda un archivo de tensores por split en data/tensors/.

Trabajo Práctico Integrador - Redes Neuronales Profundas - UTN FRM
"""

# %% [markdown]
# # Paso 2 — Preprocesamiento y armado del dataset
#
# Convierte las 620 texturas PNG del catálogo en los tensores que consume el paso 3.
# No toca la fuente: `data/<version>-vae/` es de solo lectura para este paso.
#
# Lo que produce, por cada split (`train`, `val`, `test`):
#
# | Tensor | Forma | Rango |
# |---|---|---|
# | `imagenes` | `(N, 4, 16, 16)` | 0–1 float32, canales RGBA |
# | `condiciones` | `(N, 6)` | 0–1 float32 |
#
# El vector de condición es `[mean_r, mean_g, mean_b, is_head, is_brick, is_planks]`:
# el color medio del catálogo dividido por 255 y los tres flags como 0.0 / 1.0.
#
# **Dos detalles del catálogo que importan acá:**
#
# 1. `mean_rgb` y `split` están al tope de cada registro, pero los tres flags están
#    **anidados en `properties`**. Leer `registro["is_head"]` falla; va
#    `registro["properties"]["is_head"]`.
# 2. **No se re-splitea.** El split viene del catálogo, que agrupó a propósito las
#    texturas idénticas y las variantes de una misma especie de mob para que no haya
#    fuga entre particiones (ver AGENTS.md, sección 4).

# %%
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch.utils.data import TensorDataset

import matplotlib
if "ipykernel" not in sys.modules:
    # Como script, un backend interactivo abriría una ventana y bloquearía el pipeline.
    matplotlib.use("Agg")
import matplotlib.pyplot as plt

# %% [markdown]
# ## Ubicación del repo y del dataset
#
# El script tiene que funcionar igual corrido desde `dev/` que como notebook desde
# `notebooks/`, así que la raíz se busca subiendo hasta encontrar los marcadores del
# repo en vez de asumir el directorio actual.

# %%
ALTO = ANCHO = 16
CANALES = 4
FLAGS = ("is_head", "is_brick", "is_planks")
CONDICIONES = ("mean_r", "mean_g", "mean_b", *FLAGS)
SPLITS = ("train", "val", "test")
MARCADORES = ("AGENTS.md", "data", "dev")


def raiz_del_repo():
    """Sube desde el script (o desde el directorio actual, en notebook) hasta la raíz."""
    como_script = "__file__" in globals()
    base = Path(__file__).resolve().parent if como_script else Path.cwd().resolve()
    for carpeta in (base, *base.parents):
        if all((carpeta / marcador).exists() for marcador in MARCADORES):
            return carpeta

    if como_script:
        salida = "Correr el script desde el repo:\n    cd dev && python 02_preprocess_and_dataset.py"
    else:
        # Como notebook no hay __file__, así que la raíz se busca desde el directorio de
        # trabajo, que es el del propio notebook: si el notebook quedó fuera del repo,
        # no hay ningún marcador arriba y la búsqueda no encuentra nada.
        salida = ("Como notebook, la raíz se busca desde el directorio del notebook, así que "
                  "tiene que estar dentro del repo. Generarlo en notebooks/:\n"
                  "    jupytext --to notebook --execute "
                  "--output notebooks/02_preprocess_and_dataset.ipynb "
                  "dev/02_preprocess_and_dataset.py")
    raise RuntimeError(
        f"No se encontró la raíz del repo subiendo desde {base}: ninguna carpeta de esa rama "
        f"tiene {', '.join(MARCADORES)}.\n{salida}")


def edicion_vae(data):
    """Localiza la edición para el VAE que dejó el paso 1."""
    ediciones = sorted(p for p in data.glob("*-vae") if (p / "nodes.jsonl").is_file())
    if not ediciones:
        raise FileNotFoundError(
            f"No hay ninguna edición *-vae en {data}. Correr primero el paso 1:\n"
            "    cd dev && python 01_download_and_extract.py --download")
    if len(ediciones) > 1:
        raise RuntimeError(
            f"Hay más de una edición en {data}: {[p.name for p in ediciones]}. "
            "Dejar solo la que se va a usar.")
    return ediciones[0]


RAIZ = raiz_del_repo()
FUENTE = edicion_vae(RAIZ / "data")
SALIDA = RAIZ / "data" / "tensors"
RESULTADOS = RAIZ / "data" / "results"
MANIFIESTO_FUENTE = json.loads((FUENTE / "manifest.json").read_text(encoding="utf-8"))

print(f"repo     {RAIZ}")
print(f"fuente   {FUENTE.relative_to(RAIZ)}  "
      f"(version {MANIFIESTO_FUENTE['version']}, {MANIFIESTO_FUENTE['samples']} muestras)")
print(f"salida   {SALIDA.relative_to(RAIZ)}")

# %% [markdown]
# ## Lectura y validación del catálogo
#
# El paso 2 confía en el paso 1, pero verifica: si el catálogo cambió de forma, es mejor
# que falle acá con un mensaje claro que entrenar sobre tensores mal armados.

# %%
def leer_catalogo(fuente):
    with (fuente / "nodes.jsonl").open(encoding="utf-8") as stream:
        return [json.loads(linea) for linea in stream]


def validar_catalogo(catalogo):
    """Chequea las invariantes que el resto del paso da por ciertas."""
    if not catalogo:
        raise ValueError("El catálogo está vacío")

    desconocidos = {m["split"] for m in catalogo} - set(SPLITS)
    if desconocidos:
        raise ValueError(f"Splits desconocidos en el catálogo: {sorted(desconocidos)}")

    # El paso 1 ya dedupeó por SHA-256: una fila por textura única. Si hubiera hashes
    # repetidos, además de duplicar muestras habría riesgo de fuga entre splits.
    hashes = [m["pixel_sha256"] for m in catalogo]
    if len(set(hashes)) != len(hashes):
        raise ValueError(f"Hay texturas repetidas: {len(hashes)} filas, {len(set(hashes))} hashes")

    sin_color = [m["id"] for m in catalogo if not m.get("mean_rgb")]
    if sin_color:
        raise ValueError(f"Muestras sin mean_rgb en el catálogo: {sin_color[:5]}")

    for flag in FLAGS:
        ausentes = [m["id"] for m in catalogo if flag not in m.get("properties", {})]
        if ausentes:
            raise ValueError(f"Falta properties.{flag} en {len(ausentes)} muestras: {ausentes[:5]}")

    return catalogo


catalogo = validar_catalogo(leer_catalogo(FUENTE))
print(f"{len(catalogo)} muestras validadas")
for split in SPLITS:
    print(f"  {split:5} {sum(1 for m in catalogo if m['split'] == split):4}")

# %% [markdown]
# ## Carga de los píxeles
#
# Cada PNG se verifica contra el hash que el catálogo guardó de sus píxeles, y el
# `mean_rgb` se **recalcula** y se compara con el del catálogo. Esa segunda
# comprobación es la que garantiza que estamos leyendo los píxeles con la misma
# convención con que se etiquetaron: si la condición y la imagen no hablaran del mismo
# color, el CVAE aprendería a ignorar la condición.

# %%
def cargar_imagen(ruta, digest):
    """Devuelve el PNG como array uint8 (16, 16, 4) validando formato y hash."""
    with Image.open(ruta) as imagen:
        if imagen.mode != "RGBA" or imagen.size != (ANCHO, ALTO):
            raise ValueError(
                f"Se esperaba RGBA de {ANCHO}x{ALTO}: {ruta.name} es {imagen.mode} de {imagen.size}")
        if hashlib.sha256(imagen.tobytes()).hexdigest() != digest:
            raise ValueError(f"Los píxeles no coinciden con el hash del catálogo: {ruta.name}")
        return np.asarray(imagen, dtype=np.uint8)


def color_medio(pixeles):
    """Color medio ponderado por alfa, con la misma fórmula que usó el paso 1."""
    rgb = pixeles[..., :3].astype(np.float64)
    alfa = pixeles[..., 3].astype(np.float64)
    opacidad = alfa.sum()
    if opacidad == 0:
        return None
    return (rgb * alfa[..., None]).sum(axis=(0, 1)) / opacidad


def construir_tensores(catalogo, fuente):
    """Arma los tensores de imagen y de condición en el orden del catálogo."""
    pixeles, condiciones, ids, splits = [], [], [], []
    for muestra in catalogo:
        imagen = cargar_imagen(fuente / muestra["image"], muestra["pixel_sha256"])

        esperado = np.asarray(muestra["mean_rgb"], dtype=np.float64)
        recalculado = color_medio(imagen)
        if recalculado is None or not np.allclose(recalculado, esperado, atol=1e-3):
            raise ValueError(
                f"El mean_rgb del catálogo no coincide con los píxeles en {muestra['id']}: "
                f"catálogo {esperado.round(3).tolist()}, "
                f"recalculado {np.round(recalculado, 3).tolist()}")

        pixeles.append(imagen)
        condiciones.append([
            *(esperado / 255.0),
            *(float(muestra["properties"][flag]) for flag in FLAGS),
        ])
        ids.append(muestra["id"])
        splits.append(muestra["split"])

    # (N, 16, 16, 4) uint8 -> (N, 4, 16, 16) float32 en 0-1, como espera Conv2d.
    imagenes = (torch.from_numpy(np.stack(pixeles))
                .permute(0, 3, 1, 2)
                .to(torch.float32)
                .div_(255.0)
                .contiguous())
    return imagenes, torch.tensor(condiciones, dtype=torch.float32), ids, splits


imagenes, condiciones, ids, splits = construir_tensores(catalogo, FUENTE)
print(f"imagenes    {tuple(imagenes.shape)}  {imagenes.dtype}  "
      f"rango [{imagenes.min():.3f}, {imagenes.max():.3f}]")
print(f"condiciones {tuple(condiciones.shape)}  {condiciones.dtype}  "
      f"rango [{condiciones.min():.3f}, {condiciones.max():.3f}]")
print(f"campos      {list(CONDICIONES)}")

# %% [markdown]
# ## Separación por split
#
# Se respeta la partición del catálogo tal cual viene. El orden dentro de cada split es
# el del catálogo (alfabético por `id`); el barajado es responsabilidad del `DataLoader`
# del paso 3, no de los tensores guardados.

# %%
indices = {split: [i for i, s in enumerate(splits) if s == split] for split in SPLITS}
particiones = {
    split: {
        "imagenes": imagenes[posiciones],
        "condiciones": condiciones[posiciones],
        "ids": [ids[i] for i in posiciones],
        "condicion_campos": list(CONDICIONES),
    }
    for split, posiciones in indices.items()
}

total = sum(len(p["ids"]) for p in particiones.values())
if total != len(catalogo):
    raise ValueError(f"Se perdieron muestras al partir: {total} de {len(catalogo)}")

for split, particion in particiones.items():
    print(f"{split:5} {len(particion['ids']):4} muestras  "
          f"imagenes {tuple(particion['imagenes'].shape)}  "
          f"condiciones {tuple(particion['condiciones'].shape)}")

# %% [markdown]
# ## Estadísticas
#
# Dos cosas a mirar antes de entrenar: cómo quedaron repartidos los flags de condición
# (son clases muy minoritarias) y cuántas texturas tienen transparencia en el canal alfa.

# %%
def conteo_flags(condicion):
    return [int(condicion[:, 3 + i].sum()) for i in range(len(FLAGS))]


def con_transparencia(lote):
    return int((lote[:, 3] < 1.0).flatten(1).any(dim=1).sum())


print(f"{'split':6}{'n':>5}{'is_head':>9}{'is_brick':>10}{'is_planks':>11}{'alfa<1':>9}")
for split, particion in particiones.items():
    cabeza, ladrillo, tablas = conteo_flags(particion["condiciones"])
    print(f"{split:6}{len(particion['ids']):5}{cabeza:9}{ladrillo:10}{tablas:11}"
          f"{con_transparencia(particion['imagenes']):9}")

cabeza, ladrillo, tablas = conteo_flags(condiciones)
print(f"{'total':6}{len(ids):5}{cabeza:9}{ladrillo:10}{tablas:11}"
      f"{con_transparencia(imagenes):9}")

# %% [markdown]
# ### Distribución del color medio
#
# No se grafican grillas de texturas del dataset a propósito: los PNG son de Mojang y no
# se redistribuyen, y un notebook con outputs los incrustaría en base64 dentro del repo
# (ver AGENTS.md, sección 3). Los gráficos de acá son agregados, no vuelcan muestras.

# %%
figura, (izquierda, derecha) = plt.subplots(1, 2, figsize=(11, 3.6))

for canal, color in zip(range(3), ("tab:red", "tab:green", "tab:blue")):
    izquierda.hist(condiciones[:, canal].numpy(), bins=32, range=(0, 1),
                   histtype="step", linewidth=1.6, color=color, label=CONDICIONES[canal])
izquierda.set(title="Color medio por canal", xlabel="valor normalizado", ylabel="texturas")
izquierda.legend()

posiciones = np.arange(len(FLAGS))
ancho = 0.26
for desplazamiento, split in zip((-ancho, 0.0, ancho), SPLITS):
    derecha.bar(posiciones + desplazamiento, conteo_flags(particiones[split]["condiciones"]),
                width=ancho, label=split)
derecha.set(title="Flags de condición por split", ylabel="texturas", xticks=posiciones)
derecha.set_xticklabels(FLAGS)
derecha.legend()

figura.tight_layout()
RESULTADOS.mkdir(parents=True, exist_ok=True)
GRAFICO = RESULTADOS / "02_distribucion_condiciones.png"
figura.savefig(GRAFICO, dpi=150, bbox_inches="tight")
if "ipykernel" in sys.modules:
    plt.show()
else:
    plt.close(figura)
print(f"gráfico en {GRAFICO.relative_to(RAIZ)}")

# %% [markdown]
# ## Guardado
#
# Un archivo por split con un diccionario de tensores, más un manifiesto con la forma y
# los conteos. Se guardan **tensores, no objetos `TensorDataset`**: desde torch 2.6
# `torch.load` usa `weights_only=True` por defecto y un `TensorDataset` pickleado no
# carga sin bajar esa guarda. Un dict de tensores carga sin concesiones, y armar el
# `TensorDataset` en el paso 3 es una línea.
#
# A diferencia del paso 1, acá sí se sobrescribe el destino: los tensores son un
# derivado determinístico del catálogo, regenerarlos cuesta segundos y no hay nada que
# perder.

# %%
if SALIDA.exists():
    print(f"El destino ya existe, se sobrescribe: {SALIDA}")
SALIDA.mkdir(parents=True, exist_ok=True)

for split, particion in particiones.items():
    destino = SALIDA / f"{split}.pt"
    torch.save(particion, destino)
    print(f"{destino.relative_to(RAIZ)}  {destino.stat().st_size / 1024:.0f} KiB")

manifiesto = {
    "fuente": FUENTE.name,
    "version": MANIFIESTO_FUENTE["version"],
    "muestras": len(catalogo),
    "forma_imagen": [CANALES, ALTO, ANCHO],
    "rango_imagen": [0.0, 1.0],
    "condicion_campos": list(CONDICIONES),
    "condicion_dim": len(CONDICIONES),
    "muestras_por_split": {split: len(p["ids"]) for split, p in particiones.items()},
    "flags_por_split": {
        split: dict(zip(FLAGS, conteo_flags(p["condiciones"])))
        for split, p in particiones.items()
    },
}
(SALIDA / "manifest.json").write_text(json.dumps(manifiesto, indent=2) + "\n", encoding="utf-8")
print(f"{(SALIDA / 'manifest.json').relative_to(RAIZ)}")

# %% [markdown]
# ## Verificación de lo guardado
#
# Se recarga desde disco con `weights_only=True` —la forma en que lo va a leer el paso
# 3— y se comprueba que los tensores vuelven idénticos y que el `TensorDataset` se arma.

# %%
def cargar_split(split, carpeta=None):
    """Lee un split de data/tensors/ y devuelve (TensorDataset, ids, campos)."""
    carpeta = Path(carpeta) if carpeta else SALIDA
    guardado = torch.load(carpeta / f"{split}.pt", weights_only=True)
    conjunto = TensorDataset(guardado["imagenes"], guardado["condiciones"])
    return conjunto, guardado["ids"], guardado["condicion_campos"]


for split, particion in particiones.items():
    conjunto, identificadores, campos = cargar_split(split)
    if len(conjunto) != len(particion["ids"]):
        raise ValueError(
            f"{split}: se recargaron {len(conjunto)} de {len(particion['ids'])} muestras")
    if identificadores != particion["ids"] or campos != list(CONDICIONES):
        raise ValueError(f"{split}: los ids o los campos de condición no sobrevivieron al guardado")
    imagen, condicion = conjunto[0]
    if not (torch.equal(imagen, particion["imagenes"][0])
            and torch.equal(condicion, particion["condiciones"][0])):
        raise ValueError(f"{split}: los tensores recargados no son idénticos")
    print(f"{split:5} ok  {len(conjunto):4} muestras  "
          f"imagen {tuple(imagen.shape)}  condicion {tuple(condicion.shape)}")

print("\nPaso 2 completo.")
