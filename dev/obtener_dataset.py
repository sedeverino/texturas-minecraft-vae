"""Construye un dataset de Minecraft Java 1.21.4 a partir del JAR vanilla."""

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import tempfile
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from PIL import Image, ImageChops

from mob_heads import HEAD_LAYOUTS, mob_faces


VERSION = "1.21.4"
MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
MINERALS = "coal copper diamond emerald gold iron lapis redstone".split()
WOODS = "oak spruce birch jungle acacia dark_oak pale_oak mangrove cherry crimson warped bamboo".split()
DYES = "white orange magenta light_blue yellow lime pink gray light_gray cyan purple blue brown green red black".split()
COLOR_FAMILIES = "wool concrete concrete_powder terracotta glazed_terracotta".split()
OXIDATION = ("fresh", "exposed", "weathered", "oxidized")
COPPER_SERIES = {
    "copper_block": ("copper_block", "exposed_copper", "weathered_copper", "oxidized_copper"),
    "cut_copper": ("cut_copper", "exposed_cut_copper", "weathered_cut_copper", "oxidized_cut_copper"),
}
DEMO_SPLITS = {
    "deepslate_diamond_ore": "test",
    "diamond_ore": "train",
    "deepslate_iron_ore": "train",
    "deepslate": "train",
}
FACE_ROTATIONS = {
    90: Image.Transpose.ROTATE_270,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_90,
}


def download_client(destination):
    with urlopen(MANIFEST, timeout=60) as response:
        entry = next(v for v in json.load(response)["versions"] if v["id"] == VERSION)
    with urlopen(entry["url"], timeout=60) as response:
        metadata = response.read()
    if hashlib.sha1(metadata).hexdigest() != entry["sha1"]:
        raise ValueError("La firma SHA-1 del descriptor difiere del manifiesto.")
    client = json.loads(metadata)["downloads"]["client"]
    with urlopen(client["url"], timeout=120) as response, destination.open("wb") as out:
        shutil.copyfileobj(response, out)
    with destination.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha1").hexdigest()
    if destination.stat().st_size != client["size"] or digest != client["sha1"]:
        raise ValueError("La descarga del cliente está incompleta o dañada.")
    return client["url"]


def vanilla_id(value):
    if ":" not in value:
        return value
    namespace, name = value.split(":", 1)
    if namespace != "minecraft":
        raise ValueError(f"Namespace inesperado: {value}")
    return name


def json_files(names, prefix):
    return sorted(p[len(prefix):-5] for p in names if p.startswith(prefix) and p.endswith(".json"))


def tag_members(archive, names, kind):
    prefix = f"data/minecraft/tags/{kind}/"
    tags = {key: json.loads(archive.read(prefix + key + ".json"))["values"]
            for key in json_files(names, prefix)}

    @lru_cache(None)
    def expand(key):
        result = set()
        for value in tags[key]:
            name = value if isinstance(value, str) else value["id"]
            if name.startswith("#"):
                other = vanilla_id(name[1:])
                if other in tags:
                    result.update(expand(other))
                elif isinstance(value, str) or value.get("required", True):
                    raise ValueError(f"Tag requerido ausente: {other}")
            else:
                result.add(vanilla_id(name))
        return result

    return {key: expand(key) for key in tags}


def properties(block, tags):
    props = {}
    if "leaves" in tags:
        props["family"] = "leaves"
        species = block.removesuffix("_leaves")
        if species in WOODS:
            props["wood"] = species
    if block in {"glass", "tinted_glass", "glass_pane"} or block.endswith(("_stained_glass", "_stained_glass_pane")):
        props.update(material="glass", family="glass_pane" if block.endswith("_pane") else "glass")
        if "_stained_glass" in block:
            props["color"] = block.split("_stained_glass")[0]
    for mineral in MINERALS:
        for prefix, substrate in [("", "stone"), ("deepslate_", "deepslate")]:
            if block == f"{prefix}{mineral}_ore":
                props.update(family="ore", mineral=mineral, substrate=substrate)
    for name, mineral in [("nether_gold_ore", "gold"), ("nether_quartz_ore", "quartz")]:
        if block == name:
            props.update(family="ore", mineral=mineral, substrate="netherrack")
    for wood in WOODS:
        forms = ["planks", "log", "wood", "stem", "hyphae"]
        for form in forms:
            if block in {f"{wood}_{form}", f"stripped_{wood}_{form}"}:
                props.update(wood=wood, family=form, material="wood")
                if form != "planks":
                    props["finish"] = "stripped" if block.startswith("stripped_") else "natural"
    for dye in DYES:
        for family in COLOR_FAMILIES:
            if block == f"{dye}_{family}":
                props.update(color=dye, family=family)
    for family, stages in COPPER_SERIES.items():
        bare = block.removeprefix("waxed_")
        if bare in stages:
            props.update(material="copper", family=family, oxidation=OXIDATION[stages.index(bare)],
                         coating="waxed" if block.startswith("waxed_") else "unwaxed")
    return {**props, "block_tags": tags}


