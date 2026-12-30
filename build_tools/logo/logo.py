"""The logo: the shield with the L, drawn once here. make_logo.py makes every picture of the app from it.

All numbers belong to a square of 1024. The shield has straight sides and a half circle below; the L is cut out of it."""
import math

LEFT, TOP, WIDE = 217, 214, 590
SHIELD = f"M{LEFT} {TOP}H{LEFT + WIDE}V{TOP + WIDE / 2}A{WIDE / 2} {WIDE / 2} 0 0 1 {LEFT} {TOP + WIDE / 2}Z"


def letter(out=0):
    """The L. It begins at the upper edge of the shield (out: so far above it) and leans to the right."""
    lean, x, wide, foot, low = 0.262, LEFT + 246, 120, TOP + 344, TOP + 452
    at = lambda y: x - lean * (y - TOP)
    return (f"M{at(TOP - out):.1f} {TOP - out}H{at(TOP - out) + wide:.1f}L{at(foot) + wide:.1f} {foot}H{at(foot) + wide + 98:.1f}"
            f"C{at(foot) + wide + 142:.1f} {foot} {at(foot) + wide + 164:.1f} {foot - 20} {at(foot) + wide + 184:.1f} {foot - 78}"
            f"H{at(foot) + wide + 242:.1f}L{at(foot) + wide + 193:.1f} {low}H{at(low):.1f}Z")


COLOURS = '''
<radialGradient id="sky" gradientUnits="userSpaceOnUse" cx="225" cy="102" r="1210"><stop offset="0" stop-color="#C06BEA"/><stop offset=".2" stop-color="#8E2FC4"/><stop offset=".55" stop-color="#5A1391"/><stop offset="1" stop-color="#2C0757"/></radialGradient>
<radialGradient id="rose" gradientUnits="userSpaceOnUse" cx="901" cy="942" r="635"><stop offset="0" stop-color="#FF4F9A" stop-opacity=".42"/><stop offset="1" stop-color="#FF4F9A" stop-opacity="0"/></radialGradient>'''


def rays():
    """Light from the upper left, as in the first logo."""
    out = ""
    for a, w, o in ((.12, .05, .05), (.3, .09, .06), (.52, .05, .05), (.68, .11, .07), (.93, .06, .05), (1.1, .1, .06), (1.32, .05, .05)):
        out += f'<path d="M-60 -60L{2600 * math.cos(a):.0f} {2600 * math.sin(a):.0f}L{2600 * math.cos(a + w):.0f} {2600 * math.sin(a + w):.0f}Z" fill="#fff" opacity="{o}"/>'
    return out


def sky():
    """The purple behind the shield. Where the L is cut out it is a little darker, so that the L stands out when it is small."""
    return ('<rect x="-1200" y="-1200" width="3600" height="3600" fill="url(#sky)"/><rect x="-1200" y="-1200" width="3600" height="3600" fill="url(#rose)"/>' + rays()
            + f'<path d="{SHIELD}" fill="#2C0757" opacity=".42"/>')


def shield(light="#FBF3FF", dark="#E7CFFA"):
    return (f'<mask id="cut"><rect x="-1200" y="-1200" width="3600" height="3600" fill="#fff"/><path d="{letter(40)}" fill="#000"/></mask>'
            f'<mask id="fold"><rect x="-1200" y="-1200" width="3600" height="3600" fill="#fff"/><path d="{SHIELD}" transform="translate(-101 -44)" fill="#000"/></mask>'
            f'<g mask="url(#cut)"><path d="{SHIELD}" fill="{light}"/>' + (f'<path d="{SHIELD}" fill="{dark}" mask="url(#fold)"/>' if dark else "") + "</g>")


def svg(inside, box=(0, 0, 1024, 1024), size=(1024, 1024)):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(str(v) for v in box)}" width="{size[0]}" height="{size[1]}"><defs>{COLOURS}</defs>{inside}</svg>'


if __name__ == "__main__":
    print(svg(sky() + shield()))
