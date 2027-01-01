"""The weather pictures of the app, modelled and lit in Blender (Cycles). Own work, nothing from a collection.
   python scene.py NAME [NAME ...] [--size 512] [--samples 96] [--out FOLDER]     (Python with the module bpy)
   Then to_assets.py makes the small files of them; make_moving.py draws the rain and the snow."""
import math
import random
import sys

import bpy
from mathutils import Vector

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]


def option(name, otherwise):
    return type(otherwise)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else otherwise


SIZE, SAMPLES = option("--size", 512), option("--samples", 96)
if "--size" in sys.argv:
    ARGS = [a for a in ARGS if a not in (str(SIZE), str(SAMPLES))]
OUT = option("--out", "out").rstrip("/") + "/"
ARGS = [a for a in ARGS if a + "/" != OUT]


def fresh(wide=1.0, high=1.0, view="Standard"):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device, s.cycles.samples = "CPU", SAMPLES
    s.cycles.use_denoising, s.cycles.denoiser = True, "OPENIMAGEDENOISE"
    s.cycles.max_bounces, s.cycles.transparent_max_bounces = 6, 8
    s.render.film_transparent = True
    s.render.resolution_x, s.render.resolution_y = round(SIZE * wide), round(SIZE * high)
    s.render.image_settings.file_format, s.render.image_settings.color_mode = "PNG", "RGBA"
    try:
        s.view_settings.view_transform = view
    except TypeError:
        s.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("w")
    s.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.46, 0.44, 0.72, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    return s


def camera(width, x=0.0, z=0.0, tilt=7.0):
    """Looks along +y at the middle of the picture; width: how much of the world it sees."""
    c = bpy.data.cameras.new("c")
    o = bpy.data.objects.new("c", c)
    bpy.context.collection.objects.link(o)
    c.type, c.ortho_scale = "ORTHO", width
    far, a = 20, math.radians(tilt)
    o.location = (x, -far * math.cos(a), z + far * math.sin(a))
    o.rotation_euler = (math.radians(90) - a, 0, 0)
    bpy.context.scene.camera = o


def light(where, energy, colour, size=4.0, to=(0, 0, 0)):
    d = bpy.data.lights.new("l", "AREA")
    d.energy, d.color, d.size = energy, colour, size
    o = bpy.data.objects.new("l", d)
    bpy.context.collection.objects.link(o)
    o.location = where
    o.rotation_euler = (Vector(to) - Vector(where)).to_track_quat("-Z", "Y").to_euler()
    return o


def lights(power=1.0, warm=(1.0, 0.93, 0.82), rim=(0.55, 0.45, 1.0)):
    light((-5, -6, 7), 800 * power, warm, 4)
    light((6, -3, 2), 170 * power, (0.62, 0.72, 1.0), 5)
    light((3.5, 5, 4), 480 * power, rim, 3)
    light((-4, 5, -2), 150 * power, (0.3, 0.85, 1.0), 4)


def material(name, colour, rough=0.55, glow=0.0, soft=0.0, coat=0.0, through=0.0, metal=0.0, glow_colour=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*colour, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if soft:
        p.inputs["Subsurface Weight"].default_value = soft
        p.inputs["Subsurface Radius"].default_value = (0.5, 0.4, 0.6)
        p.inputs["Subsurface Scale"].default_value = 0.5
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.12
    if through:
        p.inputs["Transmission Weight"].default_value = through
        p.inputs["IOR"].default_value = 1.25
    if glow:
        p.inputs["Emission Color"].default_value = (*(glow_colour or colour), 1)
        p.inputs["Emission Strength"].default_value = glow
    return m


def smooth(o):
    for f in o.data.polygons:
        f.use_smooth = True


def ball(where, r, m, squash=(1, 1, 1), fine=5):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=fine, radius=r, location=where)
    o = bpy.context.object
    o.scale = squash
    o.data.materials.append(m)
    smooth(o)
    return o


