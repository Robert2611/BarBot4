"""Generate the GUI's images in barbot/gui/asset: the brushed steel background
with the engraved logo, the checkbox images, the light icons for the dark
buttons and the edit, remove and book icons. They are committed; run this again after changing it.

    pip install pillow
    python tools/make_gui_assets.py

Light icons are made from the existing PNGs (their shape is kept, the color
replaced), so running it twice gives the same icons.
"""
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

ASSET = Path(__file__).resolve().parent.parent / "barbot" / "gui" / "asset"
WIDTH, HEIGHT = 480, 800
HEADER_HEIGHT = 124           # the steel plate behind the logo and the navigation
SCALE = 4                     # draw small images this much larger, then scale down
LIGHT = (225, 225, 225)       # icons on the dark buttons
DANGER = (230, 90, 70)        # the delete icon
BOOK = (255, 255, 255, 150)   # the set recipe mark, as dim as the text beside it
CHECKED = (215, 217, 220)     # a checked checkbox
UNCHECKED_BORDER = (150, 150, 150)
CHECK_MARK = (20, 20, 20)

LIGHT_ICONS = ["ice.png", "straw.png", "stir.png", "balance.png", "sugar.png",
               "plug-on.png", "plug-off.png"]


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    """The bundled Inter font in the given weight"""
    return ImageFont.truetype(str(ASSET / "fonts" / f"Inter-{weight}.otf"), size)


def brushed_steel(width: int, height: int, base: int, spread: int, seed: int) -> Image.Image:
    """Grey noise stretched along the rows, like brushed steel, a bit darker at the bottom"""
    rng = random.Random(seed)
    streak_width = max(2, width // 60)
    streaks = Image.new("L", (streak_width, height))
    streaks.putdata([max(0, min(255, int(128 + rng.gauss(0, 60))))
                     for _ in range(streak_width * height)])
    streaks = streaks.resize((width, height), Image.BICUBIC)
    grain = Image.new("L", (width, height))
    grain.putdata([max(0, min(255, int(128 + rng.gauss(0, 25)))) for _ in range(width * height)])
    noise = Image.blend(streaks, grain, 0.3)
    steel = noise.point(lambda v: max(0, min(255, int(base + (v - 128) * spread / 30))))
    falloff = Image.linear_gradient("L").resize((width, height)).point(lambda v: 255 - v * 45 // 255)
    steel = ImageChops.multiply(steel, falloff)
    return Image.merge("RGB", (steel, steel, steel.point(lambda v: min(255, v + 1))))


def engraved_text(image: Image.Image, center, text: str, text_font, dark, light):
    """Text cut into the metal: a light edge one pixel below the dark letters"""
    draw = ImageDraw.Draw(image)
    x, y = center
    draw.text((x, y + 1), text, font=text_font, fill=light, anchor="mm")
    draw.text((x, y), text, font=text_font, fill=dark, anchor="mm")


def make_background():
    image = brushed_steel(WIDTH, HEIGHT, base=92, spread=7, seed=3)
    image.paste(brushed_steel(WIDTH, HEADER_HEIGHT, base=122, spread=8, seed=11), (0, 0))
    draw = ImageDraw.Draw(image)
    # the edge between the header plate and the panel
    draw.line([0, HEADER_HEIGHT - 1, WIDTH, HEADER_HEIGHT - 1], fill=(30, 30, 31))
    draw.line([0, HEADER_HEIGHT, WIDTH, HEADER_HEIGHT], fill=(150, 152, 155))
    engraved_text(image, (WIDTH // 2, 34), "B A R B O T", font("Bold", 28),
                  dark=(42, 44, 47), light=(178, 180, 184))
    image.save(ASSET / "Background.png")


def make_checkbox(name: str, size: int, checked: bool):
    big = size * SCALE
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    box = [SCALE, SCALE, big - SCALE, big - SCALE]
    if checked:
        draw.rounded_rectangle(box, 7 * SCALE, fill=CHECKED)
        points = [(0.26, 0.52), (0.43, 0.69), (0.75, 0.33)]
        draw.line([(x * big, y * big) for x, y in points], fill=CHECK_MARK,
                  width=int(3.2 * SCALE), joint="curve")
    else:
        draw.rounded_rectangle(box, 7 * SCALE, fill=(0, 0, 0, 90),
                               outline=UNCHECKED_BORDER, width=2 * SCALE)
    image.resize((size, size), Image.LANCZOS).save(ASSET / name)


def recolor(name: str, color):
    """Keep the icon's shape, paint it in one color. Dark icons on a transparent
    background use their darkness as the shape, light ones their alpha."""
    image = Image.open(ASSET / name).convert("RGBA")
    red, green, blue, alpha = image.split()
    lightness = ImageChops.add(ImageChops.add(red.point(lambda v: v // 3), green.point(lambda v: v // 3)),
                               blue.point(lambda v: v // 3))
    visible = alpha.point(lambda v: 255 if v > 0 else 0)
    if visible.getbbox() and ImageStat.Stat(lightness, mask=visible).mean[0] < 128:
        darkness = lightness.point(lambda v: min(255, (255 - v) * 16 // 10))
        alpha = ImageChops.multiply(alpha, darkness)
    result = Image.new("RGBA", image.size, color + (0,))
    result.putalpha(alpha)
    result.save(ASSET / name)


def make_edit_icon(size: int = 32):
    """A pencil"""
    big = size * SCALE
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.line([(big * .22, big * .78), (big * .72, big * .28)], fill=LIGHT, width=int(big * .16))
    draw.polygon([(big * .14, big * .86), (big * .16, big * .70), (big * .30, big * .84)], fill=LIGHT)
    image.resize((size, size), Image.LANCZOS).save(ASSET / "edit.png")


def make_remove_icon(size: int = 32):
    """A waste bin"""
    big = size * SCALE
    line = int(big * .09)
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([big * .25, big * .32, big * .75, big * .86], int(big * .06),
                           outline=DANGER, width=line)
    draw.line([(big * .15, big * .24), (big * .85, big * .24)], fill=DANGER, width=line)
    draw.line([(big * .40, big * .14), (big * .60, big * .14)], fill=DANGER, width=line)
    for x in (.42, .58):
        draw.line([(big * x, big * .44), (big * x, big * .74)], fill=DANGER, width=int(line * .8))
    image.resize((size, size), Image.LANCZOS).save(ASSET / "remove.png")


def make_book_icon(size: int = 24):
    """An open book: a recipe that comes with the recipe set (B-050)"""
    big = size * SCALE
    line = int(big * .08)
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for side in (-1, 1):
        def x(v, side=side):
            return big * (.5 + side * v)
        page = [(x(0), big * .28), (x(.16), big * .19), (x(.42), big * .19),
                (x(.42), big * .78), (x(.16), big * .78), (x(0), big * .87), (x(0), big * .28)]
        draw.line(page, fill=BOOK, width=line, joint="curve")
    image.resize((size, size), Image.LANCZOS).save(ASSET / "book.png")


def main():
    make_background()
    make_checkbox("check_on.png", 30, checked=True)
    make_checkbox("check_off.png", 30, checked=False)
    for name in LIGHT_ICONS:
        recolor(name, LIGHT)
    make_edit_icon()
    make_remove_icon()
    make_book_icon()


if __name__ == "__main__":
    main()
