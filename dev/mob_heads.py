"""Regiones frontales curadas de los atlas de entidades de Java 1.21.4."""

import io

from PIL import Image


ATLAS_ROOT = "assets/minecraft/textures/entity/"
# Coordenadas (x, y, ancho, alto) en píxeles del atlas original.
HUMANOID = (8, 8, 8, 8)
LONG_HEAD = (8, 8, 8, 10)
HEAD_LAYOUTS = {
    "allay": ((5, 5, 5, 5), ("allay/allay",)),
    "bee": ((10, 10, 7, 7), ("bee/bee", "bee/bee_angry")),
    "blaze": (HUMANOID, ("blaze",)),
    "bogged": (HUMANOID, ("skeleton/bogged",)),
    "cat": ((5, 5, 5, 4), tuple(f"cat/{variant}" for variant in (
        "all_black", "black", "british_shorthair", "calico", "jellie", "persian",
        "ragdoll", "red", "siamese", "tabby", "white"))),
    "chicken": ((3, 3, 4, 6), ("chicken",)),
    "cow": ((6, 6, 8, 8), ("cow/cow",)),
    "creeper": (HUMANOID, ("creeper/creeper",)),
    "drowned": (HUMANOID, ("zombie/drowned",)),
    "enderman": (HUMANOID, ("enderman/enderman",)),
    "evoker": (LONG_HEAD, ("illager/evoker",)),
    "fox": ((7, 11, 8, 6), ("fox/fox", "fox/fox_sleep", "fox/snow_fox", "fox/snow_fox_sleep")),
    "ghast": ((16, 16, 16, 16), ("ghast/ghast", "ghast/ghast_shooting")),
    "husk": (HUMANOID, ("zombie/husk",)),
    "illusioner": (LONG_HEAD, ("illager/illusioner",)),
    "iron_golem": (LONG_HEAD, ("iron_golem/iron_golem",)),
    "mooshroom": ((6, 6, 8, 8), ("cow/red_mooshroom", "cow/brown_mooshroom")),
    "ocelot": ((5, 5, 5, 4), ("cat/ocelot",)),
    "panda": ((9, 15, 13, 10), tuple(f"panda/{variant}" for variant in (
        "panda", "aggressive_panda", "brown_panda", "lazy_panda", "playful_panda",
        "weak_panda", "worried_panda"))),
    "pig": (HUMANOID, ("pig/pig",)),
    "piglin": ((8, 8, 10, 8), ("piglin/piglin",)),
    "piglin_brute": ((8, 8, 10, 8), ("piglin/piglin_brute",)),
    "pillager": (LONG_HEAD, ("illager/pillager",)),
    "sheep": ((8, 8, 6, 6), ("sheep/sheep",)),
    "skeleton": (HUMANOID, ("skeleton/skeleton",)),
    "stray": (HUMANOID, ("skeleton/stray",)),
    "vex": ((5, 5, 5, 5), ("illager/vex", "illager/vex_charging")),
    "villager": (LONG_HEAD, ("villager/villager",)),
    "vindicator": (LONG_HEAD, ("illager/vindicator",)),
    "wandering_trader": (LONG_HEAD, ("wandering_trader",)),
    "witch": (LONG_HEAD, ("witch",)),
    "wither_skeleton": (HUMANOID, ("skeleton/wither_skeleton",)),
    "wolf": ((4, 4, 6, 6), tuple(f"wolf/{variant}" for variant in (
        "wolf", "wolf_ashen", "wolf_black", "wolf_chestnut", "wolf_rusty",
        "wolf_snowy", "wolf_spotted", "wolf_striped", "wolf_woods"))),
    "zombie": (HUMANOID, ("zombie/zombie",)),
    "zombie_villager": (LONG_HEAD, ("zombie_villager/zombie_villager",)),
    "zombified_piglin": ((8, 8, 10, 8), ("piglin/zombified_piglin",)),
}

FACE_OVERLAYS = {"enderman": ("enderman/enderman_eyes",)}


def crop_face(archive, asset, box):
    with Image.open(io.BytesIO(archive.read(asset))) as atlas:
        if box[2] > atlas.width or box[3] > atlas.height:
            raise ValueError(f"Recorte de cabeza fuera del atlas: {asset} {box}")
        return atlas.crop(box).convert("RGBA")


def mob_faces(archive):
    for mob, (region, textures) in HEAD_LAYOUTS.items():
        x, y, width, height = region
        box = (x, y, x + width, y + height)
        for texture in textures:
            variant = texture.rsplit("/", 1)[-1]
            asset = f"{ATLAS_ROOT}{texture}.png"
            assets = [asset, *(f"{ATLAS_ROOT}{layer}.png" for layer in FACE_OVERLAYS.get(mob, ()))]
            face = crop_face(archive, asset, box)
            for overlay in assets[1:]:
                face = Image.alpha_composite(face, crop_face(archive, overlay, box))
            if face.getchannel("A").getextrema()[1] == 0:
                raise ValueError(f"Recorte de cabeza invisible: {asset} {box}")
            scale = 16 / max(width, height)
            face = face.resize((round(width * scale), round(height * scale)), Image.Resampling.NEAREST)
            tile = Image.new("RGBA", (16, 16))
            tile.paste(face, ((16 - face.width) // 2, (16 - face.height) // 2))
            yield mob, variant, assets, box, tile