class Omit(Exception):
    """Modelo fuera del subconjunto documentado."""


def representative_model(state):
    candidates = []
    for variant, models in state.get("variants", {}).items():
        attrs = dict(part.split("=", 1) for part in variant.split(",") if part)
        preferred = {"axis": "y", "facing": "north", "lit": "false",
                     "powered": "false", "waterlogged": "false"}
        cost = sum(value != preferred[key] for key, value in attrs.items() if key in preferred)
        for model in models if isinstance(models, list) else [models]:
            if not model.get("x", 0) and not model.get("y", 0):
                candidates.append((cost, variant, vanilla_id(model["model"])))
    if not candidates:
        raise Omit("multipart_o_sin_variante_sin_rotacion")
    _, variant, model = min(candidates)
    return variant, model


def model_reader(archive):
    @lru_cache(None)
    def read(model):
        if model.startswith("builtin/"):
            return {}, []
        data = json.loads(archive.read(f"assets/minecraft/models/{model}.json"))
        textures, elements = read(vanilla_id(data["parent"])) if "parent" in data else ({}, [])
        return {**textures, **data.get("textures", {})}, data.get("elements", elements)
    return read


def expansion_model(state, block):
    try:
        return representative_model(state)
    except Omit:
        parts = state.get("multipart", [])
        def part_rank(pair):
            condition = pair[1].get("when", {})
            if block.endswith("glass_pane") and condition == {"north": "true"}:
                return -1
            return int(bool(condition))
        for idx, part in sorted(enumerate(parts), key=part_rank):
            spec = part["apply"]
            spec = spec[0] if isinstance(spec, list) else spec
            return f"multipart[{idx}]", vanilla_id(spec["model"])
        raise


def image_for(model_data, archive, names):
    textures, elements = model_data
    if len(elements) != 1:
        raise Omit("geometria_compuesta_o_especial")
    element = elements[0]
    if (element["from"] != [0, 0, 0] or element["to"] != [16, 16, 16]
            or "rotation" in element or len(element["faces"]) != 6):
        raise Omit("geometria_no_cubica")
    face = element["faces"]["north"]
    rotation = face.get("rotation", 0)
    if ("tintindex" in face or rotation not in {0, *FACE_ROTATIONS}
            or face.get("uv", [0, 0, 16, 16]) != [0, 0, 16, 16]):
        raise Omit("cara_con_tinte_rotacion_o_recorte")
    path, image = load_tile(face["texture"], textures, archive, names)
    if image.getchannel("A").getextrema() != (255, 255):
        raise Omit("transparencia")
    if rotation:
        image = image.transpose(FACE_ROTATIONS[rotation])
    return path, rotation, image.convert("RGB")


def load_tile(ref, textures, archive, names):
    visited = set()
    while ref.startswith("#"):
        if ref in visited or ref[1:] not in textures:
            raise Omit("textura_sin_resolver")
        visited.add(ref)
        ref = textures[ref[1:]]
    path = f"assets/minecraft/textures/{vanilla_id(ref)}.png"
    if path not in names:
        raise Omit("textura_ausente")
    if path + ".mcmeta" in names and "animation" in json.loads(archive.read(path + ".mcmeta")):
        raise Omit("animada")
    with Image.open(io.BytesIO(archive.read(path))) as source:
        if source.size != (16, 16):
            raise Omit("resolucion_distinta_de_16")
        image = source.convert("RGBA")
    return path, image


def inventory_tint(archive, names, block, index):
    path = f"assets/minecraft/items/{block}.json"
    if path not in names:
        raise Omit("sin_tinte_de_inventario")
    model = json.loads(archive.read(path))["model"]
    if vanilla_id(model["type"]) != "model":
        raise Omit("tinte_de_inventario_complejo")
    tints = model.get("tints", [])
    if index >= len(tints):
        return (255, 255, 255)
    tint = tints[index]
    kind = vanilla_id(tint["type"])
    if kind == "constant":
        return tuple((tint["value"] >> shift) & 255 for shift in (16, 8, 0))
    if kind == "grass":
        t = tint.get("temperature", 0.5)
        rain = t * tint.get("downfall", 1.0)
        with Image.open(io.BytesIO(archive.read("assets/minecraft/textures/colormap/grass.png"))) as palette:
            return palette.convert("RGB").getpixel((int((1-t)*255), int((1-rain)*255)))
    raise Omit("tinte_de_inventario_no_resuelto")


