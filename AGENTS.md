# AGENTS.md — Guía y restricciones del proyecto

Andamiaje para cualquier persona que clone este repo o para un agente que vaya a modificarlo.
Leer antes de tocar código. El [README](README.md) explica **qué** es el proyecto; este archivo
explica **cómo se trabaja sobre él** y **qué no hay que romper**.

---

## 1. Contexto académico

Trabajo Práctico Integrador de **Redes Neuronales Profundas**, Ingeniería en Sistemas de
Información, UTN Facultad Regional Mendoza.

La consigna completa es material de la cátedra y **no se versiona**: el PDF
`Trabajo Práctico Integrador - Red Neuronal con Aplicación Web (1).pdf` se guarda en `docs/` en local
y está en `.gitignore`. Pedírselo al grupo o a la cátedra si no lo tenés. Lo que sigue resume los
requisitos que impone.

El componente inteligente es un **Variational Autoencoder condicional (CVAE)** que genera texturas
de Minecraft de 16x16 RGBA.

### Requisitos de la cátedra (no negociables)

| Requisito | Estado en este repo |
|---|---|
| Red entrenada por el grupo (no un preentrenado usado tal cual) | CVAE entrenado desde cero — cumple de sobra |
| Entrenamiento en **PyTorch** | `dev/03_train_cvae.py` |
| Interfaz en **Streamlit**, funcional (no hace falta UI elaborada) | `prod/app.py` |
| Desplegada en hosting gratuito (se recomienda Streamlit Cloud), con la URL en el README | pendiente |
| Estructura `data/` + `dev/` + `prod/` | hecho |
| `prod/` con `app.py`, `utils.py`, `requirements.txt`, `README.md` y el modelo entrenado | faltan `prod/README.md` y el modelo |
| Notebooks que documenten preprocesamiento, entrenamiento y evaluación | hecho el del paso 2; faltan los de los pasos 3 y 4 |
| Presentación final en PowerPoint (15 min) con demo en vivo | pendiente |

> El PDF que tenemos es la edición con fechas de 2025 (mayo–junio). **No tomar esas fechas como las
> de esta cursada**: confirmar el cronograma vigente antes de usarlas para planificar.

> **Punto a confirmar con la cátedra.** La consigna pide un *dataset público* (estilo Kaggle o UCI).
> Nuestras muestras se extraen del cliente de Minecraft, que no es redistribuible (ver la sección 3).
> Lo público y versionado es el **código que regenera el dataset**, no las imágenes. Conviene validar
> que eso alcanza antes de la entrega.

---

## 2. Mapa del repo

```
dev/        Pipeline de entrenamiento, 5 pasos numerados. Los scripts sin número
            (obtener_dataset.py, preparar_dataset_vae.py, mob_heads.py) son del paso 1.
notebooks/  Versión notebook de cada paso (entregables de la cátedra).
prod/       App Streamlit desplegable. Es lo único que necesita el deploy.
data/       Todo lo que genera el pipeline. NO se versiona (ver la sección 3).
docs/       Documentación del dataset. La consigna del TP va acá en local, ignorada
            por git (ver la sección 1).
```

---

## 3. Restricción central: el dataset no se versiona

