"""Rain and snow that fall for ever: small moving pictures that begin again without a seam. Own work.
   python3 make_moving.py OUTFOLDER"""
import math
import random
import sys

from PIL import Image, ImageDraw, ImageFilter

OUT = sys.argv[1]
S = 3  # drawn larger, then made small


def rain(name, drops, wide=320, high=380, frames=24, ms=40, seed=3, lean=0.20):
    """drops: [(how many, how long, how thick, how strong, how often in one round), ...]"""
    r, all_ = random.Random(seed), []
    for many, long, thick, strong, times in drops:
        for k in range(many):
            all_.append((wide * (k + r.random()) / many * 1.25, r.random(), long * r.uniform(.8, 1.2), thick, strong * r.uniform(.7, 1), times))
    out = []
    for f in range(frames):
        im = Image.new("L", (wide * S // 2, high * S // 2), 0)
        d = ImageDraw.Draw(im)
        for x0, late, long, thick, strong, times in all_:
            p = (f / frames * times + late) % 1
            y = -long + p * (high + 2 * long)
            x = x0 - lean * y
            n = 7
            for j in range(n):  # thin and faint at the top, bright at the bottom
                a, b = y - long * (1 - j / n), y - long * (1 - (j + 1) / n)
                d.line([((x + lean * (y - a)) * S / 2, a * S / 2), ((x + lean * (y - b)) * S / 2, b * S / 2)], fill=round(255 * strong * ((j + 1) / n) ** 1.6), width=max(1, round(thick * S / 2 * (.55 + .45 * (j + 1) / n))))
        im = im.filter(ImageFilter.GaussianBlur(.7)).resize((wide, high), Image.LANCZOS)
        rgba = Image.new("RGBA", (wide, high), (214, 232, 255, 0))
        rgba.putalpha(im)
        out.append(rgba)
    save(name, out, ms, 46)


def snow(name, many=46, wide=300, high=330, frames=44, ms=75, seed=4):
    r, all_ = random.Random(seed), []
    for k in range(many):
        size = r.choice((1.6, 2.1, 2.8, 3.8, 5.0))
        all_.append((wide * (k + r.random()) / many, r.random(), size, r.uniform(4, 12), r.random() * 6.28, r.choice((1, 1, 2)) if size > 2.5 else 1))
    out = []
    for f in range(frames):
        im = Image.new("L", (wide * S, high * S), 0)
        d = ImageDraw.Draw(im)
        for x0, late, size, sway, turn, times in all_:
            p = (f / frames * times + late) % 1
            y, x = -size * 2 + p * (high + 4 * size), (x0 + sway * math.sin(2 * math.pi * p + turn)) % wide
            d.ellipse([(x - size) * S, (y - size) * S, (x + size) * S, (y + size) * S], fill=round(255 * (.55 + .09 * size)))
        im = im.resize((wide, high), Image.LANCZOS).filter(ImageFilter.GaussianBlur(.5))
        rgba = Image.new("RGBA", (wide, high), (255, 255, 255, 0))
        rgba.putalpha(im)
        out.append(rgba)
    save(name, out, ms, 46)


def save(name, pictures, ms, quality):
    path = f"{OUT}/{name}.webp"
    pictures[0].save(path, save_all=True, append_images=pictures[1:], duration=ms, loop=0, quality=quality, alpha_quality=60, method=6, minimize_size=True)
    pictures[0].save(f"{OUT}/{name}_still.webp", quality=60, alpha_quality=70, method=6)
    import os
    print(name, os.path.getsize(path), os.path.getsize(f"{OUT}/{name}_still.webp"))


rain("weather_falls", [(26, 50, 2.2, .85, 2), (30, 30, 1.3, .5, 1)])
snow("weather_snows")
