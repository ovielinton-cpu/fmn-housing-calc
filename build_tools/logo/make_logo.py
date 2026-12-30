"""Every picture with the logo, made from the drawing in logo.py. Needs Chrome (or Chromium) and Pillow:
python build_tools/logo/make_logo.py [folder of the website's repository]"""
import io, shutil, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image, ImageDraw
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import logo as L
APP = HERE.parent.parent
CHROME = next((c for c in ("google-chrome", "chromium", "chromium-browser", "chrome") if shutil.which(c)), None) or sys.exit("Chrome is needed to draw")
MIDDLE = (L.LEFT + L.WIDE / 2, L.TOP + L.WIDE / 2)


def draw(inside, wide, high=None, shield=None, at=(0.5, 0.5)):
    """A picture. shield: how wide the shield is, in parts of the picture's height; at: where its middle stands."""
    high = high or wide
    scale = shield * high / L.WIDE if shield else wide / 1024
    box = (MIDDLE[0] - at[0] * wide / scale, MIDDLE[1] - at[1] * high / scale, wide / scale, high / scale) if shield else (0, 0, 1024, 1024 * high / wide)
    big = max(1, min(4, 2048 // max(wide, high))) if max(wide, high) < 1500 else 1
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "x.html").write_text(f'<body style="margin:0;overflow:hidden;background:transparent">{L.svg(inside, box, (wide * big, high * big))}</body>')
        subprocess.run([CHROME, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1", "--default-background-color=00000000", f"--window-size={wide * big},{high * big}",
                        f"--screenshot={t}/x.png", f"file://{t}/x.html"], check=True, capture_output=True, timeout=120)
        im = Image.open(io.BytesIO((Path(t) / "x.png").read_bytes())).convert("RGBA").crop((0, 0, wide * big, high * big))
    return im.resize((wide, high), Image.LANCZOS) if big > 1 else im


def rounded(im, part=0.23):
    m = Image.new("L", (im.width * 4, im.height * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width * 4 - 1, im.height * 4 - 1), int(im.width * 4 * part), fill=255)
    out = im.convert("RGBA")
    out.putalpha(m.resize(im.size, Image.LANCZOS))
    return out


def save(im, to, **more):
    to = Path(to)
    to.parent.mkdir(parents=True, exist_ok=True)
    (im.convert("RGB") if to.suffix == ".jpg" or more.pop("flat", False) else im).save(to, **more)
    print(f"{to.relative_to(APP) if APP in to.parents else to}  {im.width} x {im.height}  {to.stat().st_size // 1024} KB")


FULL, WHITE = L.sky() + L.shield(), L.shield("#FFFFFF", None)
if __name__ == "__main__":
    # the sign on the phone. Older Flet puts the whole picture into the part that is seen, newer Flet only its middle
    save(draw(FULL, 1024), APP / "assets/icon_android.png", flat=True, optimize=True)
    save(draw(FULL, 1024), APP / "assets/icon.png", flat=True, optimize=True)
    save(draw(FULL, 1024, shield=0.393), HERE.parent / "personal/icon_android.png", flat=True, optimize=True)
    save(draw(L.shield(), 1152, shield=0.4335), APP / "assets/splash_android.png", optimize=True)
    # in the app: at the top of every page, and behind the bright look
    save(draw(FULL, 330), APP / "assets/logo_small.jpg", quality=92, optimize=True)
    wide = draw(FULL, 1536, 1185, shield=0.574, at=(0.513, 0.491))
    save(wide, APP / "assets/background.jpg", quality=88, optimize=True)
    save(wide, APP / "assets/background.png", flat=True, optimize=True)
    # notices: white, and only the shape counts
    save(draw(WHITE, 96, shield=0.875), APP / "assets/notify_icon.png", optimize=True)
    for name, size in (("mdpi", 24), ("hdpi", 36), ("xhdpi", 48), ("xxhdpi", 72), ("xxxhdpi", 96)):
        save(draw(WHITE, size, shield=0.875), HERE.parent / f"personal/android_res/drawable-{name}/ic_stat_nfh.png", optimize=True)
    # Google Play's own page
    save(draw(FULL, 512), HERE.parent / "store/icon.png", optimize=True)
    if len(sys.argv) > 1:
        web, touch = Path(sys.argv[1]), draw(FULL, 180)
        save(touch, web / "img/icon.png", flat=True, optimize=True)
        save(touch, web / "ajo/img/icon.png", flat=True, optimize=True)
        save(draw(FULL, 96), web / "ajo/img/logo.jpg", quality=88, optimize=True)
