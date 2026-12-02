"""Exporta una muestra por textura RGBA con las etiquetas de su ID canónico."""

import argparse
import hashlib
import json
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

from obtener_dataset import VERSION, write_csv


# Selección visual de las caras de bloque en el catálogo de Java 1.21.4.
# Se identifica el PNG concreto para distinguir el frente de los laterales.
CENTRAL_FACE_ASSETS = {
    f"assets/minecraft/textures/block/{name}.png" for name in (
        "carved_pumpkin", "jack_o_lantern",
        "crafter_north", "dispenser_front", "dropper_front", "observer_front",
        "chiseled_deepslate", "chiseled_nether_bricks", "chiseled_polished_blackstone",
        "chiseled_resin_bricks", "chiseled_sandstone",
        "spawner", "trial_spawner_side_active", "vault_front_on",
    )
}


def mean_rgb(image):
    """Promedia cada canal RGB de 8 bits según la opacidad del píxel."""
    red = green = blue = opacity = 0
    for r, g, b, a in image.get_flattened_data():
        red += r * a
        green += g * a
        blue += b * a
        opacity += a
    if opacity == 0:
        return None
    return [red / opacity, green / opacity, blue / opacity]


def canonical_rank(sample):
    node_id = sample["id"]
    mob = sample["properties"].get("mob")
    if mob:
        # Cuando la cara base y otra variante coinciden, elegir la base.
        return (int(sample["variant"] != mob), False, False, len(sample["variant"]), node_id)

    asset = Path(sample["asset"]).stem
    derived = node_id.startswith(("waxed_", "infested_", "potted_", "attached_", "wall_")) or node_id.endswith(
        ("_button", "_carpet", "_candle_cake", "_fence", "_fence_gate", "_head",
         "_pane", "_pressure_plate", "_slab", "_stairs", "_wall", "_wall_fan", "_wall_torch"))
    # El nombre del PNG suele identificar al bloque que presta su textura.
    match = 0 if asset == node_id else 1 if asset.startswith(node_id + "_") else 2
    return (match, derived, sample["representation"] != "north_face", len(node_id), node_id)


def export(source, destination):
    groups = defaultdict(list)
    with (source / "nodes.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            sample = json.loads(line)
            groups[sample["pixel_sha256"]].append(sample)
    if not groups:
        raise ValueError(f"No hay muestras en {source}")

    (destination / "textures").mkdir()
    samples = []
    for digest, group in groups.items():
        if len({sample["split"] for sample in group}) != 1:
            raise ValueError(f"Textura presente en varios splits: {digest}")
        file = f"textures/{digest}.png"
        if any(sample["image"] != file for sample in group):
            raise ValueError(f"Ruta de PNG incompatible con el hash: {digest}")
        with Image.open(source / file) as image:
            if (image.mode != "RGBA" or image.size != (16, 16)
                    or hashlib.sha256(image.tobytes()).hexdigest() != digest):
                raise ValueError(f"El formato o los píxeles no coinciden: {file}")
            color = mean_rgb(image)

        representative = min(group, key=canonical_rank)
        sample = {key: value for key, value in representative.items()
                  if key not in {"neighbors", "relation_labels"}}
        block_id = sample["id"]
        # Las variantes cinceladas y la prismarina muestran motivos decorativos.
        patterns = {
            "is_head": sample["properties"]["sample_type"] == "mob_head" or sample["asset"] in CENTRAL_FACE_ASSETS,
            "is_brick": (block_id == "bricks" or block_id.endswith("_bricks"))
                        and not block_id.startswith("chiseled_") and block_id != "prismarine_bricks",
            "is_planks": sample["properties"].get("family") == "planks",
        }
        sample["properties"] = {**sample["properties"], **patterns}
        sample["labels"] = sorted(sample["labels"] + [f"{key}=true" for key, present in patterns.items() if present])
        sample["mean_rgb"] = color
        samples.append(sample)
        shutil.copyfile(source / file, destination / file)

    samples.sort(key=lambda n: n["id"])
    with (destination / "nodes.jsonl").open("w", encoding="utf-8") as stream:
        for sample in samples:
            stream.write(json.dumps(sample, ensure_ascii=False) + "\n")
    write_csv(destination / "node_labels.csv", ["block", "kind", "label"],
              ((n["id"], "property", label) for n in samples for label in n["labels"]))

    source_count = sum(map(len, groups.values()))
    report = dict(
        version=VERSION, source=source.name, image_mode="RGBA", image_size=[16, 16],
        source_samples=source_count, samples=len(samples), dropped=source_count - len(samples),
        samples_by_split=Counter(n["split"] for n in samples),
        samples_by_type=Counter(n["properties"]["sample_type"] for n in samples),
        label_policy="canonical_source",
    )
    (destination / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("dataset") / f"{VERSION}-con-mobs")
    parser.add_argument("--out", type=Path, default=Path("dataset") / f"{VERSION}-vae")
    args = parser.parse_args()
    source, destination = args.source.resolve(), args.out.resolve()
    if destination.exists():
        parser.error(f"El destino ya existe: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        stage = Path(work) / "dataset"
        stage.mkdir()
        export(source, stage)
        stage.rename(destination)
    print(f"Dataset para el VAE guardado en {destination}")


if __name__ == "__main__":
    main()
