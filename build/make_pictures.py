"""Makes the pictures for the app from a folder with hiveface, beequips, models and faces, as they come from the game.

A face is a black shape with see-through parts. In the game it gets the colour of the bee: red, blue or black.
The folder can also have equipment, badges and buffs in it, with the names that the README says.
Use: python make_pictures.py <folder>
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

RED = set("Rad Rascal Fire Rage Riley Demon Shy Precise Spicy Crimson Festive".split())
BLUE = set("Bumble Cool Bubble Bucko Frosty Diamond Ninja Buoyant Tadpole Cobalt Vicious".split())
WHITE_EYES = {"Carpenter", "Looker"}  # here the black part is white in the game, and the grey part is black
OUT = Path(__file__).resolve().parent.parent / "hivehub" / "pictures"

for kind in ("bees", "beequips", "models", "faces", "equipment", "badges", "buffs"):
    (OUT / kind).mkdir(parents=True, exist_ok=True)
for file in sorted((Path(sys.argv[1]) / "hiveface").glob("*.webp")):
    name, pixels = file.stem, np.asarray(Image.open(file).convert("RGBA")).astype(float)
    alpha = np.clip(pixels[:, :, 3] * 255 / np.percentile(pixels[:, :, 3][pixels[:, :, 3] > 0], 99), 0, 255)
    colour = np.array((255, 85, 52) if name in RED else (63, 155, 232) if name in BLUE else (24, 20, 14), float)
    white = np.clip((pixels[:, :, :3].mean(axis=2) - 34) / 70, 0, 1)  # the lighter parts, such as the white in eyes
    if name in WHITE_EYES:
        white = 1 - white
    elif name in RED or name in BLUE:
        white[:] = 0
    face = colour + (255 - colour) * white[:, :, None]
    Image.fromarray(np.dstack([face, alpha]).round().astype(np.uint8), "RGBA").save(OUT / "bees" / f"{name}.png")
for file in sorted((Path(sys.argv[1]) / "beequips").glob("*.webp")):
    Image.open(file).convert("RGBA").save(OUT / "beequips" / f"{file.stem.replace('_', ' ')}.png")
for file in sorted((Path(sys.argv[1]) / "models").glob("*_Bee.webp")):  # "Gifted_Basic_Bee" becomes "Gifted Basic"
    Image.open(file).convert("RGBA").save(OUT / "models" / f"{file.stem.removesuffix('_Bee').replace('_', ' ')}.png")
for file in sorted((Path(sys.argv[1]) / "faces").glob("*Icon.webp")):
    Image.open(file).convert("RGB").save(OUT / "faces" / f"{file.stem.removesuffix('Icon')}.png")
for kind, most in (("equipment", 98), ("badges", 120), ("buffs", 128)):  # as big as they are on the biggest screen
    for file in sorted((Path(sys.argv[1]) / kind).glob("*.*")):
        picture = Image.open(file).convert("RGBA")
        picture.thumbnail((most, most), Image.Resampling.LANCZOS)
        picture.save(OUT / kind / f"{file.stem}.png", optimize=True)