def expanded_image(block, model_data, archive, names):
    textures, elements = model_data
    # Superponer solo caras completas que ocupan exactamente el mismo plano.
    cube = bool(elements) and all(
        el["from"] == [0, 0, 0] and el["to"] == [16, 16, 16] and "rotation" not in el
        for el in elements)
    north = [el["faces"]["north"] for el in elements if "north" in el.get("faces", {})]
    if cube and north and all(f.get("uv", [0, 0, 16, 16]) == [0, 0, 16, 16] for f in north):
        faces = [("north", f) for f in north]
        kind = "north_face"
    else:
        # Una superficie del modelo: registrar su tile fuente entero, incluso si el
        # modelo usa solo una tira UV (panel, losa, escalera). No es un render 3D.
        options = [(side, face) for el in elements for side, face in el.get("faces", {}).items()]
        if not options:
            raise Omit("sin_superficie_de_modelo")
        def priority(option):
            side, face = option
            u, v, u2, v2 = face.get("uv", [0, 0, 16, 16])
            return (face["texture"] == "#pane", abs((u2-u)*(v2-v)), side == "north")
        faces = [max(options, key=priority)]
        kind = "surface_tile"
    layers = []
    image = Image.new("RGBA", (16, 16))
    for side, face in faces:
        path, tile = load_tile(face["texture"], textures, archive, names)
        rotation = face.get("rotation", 0) if kind == "north_face" else 0
        if rotation:
            tile = tile.transpose(FACE_ROTATIONS[rotation])
        tint = None
        if "tintindex" in face:
            tint = inventory_tint(archive, names, block, face["tintindex"])
            tile = ImageChops.multiply(tile, Image.new("RGBA", tile.size, (*tint, 255)))
        image = Image.alpha_composite(image, tile)
        layers.append(dict(asset=path, rotation=rotation, tint_rgb=tint))
    if image.getchannel("A").getextrema()[1] == 0:
        raise Omit("superficie_invisible")
    return layers[0]["asset"], layers[0]["rotation"], image, dict(
        representation=kind, face=faces[0][0], layers=layers)


def curated_links(block, props):
    """Produce (relación, destino, evidencia) en el sentido fuente → destino."""
    if "substrate" in props:
        yield "has_substrate", props["substrate"], "substrate=" + props["substrate"]
    if props.get("finish") == "natural":
        yield "strips_to", "stripped_" + block, "rule:strip_wood"
    if props.get("family") == "concrete_powder":
        yield "hardens_into", props["color"] + "_concrete", "rule:concrete_hydration"
    if props.get("family") == "terracotta" and "color" in props:
        yield "glazes_into", props["color"] + "_glazed_terracotta", "rule:glaze_dyed_terracotta"
    if props.get("coating") == "unwaxed":
        yield "waxes_to", "waxed_" + block, "rule:wax_copper"
        stages = COPPER_SERIES[props["family"]]
        index = stages.index(block)
        if index + 1 < len(stages):
            yield "oxidizes_to", stages[index + 1], "rule:one_oxidation_stage"


def build_edges(nodes, archive, names):
    groups = defaultdict(list)
    edges = defaultdict(set)
    for node, data in nodes.items():
        for relation, target, evidence in curated_links(node, data["properties"]):
            if target in nodes:
                edges[node, target, relation, True].add(evidence)
        keys = ("mob",) if data["properties"].get("sample_type") == "mob_head" else (
            "mineral", "substrate", "wood", "family", "color")
        for key in keys:
            if key in data["properties"]:
                groups[key, data["properties"][key]].append(node)
    for (key, value), members in groups.items():
        for left, right in combinations(sorted(members), 2):
            edges[left, right, "same_" + key, False].add(f"{key}={value}")

    item_tags = tag_members(archive, names, "item")
    prefix = "data/minecraft/recipe/"
    for recipe in json_files(names, prefix):
        data = json.loads(archive.read(prefix + recipe + ".json"))
        output = data.get("result", {})
        if not isinstance(output, dict) or "id" not in output:
            continue
        target = vanilla_id(output["id"])
        if target not in nodes:
            continue
        kind = vanilla_id(data["type"])
        if kind == "crafting_shaped":
            ingredients = data["key"].values()
        elif kind == "crafting_shapeless":
            ingredients = data["ingredients"]
        elif kind in {"stonecutting", "smelting", "blasting"}:
            ingredients = [data["ingredient"]]
        else:
            continue
        for ingredient in ingredients:
            for name in ingredient if isinstance(ingredient, list) else [ingredient]:
                sources = item_tags[vanilla_id(name[1:])] if name.startswith("#") else [vanilla_id(name)]
                for source in sources:
                    if source in nodes and source != target:
                        edges[source, target, "ingredient_of", True].add(recipe)
    return edges