CLOUDS = {  # (x, y, z, radius): the puffs of each cloud, about 3 wide
    "a": [(-1.05, 0, -0.12, .5), (-.55, .05, .22, .66), (.12, 0, .46, .82), (.78, .05, .12, .62), (1.18, 0, -.16, .44), (-.1, -.28, -.1, .62), (.5, -.25, -.14, .55), (-.68, -.22, -.18, .46)],
    "b": [(-1.2, 0, -.1, .42), (-.72, .04, .1, .56), (-.15, 0, .34, .66), (.45, .04, .26, .7), (1.0, 0, 0, .54), (1.4, 0, -.18, .34), (.1, -.24, -.14, .55), (-.55, -.2, -.18, .42), (.8, -.2, -.18, .4)],
    "c": [(-.8, 0, -.1, .46), (-.3, .05, .2, .62), (.32, 0, .16, .58), (.82, 0, -.12, .42), (0, -.22, -.14, .5)]}


def cloud(shape, m, where=(0, 0, 0), size=1.0, flat=-0.52):
    """Puffs that have grown together, with a flat underside."""
    parts = []
    for x, y, z, r in CLOUDS[shape]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=r, location=(x, y, z))
        parts.append(bpy.context.object)
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    r = o.modifiers.new("r", "REMESH")
    r.mode, r.voxel_size = "VOXEL", 0.035
    s = o.modifiers.new("s", "SMOOTH")
    s.factor, s.iterations = 0.5, 14
    bpy.ops.object.convert(target="MESH")
    o = bpy.context.object
    for v in o.data.vertices:  # the underside: pressed flat, with a round edge
        if v.co.z < flat + 0.22:
            d = flat + 0.22 - v.co.z
            v.co.z = flat + 0.22 - 0.22 * (1 - math.exp(-d / 0.22))
    s = o.modifiers.new("s", "SMOOTH")
    s.factor, s.iterations = 0.5, 6
    smooth(o)
    o.data.materials.clear()
    o.data.materials.append(m)
    o.location, o.scale = where, (size, size, size)
    bpy.ops.object.select_all(action="DESELECT")
    return o


WHITE = dict(colour=(0.93, 0.94, 1.0), rough=0.75, soft=0.25)
GREY = dict(colour=(0.50, 0.54, 0.70), rough=0.75, soft=0.15)
DARK = dict(colour=(0.20, 0.20, 0.34), rough=0.7, soft=0.1)


def sun(where=(0, 0, 0), r=1.0):
    return ball(where, r, material("sun", (1.0, 0.42, 0.01), 0.42, glow=0.42, soft=0.0, coat=0.35, glow_colour=(1.0, 0.36, 0.0)))


def rays(where, r, many=10, long=.30, thick=.085, gap=.20, turn=0.0):
    """Around the sun of the small pictures, so that nobody takes it for an orange."""
    m = material("ray", (1.0, 0.60, 0.03), 0.4, glow=0.5, coat=0.35, glow_colour=(1.0, 0.52, 0.0))
    for k in range(many):
        a = 2 * math.pi * k / many + turn
        for t in range(2):
            d = r + gap + thick + t * long
            ball((where[0] + d * math.sin(a), where[1], where[2] + d * math.cos(a)), thick, m, fine=4)
        d = r + gap + thick + long / 2
        bpy.ops.mesh.primitive_cylinder_add(radius=thick, depth=long, vertices=32, location=(where[0] + d * math.sin(a), where[1], where[2] + d * math.cos(a)), rotation=(0, a, 0))
        smooth(bpy.context.object)
        bpy.context.object.data.materials.append(m)


