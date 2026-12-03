# Texturas Minecraft VAE 🧱

Generación de texturas de Minecraft mediante un **Variational Autoencoder condicional (CVAE)**.

Trabajo Práctico Integrador — Redes Neuronales Profundas · UTN Facultad Regional Mendoza

> ¿Vas a trabajar sobre el repo? Leé primero **[AGENTS.md](AGENTS.md)**: restricciones del dataset,
> pipeline de reproducción y convenciones del proyecto.

---

## Objetivo del proyecto

Generar texturas de Minecraft mediante un Variational Autoencoder condicional para la materia
Redes Neuronales Profundas de la UTN FRM.

El modelo aprende la distribución latente de las texturas originales del juego (bloques y caras de
mobs de 16x16 píxeles RGBA) y, condicionado por atributos de la textura, permite **muestrear
texturas nuevas** que no existen en el dataset original pero mantienen el estilo visual de Minecraft.

A diferencia de un autoencoder clásico, el VAE aprende un espacio latente continuo y regularizado
(vía el término KL), lo que habilita:

- **Generación condicional:** pedirle al decoder una textura con atributos concretos (color medio,
  rostro, patrón de ladrillos o de tablas) a partir de ruido muestreado del prior.
- **Interpolación:** recorrer el espacio latente entre dos texturas y obtener transiciones suaves.
- **Reconstrucción:** comprimir una textura existente y reconstruirla desde su representación latente.

El entregable incluye el pipeline reproducible —desde la extracción de las texturas del cliente del
juego hasta el modelo entrenado— y una aplicación web para interactuar con el modelo.

---

## El dataset

Las muestras son PNG RGBA de 16x16 extraídos del cliente de **Minecraft Java Edition 1.21.4**:
texturas de bloques y recortes frontales de cabezas de mobs. Los PNG se obtienen **localmente** del
cliente del juego, de acuerdo con las condiciones de distribución de Mojang, por lo que el dataset
no se versiona en este repo: se regenera con el paso 1.

El [plan del dataset](docs/PLAN_DATASET.md) documenta las reglas de extracción, deduplicación y
etiquetado. La [nota de la iteración](docs/ITERACION_DATASET.md) explica de dónde salen las muestras,
cómo se prepararon y qué decisiones se tomaron para el VAE.

Cada muestra conserva las etiquetas de su bloque o mob de referencia, su partición
(entrenamiento / validación / prueba) y el hash SHA-256 de sus píxeles. Los atributos que sirven
como **condición del VAE** son:

| Atributo | Descripción |
|---|---|
| `mean_rgb` | Color medio ponderado por alfa, tres valores de 0 a 255 (dividir por 255 para usarlo en 0–1) |
| `is_head` | Recortes de cabezas de mobs y caras de bloques con un rostro central visible |
| `is_brick` | Caras de ladrillos con juntas en hiladas (incluye agrietados y con musgo) |
| `is_planks` | Texturas de la familia de tablas (incluida la de bambú) |