def annotate_nodes(nodes, edges):
    for data in nodes.values():
        props = data["properties"]
        labels = [f"{key}={value}" for key, value in props.items() if key != "block_tags"]
        labels.extend("tag=" + tag for tag in props["block_tags"])
        data["labels"] = sorted(labels)
        data["neighbors"] = {}
    for a, b, relation, directed in sorted(edges):
        roles = ("out", "in") if directed else ("peer", "peer")
        for node, other, role in [(a, b, roles[0]), (b, a, roles[1])]:
            label = f"{role}:{relation}"
            nodes[node]["neighbors"].setdefault(label, []).append(other)
    for data in nodes.values():
        data["relation_labels"] = sorted(data["neighbors"])


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def save_texture(image, out):
    digest = hashlib.sha256(image.tobytes()).hexdigest()
    file = f"textures/{digest}.png"
    if not (out / file).exists():
        image.save(out / file)
    return digest, file


def add_mob_heads(nodes, archive, out):
    species = sorted(HEAD_LAYOUTS, key=lambda name: hashlib.sha256(name.encode()).digest())
    holdout = max(1, round(0.1 * len(species)))
    val, test = set(species[:holdout]), set(species[holdout:2 * holdout])
    for mob, variant, assets, box, tile in mob_faces(archive):
        digest, file = save_texture(tile, out)
        node_id = f"mob_head:{mob}/{variant}"
        split = "val" if mob in val else "test" if mob in test else "train"
        nodes[node_id] = dict(
            id=node_id, image=file, pixel_sha256=digest, split=split,
            properties=dict(sample_type="mob_head", part="head", mob=mob, block_tags=[]),
            variant=variant, model=None, face="front", face_rotation=0,
            representation="mob_face_crop", asset=assets[0], crop_box=box,
            layers=[dict(asset=asset, rotation=0, tint_rgb=None) for asset in assets],
        )


