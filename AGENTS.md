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
| Notebooks que documenten preprocesamiento, entrenamiento y evaluación | `notebooks/` vacío |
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

Respetar **el split que ya trae el catálogo**. No re-splitear: las texturas idénticas y las variantes
de una misma especie de mob están agrupadas a propósito para que no haya fuga entre particiones.

---

## 5. Convenciones al modificar el repo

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

## 6. Estado actual

Hecho: estructura del repo, paso 1 completo y verificado, documentación del dataset.

Pendiente, en orden: pasos 2 a 5, notebooks, `prod/app.py` y `prod/utils.py` reales,
`prod/README.md`, deploy en Streamlit Cloud con la URL en el README, presentación final.
