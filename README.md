# Texturas Minecraft VAE 🧱

Generación de texturas de Minecraft mediante un **Variational Autoencoder condicional (CVAE)**.

Trabajo Práctico Integrador — Redes Neuronales Profundas · UTN Facultad Regional Mendoza

---

## Objetivo del proyecto

Generar texturas de Minecraft mediante un Variational Autoencoder condicional para la materia
Redes Neuronales Profundas de la UTN FRM.

El modelo aprende la distribución latente de las texturas originales del juego (bloques e ítems de
16x16 píxeles) y, condicionado por la categoría de la textura, permite **muestrear texturas nuevas**
que no existen en el dataset original pero mantienen el estilo visual de Minecraft.

A diferencia de un autoencoder clásico, el VAE aprende un espacio latente continuo y regularizado
(vía el término KL), lo que habilita:

- **Generación condicional:** pedirle al decoder una textura de una categoría concreta (piedra,
  madera, hoja, mineral, etc.) a partir de ruido muestreado del prior.
- **Interpolación:** recorrer el espacio latente entre dos texturas y obtener transiciones suaves.
- **Reconstrucción:** comprimir una textura existente y reconstruirla desde su representación latente.

El entregable incluye el pipeline de entrenamiento reproducible y una aplicación web para
interactuar con el modelo entrenado.

---

## Estructura del proyecto

```
texturas-minecraft-vae/
│
├── dev/                            # Pipeline de entrenamiento (scripts Python)
│   ├── 01_download_and_extract.py      # Extrae las texturas desde los assets de Minecraft
│   ├── 02_preprocess_and_dataset.py    # Normaliza a 16x16 RGBA, etiqueta condiciones, genera tensores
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
│   ├── textures/                       # Texturas crudas extraídas de los assets
│   ├── dataset.npz                     # Dataset consolidado (imágenes + etiquetas)
│   ├── tensors/                        # TensorDatasets para PyTorch
│   ├── model_save/                     # Checkpoint del modelo tras el entrenamiento
│   └── results/                        # Métricas y gráficos de evaluación
│
└── docs/                           # Documentación del proyecto (informe y presentación)
```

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

## Cómo reproducir el entrenamiento

### 1. Instalar dependencias

```bash
cd dev
pip install -r requirements.txt
```

### 2. Ejecutar el pipeline

```bash
# Desde la carpeta dev/
python 01_download_and_extract.py     # Extrae las texturas de los assets
python 02_preprocess_and_dataset.py   # Preprocesa y genera los TensorDatasets
python 03_train_cvae.py               # Entrena el CVAE
python 04_evaluate_model.py           # Evalúa y guarda métricas y muestras
python 05_export_model.py             # Copia el modelo a prod/model_files/
```

Cada script puede ejecutarse también como notebook desde `notebooks/`.

---

## Tecnologías

| Componente | Tecnología |
|---|---|
| Modelo | Variational Autoencoder condicional (CVAE) convolucional |
| Framework de entrenamiento | PyTorch 2.5 |
| Interfaz web | Streamlit 1.41 |
| Dataset | Texturas de bloques e ítems de Minecraft (16x16 RGBA) |

---

## Estado

🚧 Proyecto en desarrollo. Los scripts de `dev/` y la app de `prod/` están como esqueleto;
las métricas y resultados se completan a medida que avanza el entrenamiento.
