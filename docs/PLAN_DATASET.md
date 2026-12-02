# Dataset de texturas y grafo de bloques de Minecraft

> Documento migrado desde el repo `vae-texturas-voxel`, donde se preparó el dataset. Las rutas se adaptaron al layout de este repo: los scripts viven en `dev/` y las ediciones del dataset se generan en `data/` con el paso 1. El catálogo (`nodes.jsonl`, `node_labels.csv`, `manifest.json`) no se versiona: aparece dentro de `data/1.21.4-vae/` al correr ese paso.

## Dataset para el VAE con una muestra por textura

`data/1.21.4-vae/` conserva una fila por imagen RGBA de 16 × 16. Se agrupa por SHA-256 de los píxeles y se mantiene el split original. Se prioriza el bloque cuyo ID coincide con el nombre de la textura de origen. Cuando hay empate, se favorecen los bloques base sobre las formas derivadas y las caras directas sobre las texturas extraídas de otras geometrías. Para mobs se prioriza la variante base de la especie. Los empates restantes se resuelven por longitud del ID y luego por orden alfabético.

Para el clasificador, `labels` y `node_labels.csv` exportan las etiquetas originales del ID elegido. Por ejemplo, la textura compartida entre `oak_planks` y `oak_stairs` queda etiquetada como tablones. Si el cobre expuesto y el encerado comparten imagen, se conserva el cobre expuesto sin encerar. La etiqueta de encerado representa la convención de selección del dataset. Las propiedades curadas ausentes se tratan como desconocidas.

Para reproducir la deduplicación desde la edición combinada:

```powershell
python preparar_dataset_vae.py --out ../data/reproduccion-vae
```

## Caras de mobs

La edición combinada está en `data/1.21.4-con-mobs/`. Para reproducirla:

```powershell
python obtener_dataset.py --download --expanded --reserve-demo --mob-heads --out ../data/reproduccion-con-mobs
```

`mob_heads.py` contiene las regiones frontales de una selección de atlas vanilla. Se recorta la cara, se escala con vecino más cercano y se centra sobre un lienzo transparente RGBA de 16 × 16, conservando la proporción. Los ojos del enderman se toman de su capa propia. Las muestras son recortes planos y algunas piezas separadas del modelo, como orejas o hocicos, quedan fuera. Se registra el atlas y el rectángulo original `crop_box` en coordenadas `(izquierda, arriba, derecha, abajo)`, con los dos últimos límites exclusivos.

En `nodes.jsonl` y `node_labels.csv`, las caras llevan `sample_type=mob_head`, `part=head` y `mob=<especie>`. Las superficies de bloques llevan `sample_type=block_surface`. Los IDs de caras comienzan con `mob_head:`, y `same_mob` conecta variantes de la misma especie. Cada especie conserva todas sus variantes en una sola partición. Las caras con píxeles idénticos comparten PNG. Los splits de los bloques siguen la edición ampliada.

## Ampliación de cobertura en 1.21.4

La edición ampliada está en `data/1.21.4-superficies/`. Para reproducirla en otra carpeta:

```powershell
python obtener_dataset.py --download --expanded --reserve-demo --out ../data/reproduccion-superficies
```