def build(jar, out, source, reserve_demo=False, expanded=False, include_mob_heads=False):
    with jar.open("rb") as stream:
        jar_hash = hashlib.file_digest(stream, "sha256").hexdigest()
    with ZipFile(jar) as archive:
        if json.loads(archive.read("version.json"))["id"] != VERSION:
            raise ValueError(f"Se requiere el cliente vanilla {VERSION}.")
        names = set(archive.namelist())
        tags = tag_members(archive, names, "block")
        if not tags or "planks" not in tags:
            raise ValueError("Faltan los tags de bloques esperados.")
        read_model = model_reader(archive)
        nodes, excluded = {}, []
        (out / "textures").mkdir()
        prefix = "assets/minecraft/blockstates/"
        for block in json_files(names, prefix):
            try:
                state = json.loads(archive.read(prefix + block + ".json"))
                details = {"face": "north"}
                if expanded:
                    variant, model = expansion_model(state, block)
                    path, rotation, image, details = expanded_image(block, read_model(model), archive, names)
                else:
                    variant, model = representative_model(state)
                    path, rotation, image = image_for(read_model(model), archive, names)
            except Omit as reason:
                excluded.append((block, str(reason)))
                continue
            digest, file = save_texture(image, out)
            split_hash = digest
            if expanded and image.getchannel("A").getextrema() == (255, 255):
                split_hash = hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()
            bucket = int(split_hash[:8], 16) % 100
            split = "train" if bucket < 80 else "val" if bucket < 90 else "test"
            props = properties(block, sorted(key for key, members in tags.items() if block in members))
            if include_mob_heads:
                props["sample_type"] = "block_surface"
            nodes[block] = dict(id=block, image=file, pixel_sha256=digest, split=split,
                                properties=props, variant=variant, model=model, **details,
                                face_rotation=rotation, asset=path)
        if not {"diamond_ore", "deepslate_diamond_ore", "oak_planks"} <= nodes.keys():
            raise ValueError("Falló el control de cobertura de menas y madera.")
        if include_mob_heads:
            add_mob_heads(nodes, archive, out)
        edges = build_edges(nodes, archive, names)
    if reserve_demo:
        split_by_hash = {}
        for block, split in DEMO_SPLITS.items():
            digest = nodes[block]["pixel_sha256"]
            if split_by_hash.setdefault(digest, split) != split:
                raise ValueError(f"La demo requiere splits incompatibles para la textura de {block}.")
        for data in nodes.values():
            data["split"] = split_by_hash.get(data["pixel_sha256"], data["split"])
    if include_mob_heads:
        by_hash, by_mob = {}, {}
        for node in nodes.values():
            digest, split = node["pixel_sha256"], node["split"]
            if by_hash.setdefault(digest, split) != split:
                raise ValueError(f"Textura duplicada entre particiones: {node['id']}")
            mob = node["properties"].get("mob")
            if mob and by_mob.setdefault(mob, split) != split:
                raise ValueError(f"Variantes de un mob entre particiones: {mob}")
    counts = Counter(key[2] for key in edges)
    if not counts["same_mineral"] or not counts["same_substrate"] or not counts["ingredient_of"]:
        raise ValueError("Faltan relaciones esperadas.")
    annotate_nodes(nodes, edges)
    with (out / "nodes.jsonl").open("w", encoding="utf-8") as stream:
        for node in nodes.values():
            stream.write(json.dumps(node, ensure_ascii=False) + "\n")
    write_csv(out / "edges.csv", ["source", "target", "relation", "directed", "weight", "evidence"],
              ((a, b, r, int(d), 1, "|".join(sorted(evidence)))
               for (a, b, r, d), evidence in sorted(edges.items())))
    write_csv(out / "excluded.csv", ["block", "reason"], excluded)
    write_csv(out / "node_labels.csv", ["block", "kind", "label"],
              ((node["id"], kind, label) for node in nodes.values()
               for kind, field in [("property", "labels"), ("relation", "relation_labels")]
               for label in node[field]))
    report = dict(version=VERSION, jar_sha256=jar_hash, source=source, nodes=len(nodes),
                  unique_images=len({n["image"] for n in nodes.values()}), edges=len(edges),
                  by_relation=counts, nodes_by_split=Counter(n["split"] for n in nodes.values()),
                  exclusions=Counter(reason for _, reason in excluded))
    if reserve_demo:
        report["demo_splits"] = DEMO_SPLITS
    if expanded:
        report.update(image_mode="RGBA", tint_policy="inventory", representations=Counter(
            data["representation"] for data in nodes.values()))
    if include_mob_heads:
        heads = [node for node in nodes.values() if node["representation"] == "mob_face_crop"]
        report["mob_heads"] = dict(nodes=len(heads), species=len(HEAD_LAYOUTS),
                                   unique_images=len({node["image"] for node in heads}),
                                   nodes_by_split=Counter(node["split"] for node in heads))
    (out / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--jar", type=Path, help="Cliente original instalado, leído localmente")
    source.add_argument("--download", action="store_true", help="Descargar el cliente oficial")
    parser.add_argument("--out", type=Path, default=Path("dataset") / VERSION)
    parser.add_argument("--reserve-demo", action="store_true",
                        help="Reservar la mena de diamante en pizarra profunda para prueba")
    parser.add_argument("--expanded", action="store_true",
                        help="Incluir capas, tintes de inventario y superficies RGBA de otros modelos")
    parser.add_argument("--mob-heads", action="store_true",
                        help="Agregar recortes frontales de mobs a la edición RGBA")
    args = parser.parse_args()
    if args.mob_heads and not args.expanded:
        parser.error("--mob-heads requiere --expanded para exportar todo en RGBA.")
    out = args.out.resolve()
    if out.exists():
        parser.error(f"El destino ya existe. Elegí otro con --out: {out}")
    jar = args.jar or (Path(os.environ.get("APPDATA", Path.home())) / ".minecraft" /
                       "versions" / VERSION / f"{VERSION}.jar")
    if not args.download and not jar.is_file():
        parser.error(f"No se encontró {jar}. Indicá --jar o --download.")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        origin = "local:" + jar.name
        if args.download:
            jar = Path(work) / "client.jar"
            origin = download_client(jar)
        stage = Path(work) / "dataset"
        stage.mkdir()
        build(jar, stage, origin, reserve_demo=args.reserve_demo, expanded=args.expanded,
              include_mob_heads=args.mob_heads)
        stage.rename(out)
    print(f"Dataset guardado en {out}")


if __name__ == "__main__":
    main()