def outline(points, thick, m, bevel=0.05, name="x"):
    """A flat shape with thickness and round edges."""
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions, c.fill_mode, c.extrude, c.bevel_depth, c.bevel_resolution = "2D", "BOTH", thick / 2, bevel, 5
    s = c.splines.new("POLY")
    s.points.add(len(points) - 1)
    for p, (x, y) in zip(s.points, points):
        p.co = (x, y, 0, 1)
    s.use_cyclic_u = True
    o = bpy.data.objects.new(name, c)
    bpy.context.collection.objects.link(o)
    o.rotation_euler = (math.radians(90), 0, 0)
    c.materials.append(m)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.convert(target="MESH")
    o = bpy.context.object
    o.select_set(False)
    return o


def crescent(where=(0, 0, 0), r=1.0, turn=-25):
    """A moon as children draw it."""
    pts, n = [], 64
    big, small, shift = r, r * 0.80, r * 0.47
    x0 = (big * big - small * small + shift * shift) / (2 * shift)
    y0 = math.sqrt(max(0, big * big - x0 * x0))
    a0, b0 = math.atan2(y0, x0), math.atan2(y0, x0 - shift)
    for k in range(n + 1):
        a = a0 + (2 * math.pi - 2 * a0) * k / n
        pts.append((big * math.cos(a), big * math.sin(a)))
    for k in range(1, n):
        b = (2 * math.pi - b0) - (2 * math.pi - 2 * b0) * k / n
        pts.append((shift + small * math.cos(b), small * math.sin(b)))
    o = outline(pts, 0.34 * r, material("moon", (1.0, 0.72, 0.28), 0.42, glow=0.22, soft=0.0, coat=0.35, glow_colour=(1.0, 0.62, 0.2)), 0.11 * r, "moon")
    smooth(o)
    o.location = where
    o.rotation_euler = (math.radians(90), math.radians(turn), 0)
    return o


def drop(where, size=1.0, lean=14, m=None):
    m = m or bpy.data.materials.get("drop") or material("drop", (0.05, 0.34, 1.0), 0.12, glow=0.22, coat=1.0, glow_colour=(0.03, 0.3, 1.0))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=28, radius=0.17, location=(0, 0, 0))
    o = bpy.context.object
    for v in o.data.vertices:
        if v.co.z > 0:
            t = v.co.z / 0.17
            v.co.x *= (1 - t * 0.72) if t < 1 else 0.28
            v.co.y *= (1 - t * 0.72) if t < 1 else 0.28
            v.co.z = 0.17 * (t + 1.55 * t * t)
    smooth(o)
    o.data.materials.append(m)
    o.location, o.scale, o.rotation_euler = where, (size, size, size), (0, math.radians(lean), 0)
    return o


def bolt(where=(0, 0, 0), size=1.0):
    pts = [(0.16, 1.0), (-0.52, -0.10), (-0.08, -0.10), (-0.30, -1.0), (0.54, 0.22), (0.08, 0.22), (0.42, 1.0)]
    o = outline(pts, 0.16, material("bolt", (1.0, 0.50, 0.0), 0.3, glow=0.55, coat=0.5, glow_colour=(1.0, 0.46, 0.0)), 0.07, "bolt")
    o.location, o.scale = where, (size, size, size)
    return o


def flake(where, size=1.0, turn=0):
    m = bpy.data.materials.get("flake") or material("flake", (0.90, 0.97, 1.0), 0.3, glow=0.3, coat=0.5, glow_colour=(0.6, 0.85, 1.0))
    parts = []

    def rod(x, z, angle, long, thick):
        bpy.ops.mesh.primitive_cylinder_add(radius=thick, depth=long, vertices=18, location=(x, 0, z), rotation=(0, angle, 0))
        parts.append(bpy.context.object)
        for s in (-1, 1):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=thick, segments=18, ring_count=12, location=(x + s * long / 2 * math.sin(angle), 0, z + s * long / 2 * math.cos(angle)))
            parts.append(bpy.context.object)
    for k in range(3):
        rod(0, 0, math.radians(60 * k + turn), 0.50, 0.036)
    for k in range(6):
        a = math.radians(60 * k + turn)
        for s in (-1, 1):
            b = a + s * math.radians(52)
            x, z = 0.155 * math.sin(a) + 0.055 * math.sin(b), 0.155 * math.cos(a) + 0.055 * math.cos(b)
            rod(x, z, b, 0.11, 0.028)
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    o.data.materials.clear()
    o.data.materials.append(m)
    smooth(o)
    o.location, o.scale = where, (size, size, size)
    bpy.ops.object.select_all(action="DESELECT")
    return o