1. **Capas y tintes.** Componer en orden las caras norte de cubos superpuestos con UV completas. Aplicar el color de inventario declarado en el JAR a las capas con índice de tinte. Para el césped se consulta el mapa de color con la temperatura y humedad del ítem. El resultado es una apariencia de referencia por bloque. Se guardan rutas, giros y color aplicado en `layers`.
2. **Transparencia.** Exportar los cuatro canales RGBA en todas las muestras. El vidrio conserva el canal alfa original, incluidos valores intermedios. Para paneles se selecciona el material de una cara ancha de la sección lateral. Bloque y panel pueden compartir PNG y partición. Para entrenar con transparencias, leer como RGBA y conservar alfa en el modelo o tratarlo como una máscara explícita.
3. **Modelos complejos.** Extraer un tile de material presente en una cara de un elemento. Para un modelo multipart se selecciona una parte representativa. El campo `representation` distingue una cara norte compuesta (`north_face`) de un tile fuente de superficie (`surface_tile`). En este último se conservan los píxeles del tile completo, aunque la geometría solo use una fracción. Esto sirve para generar texturas; la silueta 3D requeriría otro dataset.
4. **Auditoría.** Se verificaron 920 nodos, 556 PNG únicos y 3.717 aristas. Los 356 nodos de la edición RGB conservan sus píxeles visibles y su split. De los 1.097 IDs iniciales, 144 se excluyen por carecer de una superficie en el modelo seleccionado, 25 por animación, 7 por tinte no disponible y 1 por textura ausente. Como siguiente ampliación, los fotogramas animados podrían agruparse por bloque y partición, y los modelos especiales requerirían reglas por familia.

**Objetivo.** Obtener una imagen de referencia por bloque y un grafo de relaciones que pueda construirse sin mirar los píxeles del bloque objetivo. Esto permite reservar una textura real, ocultarla y evaluar si el contexto de sus vecinos ayuda a generarla.

## 1. Fijar la fuente

Se usa **Minecraft Java Edition 1.21.4 vanilla**, sin mods ni packs. El script lee el JAR como archivo ZIP. Puede usar una instalación existente o descargar el cliente indicado en el manifiesto oficial de Mojang. En modo descarga comprueba tamaño y SHA-1 del cliente y el SHA-1 del descriptor. En ambos modos registra el SHA-256 del JAR en el manifiesto del dataset. La extracción es local y evita depender de HTML de wikis.