> Proyecto académico independiente. Minecraft es una marca de sus titulares. Proyecto no oficial,
> sin afiliación ni aprobación de Mojang o Microsoft.
> [EULA de Minecraft](https://www.minecraft.net/en-us/eula) ·
> [Directrices de uso](https://www.minecraft.net/en-us/usage-guidelines)

---

## Estructura del proyecto

```
texturas-minecraft-vae/
│
├── dev/                            # Pipeline de entrenamiento (scripts Python)
│   ├── 01_download_and_extract.py      # Paso 1: orquesta la extracción del dataset
│   │   ├── obtener_dataset.py          #   extrae bloques y caras de mobs del cliente
│   │   ├── mob_heads.py                #   recortes frontales de cabezas de mobs
│   │   └── preparar_dataset_vae.py     #   deduplica, reetiqueta y arma la edición final
│   ├── 02_preprocess_and_dataset.py    # Tensores de imagen + vectores de condición
│   ├── 03_train_cvae.py                # Entrenamiento del Conditional VAE
│   ├── 04_evaluate_model.py            # Métricas, muestreo del latente y grillas generadas
│   ├── 05_export_model.py              # Exporta el modelo entrenado a prod/model_files/
│   └── requirements.txt                # Dependencias del pipeline
│
├── notebooks/                      # Versión notebook de cada paso del pipeline
│
├── prod/                           # Aplicación web lista para desplegar
│   ├── app.py                          # App Streamlit (generación, interpolación, reconstrucción)
│   ├── utils.py                        # Carga del modelo, muestreo y utilidades de imagen
│   ├── model_files/                    # Modelo y configuración exportados
│   └── requirements.txt                # Dependencias de producción
│
├── data/                           # Datos generados por el pipeline (no versionados en git)
│   ├── 1.21.4-con-mobs/                # Edición RGBA cruda recién extraída
│   ├── 1.21.4-vae/                     # Edición final: textures/, nodes.jsonl,
│   │                                   #   node_labels.csv, manifest.json
│   ├── tensors/                        # TensorDatasets para PyTorch
│   ├── model_save/                     # Checkpoint del modelo tras el entrenamiento
│   └── results/                        # Métricas y gráficos de evaluación
│
├── AGENTS.md                       # Guía y restricciones para trabajar sobre el repo
│
└── docs/                           # Documentación del proyecto
    ├── PLAN_DATASET.md                 # Reglas de extracción, deduplicación y etiquetado
    └── ITERACION_DATASET.md            # Nota de la iteración en que se preparó el dataset
```

---

## Cómo reproducir el pipeline

### 1. Instalar dependencias

Requiere Python 3.11 o posterior.

```bash
cd dev
pip install -r requirements.txt
```

### 2. Generar el dataset (paso 1)

```bash
# Descargando el cliente oficial
python 01_download_and_extract.py --download

# O usando un JAR de Java Edition 1.21.4 que ya tengas
python 01_download_and_extract.py --jar "ruta/al/1.21.4.jar"
```

Sin `--download` ni `--jar` se busca el JAR ya instalado en `.minecraft`. El script deja la edición
cruda en `data/1.21.4-con-mobs/` y la edición final para el VAE en `data/1.21.4-vae/`. Si la cruda
ya existe se saltea la extracción y corre solo la preparación.

Los dos scripts subyacentes también se pueden ejecutar por separado, con sus propios destinos:

```bash
python obtener_dataset.py --download --expanded --reserve-demo --mob-heads --out ../data/1.21.4-con-mobs
python preparar_dataset_vae.py --source ../data/1.21.4-con-mobs --out ../data/1.21.4-vae
```

### 3. Entrenar y evaluar (pasos 2 a 5)

```bash
# Desde la carpeta dev/
python 02_preprocess_and_dataset.py   # Tensores de imagen y de condición
python 03_train_cvae.py               # Entrena el CVAE
python 04_evaluate_model.py           # Evalúa y guarda métricas y muestras
python 05_export_model.py             # Copia el modelo a prod/model_files/
```

Los pasos 2, 3 y 4 pueden ejecutarse también como notebook desde `notebooks/`. Los pasos 1 y 5 no
llevan notebook: uno es la herramienta de extracción y el otro copia archivos.

---

## Cómo ejecutar la app web

> Solo necesitás la carpeta `prod/`, con el modelo ya exportado en `prod/model_files/`.

```bash
cd prod
pip install -r requirements.txt
streamlit run app.py
```

La app queda disponible en `http://localhost:8501`.

---

## Tecnologías

| Componente | Tecnología |
|---|---|
| Modelo | Variational Autoencoder condicional (CVAE) convolucional |
| Framework de entrenamiento | PyTorch 2.5 |
| Extracción del dataset | Pillow 12.3 + librería estándar (`zipfile`, `hashlib`, `json`) |
| Interfaz web | Streamlit 1.41 |
| Dataset | Texturas de bloques y caras de mobs de Minecraft Java Edition 1.21.4 (16x16 RGBA) |

---

## Estado

🚧 Proyecto en desarrollo. Qué paso está hecho y qué falta se lleva en un solo lugar, para que no se
desincronice: **[AGENTS.md, sección 7](AGENTS.md#7-estado-actual)**.