def bar(where, long, m, r=0.1):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=long, vertices=40, location=where, rotation=(0, math.radians(90), 0))
    smooth(bpy.context.object)
    bpy.context.object.data.materials.append(m)
    for s in (-1, 1):
        ball((where[0] + s * long / 2, where[1], where[2]), r, m, fine=4)


def save(name):
    bpy.context.scene.render.filepath = OUT + name + ".png"
    bpy.ops.render.render(write_still=True)
    print("saved", name, flush=True)


# ---------------------------------------------------------------- the small pictures: 3.5 x 3.5 of the world
def icon(name):
    fresh()
    camera(3.5)
    night = name.endswith("_night")
    what = name.rsplit("_", 1)[0] if name.endswith(("_day", "_night")) else name
    lights(0.9 if what in ("rain", "pour", "thunder") else 1.0)
    white, grey, dark = material("white", **WHITE), material("grey", **GREY), material("dark", **DARK)

    def lamp(x, z, r, y=1.3):
        if night:
            return crescent((x, y, z), r)
        sun((x, y, z), r * .68)
        rays((x, y, z), r * .68, long=.24 * r, thick=.088 * r, gap=.13 * r)
    if what == "clear":
        lamp(0.06 if night else 0, 0, 1.24 if night else 1.40, 0)
    elif what == "fair":
        lamp(-.22 if night else -.28, .3 if night else .20, 1.06 if night else 1.06)
        cloud("c", white, (.62, -.2, -.62), .84)
    elif what == "partly":
        lamp(.60 if night else .56, .56 if night else .48, .80 if night else .84)
        cloud("a", white, (-.14, -.2, -.28), 1.02)
    elif what == "cloudy":
        cloud("b", grey, (.34, 1.4, .46), .76)
        cloud("a", white, (-.16, -.2, -.26), 1.0)
    elif what == "fog":
        cloud("a", white, (0, .2, .42), .98)
        mist = material("mist", (0.72, 0.80, 1.0), 0.5, glow=0.1, coat=0.3)
        bar((-.18, -.3, -.55), 1.9, mist, .1)
        bar((.22, -.3, -.92), 1.9, mist, .1)
        bar((-.12, -.3, -1.29), 1.25, mist, .1)
    elif what == "shower":
        lamp(.66 if night else .66, .86 if night else .68, .58 if night else .70)
        cloud("a", white, (-.08, -.2, .30), .96)
        for x, z, s in ((-.74, -.84, 1.3), (-.02, -1.10, 1.45), (.68, -.84, 1.3)):
            drop((x, -.2, z), s)
    elif what == "drizzle":
        cloud("a", white, (0, 0, .38), 1.0)
        for x, z, s in ((-.48, -.86, 1.35), (.38, -1.08, 1.5)):
            drop((x, -.2, z), s)
    elif what == "rain":
        cloud("b", grey, (.26, 1.2, .76), .76)
        cloud("a", material("g2", (0.66, 0.70, 0.86), 0.75, soft=0.2), (-.06, -.1, .36), .97)
        for x, z, s in ((-.88, -.78, 1.25), (-.32, -1.12, 1.4), (.28, -.76, 1.25), (.84, -1.08, 1.35)):
            drop((x, -.2, z), s)
    elif what == "pour":
        cloud("b", dark, (.28, 1.2, .78), .78)
        cloud("a", grey, (-.06, -.1, .42), .98)
        for x, z, s in ((-1.02, -.66, 1.25), (-.6, -1.12, 1.4), (-.2, -.62, 1.25), (.22, -1.16, 1.42), (.62, -.64, 1.25), (1.02, -1.08, 1.35)):
            drop((x, -.2, z), s, 18)
    elif what == "thunder":
        cloud("b", dark, (.28, 1.2, .78), .78)
        cloud("a", material("g3", (0.30, 0.31, 0.50), 0.72, soft=0.12), (-.06, .2, .44), .98)
        bolt((.06, -.9, -.62), .86)
        drop((-.84, -.2, -.82), 1.35)
        drop((.94, -.2, -.90), 1.35)
    elif what in ("snow", "sleet"):
        cloud("a", white, (0, 0, .38), 1.04)
        if what == "snow":
            for x, z, s, t in ((-.74, -.84, 1.1, 8), (.04, -1.14, 1.3, 20), (.8, -.82, 1.1, 0)):
                flake((x, -.3, z), s, t)
        else:
            flake((-.66, -.3, -.92), 1.2, 10)
            drop((.06, -.2, -1.16), 1.1)
            flake((.78, -.3, -.88), 1.2, 0)
    save("icon_" + name)