Las texturas salen del **cliente oficial de Minecraft Java Edition 1.21.4**, leído localmente. Los
PNG son propiedad de Mojang y **no se redistribuyen**
([EULA](https://www.minecraft.net/en-us/eula) ·
[directrices de uso](https://www.minecraft.net/en-us/usage-guidelines)). Lo que vive en GitHub es el
código que los regenera.

Por eso **nada de `data/` entra al repo**. `.gitignore` excluye:

```
data/*-con-mobs/   data/*-vae/   data/tensors/   data/model_save/   *.jar
```

Esto incluye el **catálogo** (`nodes.jsonl`, `node_labels.csv`, `manifest.json`): aunque sean
archivos de texto livianos, se generan junto a los PNG dentro de `data/1.21.4-vae/` y comparten su
suerte. **Consecuencia práctica:** los links a esos tres archivos desde
[`docs/ITERACION_DATASET.md`](docs/ITERACION_DATASET.md) están muertos en GitHub y recién funcionan
en local después de correr el paso 1. Si en algún momento se decide versionar el catálogo, hay que
moverlo fuera de `data/` (por ejemplo a `catalogo/`, como en el repo de origen) y reescribir esos
links.

**Reglas:**

- No commitear PNG del juego, JARs, tensores ni checkpoints.
- Tampoco material de la cátedra (la consigna en PDF): se usa en local, no se republica.
- No subir el dataset a un release, a un drive público ni a Hugging Face.
- Si hace falta mostrar muestras (informe, presentación, README), usar **capturas o grillas generadas
  por el modelo**, no volcados del dataset.
- El único binario grande admitido en el repo es el **modelo entrenado**, en `prod/`, vía Git LFS
  (`.gitattributes` ya reserva `prod/model_files/**`). Correr `git lfs install` una vez antes de
  commitearlo.

---

## 4. Pipeline de reproducción

Orden estricto: cada paso consume lo que produjo el anterior. Todos los comandos se ejecutan **desde
`dev/`**.

```bash
cd dev
pip install -r requirements.txt          # Python 3.11+
```

| Paso | Comando | Consume | Produce |
|---|---|---|---|
| 1 | `python 01_download_and_extract.py --download` | cliente de Minecraft 1.21.4 | `data/1.21.4-con-mobs/` y `data/1.21.4-vae/` |
| 2 | `python 02_preprocess_and_dataset.py` | `data/1.21.4-vae/` | `data/tensors/` |
| 3 | `python 03_train_cvae.py` | `data/tensors/` | `data/model_save/` |
| 4 | `python 04_evaluate_model.py` | `data/model_save/` | `data/results/` |
| 5 | `python 05_export_model.py` | `data/model_save/` | `prod/model_files/` |

### Detalle del paso 1

`01_download_and_extract.py` es un **orquestador**: encadena por subprocess los dos scripts reales y
les fija los destinos dentro de `data/`.

```
01_download_and_extract.py
├── obtener_dataset.py        abre el JAR como ZIP, lee blockstates, modelos, PNG y tags
│   └── mob_heads.py          regiones de los atlas para los recortes frontales de mobs
└── preparar_dataset_vae.py   deduplica por SHA-256, reetiqueta y arma la edición final
```

Variantes de origen del cliente:

```bash
python 01_download_and_extract.py --download                  # baja el cliente oficial y lo verifica
python 01_download_and_extract.py --jar "ruta/al/1.21.4.jar"  # usa un JAR propio
python 01_download_and_extract.py                             # busca el JAR en .minecraft
```

Comportamiento a tener en cuenta:

- Si `data/1.21.4-vae/` ya existe, **aborta**. Es a propósito: los scripts nunca pisan un destino.
  Para rehacerlo, borrar la carpeta o pasar `--vae-out` con otra ruta.
- Si `data/1.21.4-con-mobs/` ya existe, **saltea la extracción** y corre solo la preparación.
- Los dos scripts subyacentes siguen siendo ejecutables por separado con sus propios flags.

El resultado esperado son **620 texturas únicas** (556 de bloques + 64 caras de mobs), con split de
501 / 58 / 61 para entrenamiento / validación / prueba. Las reglas de extracción, deduplicación y
etiquetado están en [`docs/PLAN_DATASET.md`](docs/PLAN_DATASET.md); el porqué de cada decisión, en
[`docs/ITERACION_DATASET.md`](docs/ITERACION_DATASET.md).

### Atributos de condición del CVAE

El paso 2 arma el vector de condición desde `nodes.jsonl`:

| Atributo | Forma | Nota |
|---|---|---|
| `mean_rgb` | 3 floats de 0 a 255 | color medio ponderado por alfa; **dividir por 255** para usarlo en 0–1 |
| `is_head` | bool | 64 cabezas de mobs + 14 caras de bloque con rostro central (78 positivos) |
| `is_brick` | bool | 16 caras de ladrillo con juntas en hiladas |
| `is_planks` | bool | 12 texturas de la familia de tablas |

Ojo con dónde vive cada cosa en `nodes.jsonl`: `mean_rgb` y `split` están al tope de cada registro,
pero los tres flags están **anidados en `properties`** (`registro["properties"]["is_head"]`).

El paso 2 deja en `data/tensors/` un archivo por split (`train.pt`, `val.pt`, `test.pt`) y un
`manifest.json`. Cada archivo es un diccionario con `imagenes` de forma `(N, 4, 16, 16)` en 0–1,
`condiciones` de forma `(N, 6)` —`[mean_r, mean_g, mean_b, is_head, is_brick, is_planks]`—, los `ids`
y los nombres de los campos. Son tensores y **no** objetos `TensorDataset`: `torch.load` usa
`weights_only=True` por defecto desde torch 2.6 y un `TensorDataset` pickleado no carga sin bajar esa
guarda. La función `cargar_split()` del paso 2 los lee y devuelve el `TensorDataset` armado.

Respetar **el split que ya trae el catálogo**. No re-splitear: las texturas idénticas y las variantes
de una misma especie de mob están agrupadas a propósito para que no haya fuga entre particiones.

---

## 5. Flujo de trabajo

**Se trabaja solo sobre `main`.** No hay ramas de feature ni pull requests: para un TP de cuatro
semanas con un grupo chico, el control de ramas es ceremonia que no paga. Lo que sí importa:

- **`git pull --rebase` antes de pushear.** Varias personas sobre la misma rama chocan seguido; con
  rebase el historial queda lineal en vez de lleno de merges automáticos.
- **El reparto de carpetas es estricto.** Todo el pipeline, de la extracción a la exportación del
  modelo, vive en `dev/`. En `prod/` solo va lo necesario para desplegar la app de Streamlit. Nada de
  entrenar, evaluar o preprocesar desde `prod/`.
- **El modelo exportado es el único puente `dev/` → `prod/`**, y es un binario en LFS. Re-exportarlo
  solo justo antes de desplegar, no en cada corrida de entrenamiento: si dos personas exportan a la
  vez sobre `main`, el conflicto es feo de resolver.

### Los scripts son la fuente de verdad

**Se edita el `.py`. El notebook se genera a partir del script, nunca al revés.** Un `.ipynb` es JSON
con metadata por celda: con todo el grupo pusheando a `main` sin PRs, sus conflictos son de los que
se resuelven descartando trabajo. El `.py` diffea limpio y el pipeline se corre encadenado.

Llevan notebook los **pasos 2, 3 y 4**, que son los que la cátedra pide documentados y los que tienen
algo que mostrar. Los pasos 1 y 5 no: uno es la herramienta de extracción y el otro copia archivos.

Para que el notebook generado tenga celdas con sentido y no un bloque único, los scripts se escriben
con separadores de celda del formato *percent*. **El archivo arranca con un `# %%` antes del
docstring**: sin ese marcador, la vuelta `.ipynb → .py` se lo agrega sola y te deja un diff espurio.

```python
# %%
"""
Paso N — qué hace.
"""

# %% [markdown]
# ## Carga de los tensores
# Breve explicación de lo que hace el bloque.

# %%
import torch
...
```

Generar o regenerar un notebook:

```bash
jupytext --to notebook --output notebooks/03_train_cvae.ipynb dev/03_train_cvae.py
```

Los notebooks se commitean **sin outputs** durante el desarrollo, y con outputs **solo en el commit
de cada entrega**. Para no subirlos sin querer, instalar el filtro una vez por clon:

```bash
nbstripout --install --attributes .gitattributes
```

Si editaste algo en el notebook (pasa, sobre todo en Colab), hay que volcarlo al script antes de
commitear: `jupytext --to py:percent --output dev/03_train_cvae.py notebooks/03_train_cvae.ipynb`,
revisando el diff. Un notebook que quedó adelantado al script es un bug, no un estado válido.

### Cómo se ejecutan los notebooks

Preparación, **una vez por máquina** (el kernel no viene registrado y sin él la ejecución falla):

```bash
pip install -r dev/requirements.txt
python -m ipykernel install --user --name texturas-vae --display-name "texturas-minecraft-vae"
nbstripout --install --attributes .gitattributes
```

Después, **los pasos 2 y 4 los puede generar y ejecutar un agente solo**, sin intervención: son CPU
y no dependen de Colab.

```bash
jupytext --to notebook --execute \
         --output notebooks/02_preprocess_and_dataset.ipynb \
         dev/02_preprocess_and_dataset.py
```

Eso deja el notebook con outputs reales. En Windows escupe por stderr un warning de `zmq` sobre el
event loop y otro sobre TCP sin cifrar: son ruido del kernel local, no fallas. Lo que importa es el
código de salida.

**El paso 3 no**: necesita GPU, o sea Colab, que pide sesión de navegador y login de Google. Ningún
agente lo corre por vos.

Nada se mueve a mano entre máquinas: **el repo es el medio de transporte**, no Drive. El notebook de
Colab clona desde GitHub y llama a los scripts (ver abajo). Lo único manual es, una vez por entrega,
bajar de Colab el `.ipynb` del paso 3 ya ejecutado (*File > Download .ipynb*) y dejarlo en
`notebooks/`, porque sus outputs son parte del entregable y se generaron allá.

Si no querés ni ese paso: hacé que `03_train_cvae.py` escriba sus métricas y gráficos a
`data/results/`, y que el notebook del paso 4 —que sí corre local— los muestre. Así el entregable con
outputs sale de una ejecución local y Colab queda solo como la GPU que entrena.

### Entrenamiento en Google Colab

El paso 3 corre en Colab por la GPU. El notebook ahí es un **driver**, no el lugar donde vive el
código: se clona el repo y se invocan los scripts.

```python
!git clone https://github.com/sedeverino/texturas-minecraft-vae.git
%cd texturas-minecraft-vae/dev
!python 01_download_and_extract.py --download   # o subir data/ desde Drive
!python 02_preprocess_and_dataset.py
!python 03_train_cvae.py
```

Tres cosas que muerden en Colab:

- **No instalar el `torch` pinneado.** Colab ya trae uno compilado contra su CUDA; forzar
  `torch==2.5.1` es lento y puede romper la GPU. Instalar solo lo que falte (`pillow`, y nada más si
  ya está). Los pines de `dev/requirements.txt` son para correr local.
- **El runtime se muere y se lleva `data/`.** Los checkpoints de `data/model_save/` hay que copiarlos
  a Drive o bajarlos antes de cerrar, o se pierde el entrenamiento.
- **El dataset no está en el repo** (ver la sección 3). O se corre el paso 1 con `--download`, que
  baja el cliente oficial y funciona en Colab, o se sube a Drive el `data/1.21.4-vae/` generado en
  local: son 620 PNG de 16x16, pesa poco.

### Formato de los commits

```
<area>: breve descripción de lo que se hizo
```

`area` sale de esta lista cerrada:

| area | Para qué |
|---|---|
| `setup` | Estructura del repo, dependencias, configuración, hooks |
| `dataset` | Paso 1: extracción de texturas y armado del catálogo |
| `preprocesamiento` | Paso 2: tensores de imagen y vectores de condición |
| `entrenamiento` | Paso 3: arquitectura y entrenamiento del CVAE |
| `evaluacion` | Paso 4: métricas, muestreo del latente, gráficos |
| `exportacion` | Paso 5: exportación del modelo a `prod/` |
| `app` | La app de Streamlit y su despliegue |
| `docs` | README, AGENTS.md, documentación del dataset, informe |
| `fix` | Corrección de un bug, en cualquier área |

Ejemplos:

```
dataset: agrega el recorte de cabezas de mobs
entrenamiento: entrena el CVAE con 64 dimensiones latentes
docs: documenta las reglas de deduplicacion
fix: corrige el calculo de la KL en el paso 3
app: arma la vista de interpolacion latente
```

La descripción va en castellano, en minúscula, sin punto final, y cuenta **qué se hizo** — no qué
archivo se tocó, que eso ya lo dice el diff. Si el commit necesita más contexto (una decisión, un
porqué), va en el cuerpo del mensaje, no estirando el título.

---

## 6. Convenciones al modificar el repo

- **No renombrar `obtener_dataset.py`, `preparar_dataset_vae.py` ni `mob_heads.py`.** Forman una
  cadena de imports (`preparar_dataset_vae` → `obtener_dataset` → `mob_heads`) y un módulo que
  empieza con un número no es importable en Python. Por eso quedaron sin el prefijo numérico y el
  paso 1 es un wrapper.
- Esos tres scripts vienen del repo `vae-texturas-voxel` y están **copiados sin cambios**. Si hay que
  tocarlos, dejar claro en el commit qué se cambió y por qué, para poder reconciliar con el origen.
- Los pasos 2 a 5 son **esqueletos con docstring**: el docstring describe el contrato del paso (qué
  lee, qué escribe). Mantenerlo actualizado si cambia.
- Un solo pin por dependencia en todo el repo. Hoy `Pillow==12.3.0` en `dev/` y en `prod/`. Si se
  bumpea una, bumpear la otra.
- `prod/requirements.txt` usa **torch CPU** (el `--extra-index-url` de PyTorch) porque Streamlit Cloud
  no tiene GPU. No meter ahí la rueda CUDA.
- `prod/` tiene que poder correr **solo**, sin `dev/` ni `data/`. No importar nada de `dev/` desde la
  app.
- Escribir en castellano (código, docstrings, commits, docs), como el resto del repo.
- Archivos temporales fuera del repo, no en `data/`.

### Archivos críticos: confirmar antes de publicar

`AGENTS.md`, `CLAUDE.md` y `README.md` son los archivos que orientan a todo el que llega al repo.
**Si un cambio los toca, antes de hacer `git push` hay que mostrarle al usuario el diff entre lo
publicado y lo que está por subir, y esperar su confirmación.** No se publican cambios en estos tres
archivos por iniciativa propia.

Para Claude Code esto está automatizado: el hook `PreToolUse` de
[`.claude/settings.json`](.claude/settings.json) corre
[`.claude/hooks/check-critical-docs.sh`](.claude/hooks/check-critical-docs.sh) en cada `git push`,
imprime el diff de esos tres archivos y fuerza el pedido de confirmación. Si el push no los toca, no
interrumpe.

**Otros agentes (Codex, Cursor, etc.) no ejecutan ese hook**: para ellos esta regla es la única
garantía, así que respetarla a mano. El script se puede correr suelto para ver qué mostraría:

```bash
echo '{"tool_input":{"command":"git push"}}' | bash .claude/hooks/check-critical-docs.sh
```

---

## 7. Estado actual

Hecho: estructura del repo, pasos 1 y 2 completos y verificados con su notebook, documentación del
dataset.

Pendiente, en orden: pasos 3 a 5, notebooks de los pasos 3 y 4, `prod/app.py` y `prod/utils.py`
reales, `prod/README.md`, deploy en Streamlit Cloud con la URL en el README, presentación final.
