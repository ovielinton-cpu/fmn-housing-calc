"""From the pictures that scene.py drew to the small files of the app.   python3 to_assets.py FROM TO"""
import os
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

FROM, TO = sys.argv[1], sys.argv[2]
ICONS = ["clear_day", "clear_night", "fair_day", "fair_night", "partly_day", "partly_night", "cloudy", "fog", "shower_day", "shower_night", "drizzle", "rain", "pour", "thunder", "sleet", "snow"]
total = 0


def save(im, name, quality=86):
    global total
    path = f"{TO}/weather_{name}.webp"
    im.save(path, quality=quality, alpha_quality=92, method=6)
    total += os.path.getsize(path)
    print(f"{name:14} {im.width}x{im.height}  {os.path.getsize(path)}")


def trimmed(im, edge=0.02):
    """Without the empty border, in the middle of a square."""
    box = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    im = im.crop(box)
    side = round(max(im.size) * (1 + 2 * edge))
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    out.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return out


def small(im, side):
    """Made small without dark edges: the colours are weighted with how solid they are."""
    return im.convert("RGBa").resize((side, side) if isinstance(side, int) else side, Image.LANCZOS).convert("RGBA")


for name in ICONS:
    save(small(trimmed(Image.open(f"{FROM}/icon_{name}.png").convert("RGBA")), 256), name)
for n in range(8):  # the dark side of the moon is hardly to be seen in the sky
    im = Image.open(f"{FROM}/moon_{n}.png").convert("RGBA")
    grey = im.convert("RGB").convert("L")
    seen = grey.point([round(255 * min(1, max(0.16, (v - 22) / 70))) for v in range(256)]).filter(ImageFilter.GaussianBlur(1.2))
    im.putalpha(ImageChops.multiply(im.getchannel("A"), seen))
    save(small(im, 200), f"moon_{n}", 82)
save(small(Image.open(f"{FROM}/sun.png").convert("RGBA"), 400), "sun")
for c in "abc":
    im = Image.open(f"{FROM}/cloud_{c}.png").convert("RGBA")
    save(small(im, (620, round(620 * im.height / im.width))), f"cloud_{c}", 84)
for when in ("day", "night"):
    im = Image.open(f"{FROM}/city_{when}.png").convert("RGBA")
    save(small(im, (1480, round(1480 * im.height / im.width))), f"town_{when}", 84)


def bolt(seed=12, wide=300, high=460):
    """A flash of lightning with its branches."""
    r = random.Random(seed)
    k = 2
    core, glow = Image.new("L", (wide * k, high * k), 0), Image.new("L", (wide * k, high * k), 0)

    def line(a, b, rough, thick, strong, depth):
        pts = [a, b]
        d = rough
        while d > 3:
            new = [pts[0]]
            for p, q in zip(pts, pts[1:]):
                new += [((p[0] + q[0]) / 2 + r.uniform(-d, d), (p[1] + q[1]) / 2 + r.uniform(-d, d) * .4), q]
            pts, d = new, d * .55
        for im, t, s in ((core, thick, strong), (glow, thick * 3.4, strong * .8)):
            dr = ImageDraw.Draw(im)
            n = len(pts) - 1
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                w = max(1, round(t * k * (1 - .65 * i / n)))
                dr.line([(p[0] * k, p[1] * k), (q[0] * k, q[1] * k)], fill=round(255 * s), width=w)
                dr.ellipse([q[0] * k - w / 2, q[1] * k - w / 2, q[0] * k + w / 2, q[1] * k + w / 2], fill=round(255 * s))
        if depth:
            for _ in range(3 if depth == 2 else 1):
                i = r.randrange(len(pts) // 6, len(pts) * 3 // 4)
                side = r.choice((-1, 1))
                x, y = pts[i]
                line((x, y), (x + side * r.uniform(40, 95), y + r.uniform(60, 130)), rough * .5, thick * .5, strong * .75, depth - 1)
    line((wide * .55, 6), (wide * .42, high - 12), 42, 5.2, 1.0, 2)
    glow = glow.filter(ImageFilter.GaussianBlur(9 * k))
    far = glow.filter(ImageFilter.GaussianBlur(16 * k)).point(lambda v: min(255, round(v * 1.5)))
    alpha = ImageChops.lighter(core.filter(ImageFilter.GaussianBlur(.8)), ImageChops.lighter(glow.point(lambda v: round(min(255, v * 1.5) * .8)), far))
    white = core.filter(ImageFilter.GaussianBlur(1.6 * k)).point(lambda v: min(255, v * 2))
    rgb = Image.composite(Image.new("RGB", core.size, (255, 255, 255)), Image.new("RGB", core.size, (176, 160, 255)), white)
    rgb.putalpha(alpha)
    return small(rgb, (wide, high))


save(bolt(), "bolt", 88)
print("together", total)