# ---------------------------------------------------------------- a small town under the weather
def box(x, z, w, h, d, m, y=0.0, bevel=0.06):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + h / 2))
    o = bpy.context.object
    o.scale = (w, d, h)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    b = o.modifiers.new("b", "BEVEL")
    b.width, b.segments = min(bevel, w / 4, h / 4), 4
    smooth(o)
    o.data.materials.append(m)
    return o


def city(night):
    """Houses and towers of no particular town, the same ones by day and by night."""
    r = random.Random(11)
    fresh(2.0, 0.56)
    wide = 13.0
    camera(wide, z=1.68, tilt=4)
    s = bpy.context.scene
    back = s.world.node_tree.nodes["Background"]
    if night:
        back.inputs[0].default_value, back.inputs[1].default_value = (0.10, 0.10, 0.34, 1), 0.5
        light((-6, -8, 9), 260, (0.45, 0.5, 1.0), 6)
        light((6, 6, 6), 700, (0.62, 0.35, 1.0), 5)
        light((-7, 6, 3), 380, (0.2, 0.7, 1.0), 5)
    else:
        back.inputs[0].default_value, back.inputs[1].default_value = (0.62, 0.76, 1.0, 1), 0.75
        light((-7, -9, 11), 1750, (1.0, 0.91, 0.78), 6)
        light((8, 5, 6), 800, (0.7, 0.7, 1.0), 6)
    paints = [material(f"p{n}", c, 0.7) for n, c in enumerate([(0.95, 0.60, 0.36), (0.98, 0.83, 0.58), (0.38, 0.66, 0.86), (0.88, 0.45, 0.47), (0.55, 0.45, 0.82), (0.93, 0.93, 0.96), (0.36, 0.73, 0.68), (0.98, 0.72, 0.30)])]
    lit = material("lit", (1.0, 0.72, 0.25) if night else (0.62, 0.82, 1.0), 0.3, glow=3.2 if night else 0.0, glow_colour=(1.0, 0.62, 0.2))
    glass = material("glass", (0.10, 0.17, 0.36) if not night else (0.03, 0.03, 0.10), 0.15, coat=0.6)
    roof = material("roof", (0.62, 0.22, 0.22), 0.7)
    leaf, trunk = material("leaf", (0.14, 0.50, 0.24), 0.8), material("trunk", (0.34, 0.20, 0.12), 0.8)

    def windows(x, z, w, h, front, across, up):
        for i in range(across):
            for k in range(up):
                px, pz = x - w / 2 + w * (i + 0.5) / across, z + h * (k + 0.5) / up
                box(px, pz - h / up * .29, w / across * .52, h / up * .58, 0.05, lit if (r.random() < 0.55) == night or night and r.random() < 0.2 else glass, front, 0.008)

    def tower(x, w, h, paint, y=0.0, style=0):
        box(x, 0, w, h, w * .9, paint, y)
        front = y - w * .45 - .005
        windows(x, .22, w * .84, h - .38, front, max(2, round(w / .27)), max(3, round(h / .34)))
        if style == 1:  # a smaller block on top, with a mast
            box(x, h - .02, w * .62, .32, w * .5, paint, y)
            box(x, h + .28, .05, .55, .05, glass, y, .01)
            ball((x, y, h + .86), .055, lit if night else roof, fine=3)
        elif style == 2:  # steps
            box(x - w * .12, h - .02, w * .66, .46, w * .6, paint, y)
            windows(x - w * .12, h + .02, w * .56, .40, y - w * .30 - .005, 2, 1)
        elif style == 3:  # a round roof
            ball((x, y, h - .02), w * .40, paint, (1, 1, .72), 4)
        elif style == 4:  # a water tank
            box(x + w * .18, h - .02, .24, .26, .24, glass, y, .05)

    def house(x, w, h, paint, y=-.9):
        box(x, 0, w, h, .7, paint, y)
        tri = outline([(-w * .62, 0), (w * .62, 0), (0, w * .46)], .86, roof, .03, "roof")
        tri.location = (x, y, h - .03)
        windows(x, h * .30, w * .8, h * .5, y - .355, max(2, round(w / .34)), 1)

    def tree(x, size=1.0, y=-1.15, palm=False):
        if palm:
            n = 30
            for k in range(n):
                t = k / (n - 1)
                ball((x + .16 * size * t * t, y, 1.16 * size * t), .052 * size * (1.25 - .45 * t), trunk, fine=2)
            for k in range(8):  # each leaf goes up a little, and bends down
                a = 2 * math.pi * k / 8 + .2
                for j in range(9):
                    t = (j + 1) / 9
                    out, up = .46 * size * t, size * (.17 * t - .34 * t * t)
                    o = ball((x + .16 * size + out * math.cos(a), y + .8 * out * math.sin(a), 1.19 * size + up), .075 * size, leaf, (1.25, 1.0 - .55 * t, .42), 2)
                    o.rotation_euler = (0, math.atan2(-(.17 - .68 * t), .46), a)
        else:
            box(x, 0, .08 * size, .34 * size, .08 * size, trunk, y, .01)
            ball((x, y, .56 * size), .30 * size, leaf, fine=4)
            ball((x + .17 * size, y - .05, .42 * size), .20 * size, leaf, fine=4)
            ball((x - .17 * size, y + .03, .44 * size), .19 * size, leaf, fine=4)
    for x, w, h, p, st in [(-5.75, .95, 1.55, 4, 4), (-4.35, .88, 2.05, 2, 1), (-2.75, .95, 1.75, 0, 0), (-1.15, 1.0, 2.55, 5, 2), (.45, .86, 2.02, 6, 3), (2.05, .98, 2.72, 2, 1), (3.60, .92, 1.90, 7, 4), (5.0, .95, 2.28, 4, 2), (6.25, .9, 1.5, 5, 0)]:
        tower(x, w, h, paints[p], .9, st)
    for x, w, h, p, st in [(-5.1, .78, 1.05, 1, 0), (-3.55, .82, 1.30, 3, 4), (-1.98, .76, 1.18, 7, 0), (-.35, .80, 1.42, 0, 4), (1.25, .80, 1.22, 1, 0), (2.85, .78, 1.45, 3, 0), (4.35, .8, 1.15, 6, 4), (5.72, .8, 1.0, 0, 0)]:
        tower(x, w, h, paints[p], -.1, st)
    for x, w, h, p in [(-4.55, .74, .52, 5), (-2.72, .72, .50, 2), (.42, .78, .54, 5), (3.55, .74, .52, 1)]:
        house(x, w, h, paints[p])
    for x, size, palm in [(-6.2, 1.0, False), (-5.35, .95, True), (-3.72, 1.0, False), (-1.95, 1.05, True), (-1.25, .8, False), (-.45, .95, False), (1.35, 1.1, True), (2.05, .85, False), (2.72, 1.0, False), (4.45, 1.0, True), (5.15, .9, False), (6.05, 1.05, False)]:
        tree(x, size, -1.2, palm)
    hill = material("hill", (0.16, 0.44, 0.26) if not night else (0.06, 0.16, 0.16), 0.9)
    box(0, -.9, wide + 2, .92, 4.0, hill, 0, .02)
    save("city_night" if night else "city_day")