Referencias de formato: [versión del juego](https://www.minecraft.net/en-us/article/minecraft-java-edition-1-21-4), [estado de un tronco](https://raw.githubusercontent.com/misode/mcmeta/1.21.4-assets/assets/minecraft/blockstates/oak_log.json), [modelo del tronco](https://raw.githubusercontent.com/misode/mcmeta/1.21.4-assets/assets/minecraft/models/block/oak_log.json), [caras del cubo base](https://raw.githubusercontent.com/misode/mcmeta/1.21.4-assets/assets/minecraft/models/block/cube.json), [tag de tablones](https://raw.githubusercontent.com/misode/mcmeta/1.21.4-data/data/minecraft/tags/block/planks.json) y [receta de tablones](https://raw.githubusercontent.com/misode/mcmeta/1.21.4-data/data/minecraft/recipe/oak_planks.json). Los ejemplos del espejo sirven para leer el formato. El recolector obtiene los datos del JAR.

## 2. Extraer imágenes y etiquetas

1. Enumerar los ID de bloque por sus archivos de estado. Elegir de forma determinista una variante sin rotación del modelo, dando preferencia al eje vertical, orientación norte y estado apagado/seco si corresponde. Los empates se resuelven por orden lexicográfico. Es una convención del dataset y puede diferir del estado inicial del juego.
2. Seguir la herencia del modelo y resolver las referencias de textura de su cara norte. Conservar solo modelos de un cubo completo con seis caras, cuya cara norte sea estática, opaca, sin tinte ni recorte, de 16 × 16 píxeles. La cara será el frente en bloques orientados al norte y el lateral en troncos verticales. Se aplican los giros de 90°, 180° o 270° definidos para la cara, como en la terracota vidriada. Se guarda el PNG RGB sin escalado ni iluminación del motor.
3. Expandir los tags oficiales de bloques, incluidos los que remiten a otros tags. Se guardan todos los tags disponibles en cada nodo. Añadir propiedades mediante reglas explícitas sobre identificadores vanilla para menas, troncos, tablones y familias teñidas. Un campo ausente significa que la regla no cubre ese bloque. Para un clasificador de propiedades curadas conviene enmascarar esos campos desconocidos.
4. Identificar imágenes por SHA-256 de sus píxeles RGB. Dos IDs que comparten textura mantienen nodos distintos y apuntan al mismo PNG. El hash asigna aproximadamente 80/10/10 a train/val/test y mantiene las copias exactas juntas. Revisar los recuentos reales tras la extracción, especialmente para familias chicas.

## 3. Construir un único grafo multirrelacional

| Tipo | Extremos y evidencia |
| --- | --- |
| `same_mineral` | Menas con el mismo mineral, p. ej., diamante sobre piedra y sobre pizarra profunda. |
| `same_substrate` | Menas sobre el mismo fondo. Las categorías iniciales son piedra, pizarra profunda y netherrack. |
| `same_wood` | Bloques de la misma especie de madera cubierta por las reglas. |
| `same_family` | Bloques de una misma familia curada, p. ej., tablones, lana o terracota vidriada. |
| `same_color` | Bloques que comparten el color nominal dentro de las familias teñidas cubiertas. |
| `has_substrate` | Mena → bloque de roca base. Ej.: `deepslate_diamond_ore → deepslate`. Se deriva de la propiedad curada `substrate`. |
| `strips_to` | Tronco, madera, tallo o hifa natural → su variante sin corteza de la misma especie, si ambos ID están en el dataset. |
| `hardens_into` | Polvo de hormigón → hormigón del mismo color, por contacto con agua. |
| `glazes_into` | Terracota teñida → terracota vidriada del mismo color, por cocción. |
| `oxidizes_to` | Cobre sin encerar → etapa inmediatamente posterior, conservando la forma. Las reglas cubren las series de bloque de cobre y cobre cortado. [Etapas de oxidación](https://www.minecraft.net/en-us/article/weathered-copper) |
| `waxes_to` | Cobre sin encerar → su variante encerada de la misma forma y etapa, en las mismas dos series. |
| `ingredient_of` | Arista dirigida ingrediente → producto si ambos son nodos del dataset. Sale de recetas shaped, shapeless, stonecutting, smelting y blasting. Se expanden alternativas y tags de **ítems**. La arista indica participación como ingrediente, incluso si la receta requiere otros ingredientes. |

Las cinco relaciones de semejanza son simétricas y se escriben una sola vez por par y tipo. Para message passing bidireccional, duplicarlas en memoria en sentido inverso. Las siete restantes conservan la dirección indicada en la tabla. Solo se emite una arista cuando ambos extremos tienen textura admitida. Cada arista tiene peso inicial 1. La evidencia identifica el atributo compartido, la regla curada o la receta. Los tags amplios, como herramienta de minado, quedan disponibles como etiquetas. Se conservan también los nodos aislados.

### Etiquetas por bloque

Cada registro tiene `labels` con propiedades como `mineral=diamond`, `substrate=deepslate` y tags del JAR con prefijo `tag=`. En las dos series de cobre se añaden `material`, `family`, `oxidation` y `coating`. Estas propiedades se conservan incluso cuando una relación carece de vecinos elegibles.

El campo `relation_labels` registra los tipos de relación que efectivamente tiene el bloque con su rol: `out:has_substrate` para la mena, `in:has_substrate` para la roca y `peer:same_mineral` para cada par de menas que comparte mineral. En `neighbors`, cada una de esas claves apunta a la lista de ID vecinos. Los nodos aislados tienen una lista de etiquetas relacionales vacía y un diccionario de vecinos vacío. Se puede consultar `edges.csv` para recuperar la evidencia de cada enlace.

Para clasificar propiedades desde píxeles, usar `labels` como objetivos. Para estudiar si la imagen predice roles del grafo, usar `relation_labels` como objetivos derivados. Si se evalúa predicción de enlaces, recalcular las etiquetas relacionales y vecinos **después** de ocultar los enlaces de prueba: ambos campos describen el grafo completo exportado. Los pares de cobre encerado y sin encerar pueden compartir PNG; son particularmente interesantes para distinguir una etiqueta del juego de lo que se puede deducir visualmente.

## 4. Preparar y correr cuando corresponda

Desde PowerShell en la carpeta del proyecto, con Python 3.11 o posterior y Pillow. Estos comandos son para la primera ejecución manual.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install Pillow
```

Elegir **una** modalidad de obtención. La primera busca automáticamente el JAR en la instalación estándar de Windows. La segunda acepta una instalación personalizada. La tercera funciona aunque el juego no esté instalado.

```powershell
.\.venv\Scripts\python.exe obtener_dataset.py
.\.venv\Scripts\python.exe obtener_dataset.py --jar "D:\Minecraft\versions\1.21.4\1.21.4.jar"
.\.venv\Scripts\python.exe obtener_dataset.py --download
```

El destino predeterminado de `obtener_dataset.py` es `dataset/<version>/`, relativo a la carpeta desde la que se ejecuta; el paso 1 del pipeline pasa `--out` apuntando a `data/`. Para otra corrida, usar `--out` con una ruta nueva. El script arma el dataset en un directorio temporal y lo mueve al destino al finalizar.

Para reproducir la partición de la demo, agregar `--reserve-demo` al comando que uses. El recolector coloca `deepslate_diamond_ore` en prueba y `diamond_ore`, `deepslate_iron_ore` y `deepslate` en entrenamiento. Si otros bloques comparten exactamente los mismos píxeles, ajusta también su partición.

| Salida | Contenido |
| --- | --- |
| `textures/*.png` | Una imagen RGB por hash de píxeles único. |
| `nodes.jsonl` | Un registro por bloque con ID vanilla sin prefijo, imagen, hash, split, propiedades, etiquetas, etiquetas relacionales, vecinos por relación y rol, estado, modelo, cara, giro y ruta original en el JAR. |
| `node_labels.csv` | Una fila por bloque y etiqueta. Columnas `block`, `kind` (`property` o `relation`) y `label`. Se puede pivotar a una matriz multietiqueta y alinear por ID con `nodes.jsonl`. |
| `edges.csv` | Columnas source, target, relation, directed (0/1), weight y evidence. Los IDs coinciden con nodes. |
| `excluded.csv` | Un motivo por estado de bloque excluido. Permite revisar el sesgo hacia cubos de cara opaca. |
| `manifest.json` | Versión, origen, huella del JAR, recuentos de nodos, PNG únicos, aristas por tipo, nodos por partición y exclusiones. |

## 5. Auditar antes de entrenar

- Abrir `manifest.json` y verificar cobertura por familia, split y relación cruzando las tablas. El script comprueba la presencia de las dos menas de diamante, los tablones de roble y tres tipos de arista esperados. Los conteos efectivos se conocen después de la corrida.
- Mirar al menos un tronco, unos tablones, una mena sobre piedra y otra sobre pizarra profunda a escala de píxel. Revisar también ejemplos de `excluded.csv`. La convención norte puede ocultar diferencias visibles solo por arriba o en otra cara.
- Comprobar que ambas menas de diamante comparten `same_mineral` y que las de diamante y hierro sobre pizarra profunda comparten `same_substrate`. Revisar una arista `ingredient_of` de tronco a tablones y su receta de respaldo.
- Para la demo, usar `--reserve-demo` **antes** de entrenar el VAE y confirmar que hay vecinos de entrenamiento de ambas relaciones. Aplicar la misma selección a cada modelo comparado. Las recoloraciones y variantes visualmente cercanas pueden cruzar el split. Para medir generalización a familias enteras, usar además una partición por familia.
- Los embeddings se calculan después. Para evaluar generación con textura oculta, construir el contexto solo con píxeles o embeddings de entrenamiento y enmascarar el nodo objetivo antes del primer paso de mensajes. Las propiedades que definen sus aristas pueden permanecer visibles si también se conocerán al generar. Comparar un modelo con propiedades frente a otro con las mismas propiedades y contexto del grafo.
- Para GSP, calcular la energía laplaciana por relación simétrica sobre embeddings del VAE base y compararla con permutaciones. Es una medición posterior al entrenamiento. Si se analiza la relación dirigida de recetas, documentar previamente cómo se tratará la dirección.
