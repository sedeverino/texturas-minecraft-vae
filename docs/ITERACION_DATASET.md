# Primera iteración del VAE de texturas

> Documento migrado desde el repo `vae-texturas-voxel`, donde se preparó el dataset. Las rutas se adaptaron al layout de este repo: los scripts viven en `dev/` y las ediciones del dataset se generan en `data/` con el paso 1. El catálogo (`nodes.jsonl`, `node_labels.csv`, `manifest.json`) no se versiona: aparece dentro de `data/1.21.4-vae/` al correr ese paso.

El objetivo del proyecto es generar texturas nuevas y evaluar si las etiquetas de los bloques ayudan a organizar el espacio latente de un VAE. En esta iteración quedó preparado el dataset, con un catálogo de etiquetas y una forma de regenerar las imágenes. El entrenamiento y la comparación de modelos son la etapa siguiente.

## De dónde salieron los datos

La fuente es el cliente oficial de **Minecraft Java Edition 1.21.4**, sin mods ni packs de recursos. El [recolector](../dev/obtener_dataset.py) abre el JAR como un ZIP y lee las definiciones de estados y modelos, las texturas PNG y los tags oficiales de bloques. Si se usa `--download`, obtiene el cliente a través del manifiesto de Mojang y verifica su tamaño y SHA-1. El manifiesto de la extracción registra también el SHA-256 del JAR para poder identificar exactamente la entrada. [Notas oficiales de la versión](https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-4)

La primera extracción se limitaba a cubos completos con una cara opaca y dio 356 bloques. Para ganar cobertura, ampliamos la regla a **una textura representativa por ID de bloque**. En un cubo se toma la cara norte. Si esa cara tiene varias capas completas superpuestas, se componen en el orden del modelo. Para el césped y las hojas con tinte se usa un color de referencia de inventario. En escaleras, puertas y otras geometrías se toma una textura de superficie referenciada por el modelo. Esa imagen conserva el material, pero puede perder la forma del bloque.

Después incorporamos 67 recortes frontales de 36 tipos de mobs. Los rectángulos se definieron a partir de los atlas originales y se revisaron visualmente. Cada recorte se escala con vecino más cercano y se centra sobre un fondo transparente, conservando su proporción. En modelos con piezas separadas, como hocicos u orejas, el recorte frontal puede dejar esas piezas fuera. [Regiones de los atlas](../dev/mob_heads.py)

## Qué quedó en el dataset

| Etapa | Bloques | Caras de mobs | Total |
| --- | ---: | ---: | ---: |
| Extracción ampliada antes de deduplicar | 920 | 67 | 987 |
| Dataset final con imágenes únicas | 556 | 64 | **620** |

Todas las muestras finales son **PNG RGBA de 16 × 16**. El canal alfa conserva los huecos de las hojas y la transparencia parcial del vidrio teñido.

## Cómo se etiquetaron las texturas

Los tags con prefijo `tag=` vienen de los archivos oficiales del juego. Por ejemplo, Minecraft incluye al roble en tablas (`tag=planks`) y a la piedra entre los bloques que se minan con pico (`tag=mineable/pickaxe`). Para el VAE también definimos atributos que describen la imagen que recibe el modelo. [Catálogo por muestra](../data/1.21.4-vae/nodes.jsonl) · [Tabla de etiquetas](../data/1.21.4-vae/node_labels.csv)

**Para el patrón de ladrillos usé una selección manual.** La revisión visual abarcó las 21 texturas únicas cuyo ID contiene `brick`. El criterio fue que en la cara de 16 × 16 se vieran juntas entre ladrillos dispuestos en hileras. Así quedaron **16 positivas** para `is_brick`, incluidas las variantes agrietadas y con musgo. Las cuatro variantes cinceladas y `prismarine_bricks` quedaron con valor `false` por el motivo que muestran en esa cara. El preparador reproduce esta selección por ID cada vez que se regenera el catálogo. [Regla de exportación](../dev/preparar_dataset_vae.py)