# ---------------------------------------------------------------- the moon as it looks tonight, lit from the right
def moon(name):
    """moon_0 to moon_7: the more of it shines. The left half of the month is the same picture, turned round."""
    shines = (0.06, 0.16, 0.31, 0.5, 0.69, 0.85, 0.95, 1.0)[int(name[-1])]
    fresh()
    camera(2.5, tilt=0)
    r = random.Random(5)
    holes, tries = [], 0
    while len(holes) < 17 and tries < 4000:
        tries += 1
        v = Vector((r.uniform(-1, 1), r.uniform(-1, -.05), r.uniform(-1, 1)))
        if not .2 < v.length < 1:
            continue
        v.normalize()
        size = r.choice((.34, .26, .2, .15, .12, .1))
        if all((v - o).length > (size + s) * .92 for o, s in holes):
            holes.append((v, size))
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=7, radius=1.1)
    o = bpy.context.object
    for v in o.data.vertices:
        n = v.co.normalized()
        for c, size in holes:
            d = (n - c).length / size
            if d < 1.25:
                v.co -= n * size * (.20 * (1 - d * d) if d < 1 else 0) - n * size * .055 * math.exp(-((d - 1.02) / .13) ** 2)
    smooth(o)
    o.data.materials.append(material("moon", (0.95, 0.84, 0.62), 0.8))
    back = bpy.context.scene.world.node_tree.nodes["Background"]
    back.inputs[0].default_value, back.inputs[1].default_value = (0.16, 0.20, 0.60, 1), 0.07
    i = math.acos(2 * shines - 1)
    d = bpy.data.lights.new("s", "SUN")
    d.energy, d.angle, d.color = 4.2, math.radians(5), (1.0, 0.94, 0.84)
    l = bpy.data.objects.new("s", d)
    bpy.context.collection.objects.link(l)
    where = Vector((math.sin(i), -math.cos(i), .0))
    l.rotation_euler = (-where).to_track_quat("-Z", "Y").to_euler()
    save(name)


# ---------------------------------------------------------------- the large pictures for the sky that moves
def large(name):
    if name in ("city_day", "city_night"):
        return city(name == "city_night")
    if name.startswith("moon_"):
        return moon(name)
    if name == "sun":
        fresh()
        camera(2.7, tilt=0)
        lights(0.7)
        sun((0, 0, 0), 1.24)
    elif name.startswith("cloud_"):
        fresh(1.0, 0.62)
        camera(3.9 if name != "cloud_c" else 3.0, z=.12 if name != "cloud_c" else .1, tilt=5)
        lights(1.05)
        cloud(name[-1], material("white", **WHITE))
    save(name)


NAMES = ["clear_day", "clear_night", "fair_day", "fair_night", "partly_day", "partly_night", "cloudy", "fog", "shower_day", "shower_night", "drizzle", "rain", "pour", "thunder", "sleet", "snow"]
if __name__ == "__main__":
    for a in ARGS or NAMES + ["sun", "cloud_a", "cloud_b", "cloud_c", "city_day", "city_night"]:
        icon(a) if a in NAMES else large(a)