| Atributo | Cómo se obtuvo |
| --- | --- |
| Cabeza | `is_head` identifica 78 texturas: los 64 recortes frontales de mobs y 14 bloques con un rostro central reconocible. Revisamos las 556 superficies de bloques a la resolución que recibe el VAE. Incluimos rostros tallados y mecánicos. La calabaza común, la arena de almas con varias caras dispersas y la arenisca roja cincelada con la figura entera del Wither quedaron fuera. La selección se guarda por textura de origen para distinguir el frente de un bloque de sus otros lados. |
| Corteza | En los troncos y tallos reconocidos, el prefijo `stripped_` determina `finish=stripped`. Hay 9 pares con versión natural y pelada. Los tallos carmesí y distorsionado aportan otras 2 versiones peladas, porque sus texturas naturales son animadas y quedaron fuera de la extracción. En las demás familias este atributo no aplica. |
| Mena | El recolector descompone los IDs de 18 menas. Por ejemplo, de `deepslate_diamond_ore` obtiene `family=ore`, `mineral=diamond` y `substrate=deepslate`. |
| Tablas | `is_planks` se deriva de la familia de tablas reconocida por ID. Las 12 texturas positivas coinciden con el tag oficial `tag=planks`. |
| Color medio | Para las 620 muestras se calcula `mean_rgb` a partir del PNG. Cada canal es el promedio de sus valores de 0 a 255, ponderado por la opacidad de cada píxel. El relleno transparente de una cabeza aporta peso cero. La etiqueta de tinte, como `color=blue`, se obtiene por separado del nombre de la variante en las familias cubiertas. |

## Cuidados al preparar los datos

- **Una fila por imagen.** Agrupamos por el SHA-256 de los píxeles RGBA y quitamos 367 registros repetidos. Entre varios IDs que comparten imagen, conservamos el que coincide con el nombre de la textura de origen y, en caso de empate, priorizamos la variante base. Por ejemplo, la imagen compartida por tablones y escaleras de roble queda con las etiquetas de los tablones. Esta elección fija una etiqueta representativa. El caso del cobre encerado muestra por qué conviene elegir con cuidado qué propiedades evaluar a partir de la imagen.
- **Particiones sin duplicados exactos.** Las texturas idénticas quedaron juntas desde la asignación inicial. El dataset final tiene 501 muestras de entrenamiento, 58 de validación y 61 de prueba. Las variantes de una especie de mob quedan en una sola partición. La mena de diamante en pizarra profunda se reservó para prueba. Todavía puede haber texturas visualmente cercanas en distintas particiones, como recoloraciones. [Manifiesto final](../data/1.21.4-vae/manifest.json)
- **Cobertura explícita.** El recolector registra los IDs excluidos y el motivo. Entre los casos que quedaron afuera hay texturas animadas y modelos especiales que el extractor de superficies no cubre. El catálogo guarda la ruta de origen, el tipo de representación y, cuando corresponde, las capas, el tinte o la región del atlas.
- **Reproducción del dataset.** GitHub aloja el código y el catálogo. Los PNG se generan localmente desde el cliente oficial, de acuerdo con las condiciones de distribución de Mojang. Se verificó que una corrida desde la descarga oficial reprodujera los 620 PNG y los tres archivos del catálogo. [Pasos de reproducción](../README.md#2-generar-el-dataset-paso-1) · [EULA de Minecraft](https://www.minecraft.net/en-us/eula)

## Decisión para la próxima etapa

Exploramos un grafo con aristas de familia, mineral, sustrato y recetas. Decidimos trabajar con **etiquetas en el VAE** para concentrar la evaluación en el aporte de esa supervisión. La primera comparación será entre un VAE base y uno que también prediga propiedades desde el latente. Eso permite medir cuánto cambia la reconstrucción y si el latente acerca muestras con propiedades en común. Pedir una combinación concreta al generar es otro experimento y requeriría pasarle las etiquetas al generador.
