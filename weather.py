"""The weather of the towns you chose: at home, at work, or anywhere else. The rules, without a screen: weather_page.py has
the page and the lines on Home, phone_widget.py the widget, places.py the towns.

It comes from MET Norway (api.met.no), free for every use (CC BY 4.0) as long as we name them. Their terms: say who asks,
never ask again before the time that their answer names (outside Scandinavia three hours), and only while the app is open.
So the last forecast is kept: the hours of the next days are read from it, without internet too."""
import bisect
import calendar
import datetime
import json
import math
import re

ADDRESS = "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat}&lon={lon}"
WHO = "LintonFinanceHub/{version} https://play.google.com/store/apps/details?id=com.linton.naira_finance_hub"
SOURCE = ("Weather: MET Norway", "https://www.met.no/en", "https://creativecommons.org/licenses/by/4.0/")
AT_LEAST = 3 * 3600  # between two questions for the same town
HOUR = 3600
FAHRENHEIT = {"US", "PR", "GU", "VI", "AS", "MP", "BS", "BZ", "KY", "PW", "FM", "MH", "LR"}
MILES = {"US", "PR", "GU", "VI", "AS", "MP", "GB", "LR"}
TAGS = {"home": ("Home", "at home"), "work": ("Work", "at work"), "shop": ("Shop", "at the shop"), "farm": ("Farm", "at the farm"), "school": ("School", "at school")}
MOST = 5  # so many places


# ---- asking and keeping
def ask(lat, lon, version, since="", seconds=12):
    """(what happened, the text, when there is something newer, the day it was made). Runs beside the app, in a thread of
    its own. What happened: "new", "same" (nothing newer since then), "wait" (too many questions), or "" (no internet)."""
    import gzip
    import ssl
    import urllib.error
    import urllib.request
    try:
        import certifi
        safe = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        safe = ssl.create_default_context()
    headers = {"User-Agent": WHO.format(version=version), "Accept-Encoding": "gzip"}
    if since:
        headers["If-Modified-Since"] = since
    try:
        with urllib.request.urlopen(urllib.request.Request(ADDRESS.format(lat=lat, lon=lon), headers=headers), timeout=seconds, context=safe) as answer:
            status, data = getattr(answer, "status", 200) or 200, answer.read()
            if status in (403, 429):
                return "wait", "", 0, ""
            if status not in (200, 203):
                return "", "", 0, ""
            if data[:2] == b"\x1f\x8b":
                data = gzip.decompress(data)
            return "new", data.decode("utf-8", "replace"), _moment(answer.getheader("Expires")), answer.getheader("Last-Modified") or ""
    except urllib.error.HTTPError as ex:
        if ex.code == 304:
            return "same", "", _moment(ex.headers.get("Expires")), since
        return ("wait" if ex.code in (403, 429) else ""), "", 0, ""


def _moment(words):
    """'Fri, 01 Jan 2027 09:12:11 GMT' in seconds; 0 when it says nothing."""
    from email.utils import parsedate_to_datetime
    try:
        return int(parsedate_to_datetime(words).timestamp())
    except (TypeError, ValueError, AttributeError, IndexError):
        return 0


def read(text, now, later=0, made=""):
    """What MET Norway answered, as what the app keeps: {"asked", "next", "mod", "steps": [[the hour (since 1970), degrees,
    humidity, wind (m/s), clouds (%), what the sky does, rain (mm), for how many hours], ...]}. None when it isn't that."""
    try:
        series = json.loads(text)["properties"]["timeseries"]
        steps = []
        for one in series:
            at = datetime.datetime.strptime(one["time"], "%Y-%m-%dT%H:%M:%SZ")
            hour = calendar.timegm(at.timetuple()) // HOUR
            data = one["data"]
            here = data["instant"]["details"]
            long, period = next(((n, data[k]) for n, k in ((1, "next_1_hours"), (6, "next_6_hours"), (12, "next_12_hours")) if data.get(k)), (0, {}))
            code = re.sub(r"_(day|night|polartwilight)$", "", str((period.get("summary") or {}).get("symbol_code") or ""))
            steps.append([hour, _number(here["air_temperature"]), round(_number(here.get("relative_humidity"), 50)), _number(here.get("wind_speed"), 0), round(_number(here.get("cloud_area_fraction"), 0)),
                          code, _number((period.get("details") or {}).get("precipitation_amount"), 0), long])
    except (TypeError, ValueError, KeyError, AttributeError):
        return None
    steps = [s for s in sorted(steps) if -95 < s[1] < 65]
    if len(steps) < 12:
        return None
    return {"asked": int(now), "next": int(next_time(now, later)), "mod": made, "of": "", "steps": steps}


def _number(value, otherwise=None):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return round(float(value), 1)
    if otherwise is None:
        raise ValueError("no number")
    return float(otherwise)


def next_time(now, later):
    """When the same question may be asked again: when they say so, never before three hours, and not never."""
    return min(max(later, now + AT_LEAST), now + 12 * HOUR)


def joined(old, new):
    """The new forecast begins now. What the one before said about the hours that are over stays, so that the warmest hour of
    today is still known in the evening."""
    if not old:
        return new
    first = new["steps"][0][0]
    return {**new, "steps": [s for s in old["steps"] if first - 30 <= s[0] < first and s[7] <= 1] + new["steps"]}


def sound(saved):
    """The kept forecast, or None when there is none that can be used."""
    try:
        d = json.loads(saved) if isinstance(saved, str) else saved
        steps = [[int(s[0]), float(s[1]), int(s[2]), float(s[3]), int(s[4]), str(s[5]), float(s[6]), int(s[7])] for s in d["steps"]]
        if len(steps) < 12 or any(a[0] >= b[0] for a, b in zip(steps, steps[1:])):
            return None
        return {"asked": int(d["asked"]), "next": int(d["next"]), "mod": str(d.get("mod") or ""), "of": str(d.get("of") or ""), "steps": steps}
    except (TypeError, ValueError, KeyError, IndexError, AttributeError):
        return None


def town(saved):
    """The town you chose: {"name", "country", "lat", "lon", "clock": [[from which hour on, minutes before or behind
    Greenwich], ...]}, and "state" for a local government of Nigeria; or None."""
    try:
        d = json.loads(saved) if isinstance(saved, str) else saved
        clock = [[int(a), int(b)] for a, b in d["clock"]]
        lat, lon = round(float(d["lat"]), 2), round(float(d["lon"]), 2)
        if not clock or not str(d["name"]).strip() or not (-90 <= lat <= 90 and -180 <= lon <= 180) or any(abs(m) > 15 * 60 for _h, m in clock):
            return None
        return {"name": str(d["name"])[:60], "country": str(d.get("country") or ""), "lat": lat, "lon": lon, "clock": clock, **({"state": str(d["state"])[:40]} if d.get("state") else {})}
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


# ---- several places
def spot(place):
    """What a forecast is kept under: two places in one town share it."""
    return f"{place['lat']},{place['lon']}"


def places(saved):
    """Your places, in your order: towns as town() reads them, each with its "tag" (one of TAGS) or "". (The app from before
    kept one town, without a list around it.)"""
    try:
        d = json.loads(saved) if isinstance(saved, str) else saved
    except ValueError:
        return []
    out = []
    for one in d if isinstance(d, list) else [d]:
        place = town(one)
        if place is None:
            continue
        tag = one.get("tag")
        tag = tag if isinstance(tag, str) and tag in TAGS and all(p["tag"] != tag for p in out) else ""
        if tag or all(spot(p) != spot(place) for p in out):
            out.append({**place, "tag": tag})
    return out[:MOST]


def forecasts(saved, mine):
    """What is kept about these places: {spot: what sound() gives}."""
    try:
        d = json.loads(saved) if isinstance(saved, str) else saved
        d = {d["of"]: d} if "steps" in d else d  # (from before: of one town)
        known = {at: sound(d.get(at)) for at in {spot(p) for p in mine}}
    except (TypeError, ValueError, KeyError, AttributeError):
        return {}
    return {at: {**kept, "of": at} for at, kept in known.items() if kept}


def name_of(place):
    """Home, Work ... or the name of the town"""
    return TAGS[place["tag"]][0] if place.get("tag") else place["name"]


def where(place):
    """at home, at work ... or in Abuja"""
    return TAGS[place["tag"]][1] if place.get("tag") else f"in {place['name']}"


def yours(mine):
    """The places where you are yourself, for the morning: those with a word of your own, else the first."""
    return [p for p in mine if p["tag"]] or mine[:1]


def listed(words):
    """a, b and c"""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + f" and {words[-1]}"


def apart(a, b):
    """Kilometres between two places, near enough."""
    east = ((a["lon"] - b["lon"] + 180) % 360 - 180) * math.cos(math.radians((a["lat"] + b["lat"]) / 2))
    return math.hypot(east, a["lat"] - b["lat"]) * 111.2


def due(kept, now):
    """May we ask again, and is it worth it? (A clock that somebody turned back doesn't stop it for ever.)"""
    return kept is None or now >= kept["next"] or now < kept["asked"] - 86400


# ---- the clock of the town
def local(place, hour):
    """The hour (since 1970, it may have a fraction) on the clocks of that town."""
    clock = place["clock"]
    n = max(0, bisect.bisect_right(clock, [hour, 10 ** 6]) - 1)
    return datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=round(hour * HOUR), minutes=clock[n][1])


def hour_of(place, when):
    """The other way round."""
    hour = (when - datetime.datetime(1970, 1, 1)).total_seconds() / HOUR
    for _ in range(2):
        hour -= (local(place, hour) - when).total_seconds() / HOUR
    return hour


def clock_words(when, minutes=False):
    """3 PM, or 3:20 PM"""
    return (when.strftime("%I:%M %p") if minutes or when.minute else when.strftime("%I %p")).lstrip("0")


# ---- what the sky does
_WET = re.compile(r"^(light|heavy)?s?(rain|sleet|snow)(showers)?(andthunder)?$")


def meaning(code):
    """(the sky: clear, fair, partly, cloudy or fog; what falls: "", rain, sleet or snow; how much: 1, 2 or 3; showers?;
    thunder?)"""
    wet = _WET.match(code)
    if wet:
        much, what, showers, thunder = wet.groups()
        return ("partly" if showers else "cloudy", what, {"light": 1, "heavy": 3}.get(much, 2), bool(showers), bool(thunder))
    return ({"clearsky": "clear", "fair": "fair", "partlycloudy": "partly", "fog": "fog"}.get(code, "cloudy"), "", 0, False, False)


PICTURES = ("clear_day", "clear_night", "fair_day", "fair_night", "partly_day", "partly_night", "cloudy", "fog", "shower_day", "shower_night", "drizzle", "rain", "pour", "thunder", "sleet", "snow")


def picture(code, night=False):
    """One of PICTURES."""
    sky, what, much, showers, thunder = meaning(code)
    end = "_night" if night else "_day"
    if thunder:
        return "thunder"
    if what in ("sleet", "snow"):
        return what
    if what:
        return "pour" if much == 3 else "shower" + end if showers else "drizzle" if much == 1 else "rain"
    return sky if sky in ("cloudy", "fog") else sky + end


def words(code, night=False):
    sky, what, much, showers, thunder = meaning(code)
    if thunder:
        return "Thunderstorm" if much > 1 else "Thunder"
    if what:
        if showers:
            name = {"rain": "showers", "sleet": "sleet showers", "snow": "snow showers"}[what]
        else:
            name = what
        name = {1: "light ", 2: "", 3: "heavy "}[much] + name
        return name[0].upper() + name[1:]
    return {"clear": "Clear sky" if night else "Sunny", "fair": "Mostly clear" if night else "Mostly sunny", "partly": "Partly cloudy", "cloudy": "Cloudy", "fog": "Fog"}[sky]


# ---- the sun and the moon
def sun(place, day):
    """When the sun rises and sets there on that day, as hours since 1970; (None, None) when it stays up, or down, all day."""
    n = (day - datetime.date(2000, 1, 1)).days - place["lon"] / 360 + 0.0008
    anomaly = math.radians((357.5291 + 0.98560028 * n) % 360)
    centre = 1.9148 * math.sin(anomaly) + 0.02 * math.sin(2 * anomaly) + 0.0003 * math.sin(3 * anomaly)
    along = math.radians((math.degrees(anomaly) + centre + 180 + 102.9372) % 360)
    noon = 2451545.0 + n + 0.0053 * math.sin(anomaly) - 0.0069 * math.sin(2 * along)
    up = math.asin(math.sin(along) * math.sin(math.radians(23.4397)))
    lat = math.radians(place["lat"])
    try:
        half = math.degrees(math.acos((math.sin(math.radians(-0.833)) - math.sin(lat) * math.sin(up)) / (math.cos(lat) * math.cos(up)))) / 360
    except (ValueError, ZeroDivisionError):
        return None, None
    return tuple((x - 2440587.5) * 24 for x in (noon - half, noon + half))


def sun_is_up(place, hour):
    day = local(place, hour).date()
    rise, down = sun(place, day)
    if rise is None:
        high = math.degrees(math.asin(math.sin(math.radians(23.4397)) * math.sin(math.radians(360 / 365 * (day.timetuple().tm_yday - 81)))))
        return high * place["lat"] > 0  # in summer it never sets, in winter it never rises
    return any(a <= hour < b for a, b in (sun(place, day + datetime.timedelta(days=n)) for n in (-1, 0, 1)) if a is not None)


def moon(hour):
    """(how much of it shines: 0 to 1, does it grow?, its name)"""
    t = (hour / 24 + 2440587.5 - 2451545.0) / 36525
    d, m, n = (math.radians(x % 360) for x in (297.8501921 + 445267.1114034 * t, 357.5291092 + 35999.0502909 * t, 134.9633964 + 477198.8675055 * t))
    i = math.pi - d - math.radians(6.289 * math.sin(n) - 2.1 * math.sin(m) + 1.274 * math.sin(2 * d - n) + 0.658 * math.sin(2 * d) + 0.214 * math.sin(2 * n) + 0.11 * math.sin(d))
    shines, grows = (1 + math.cos(i)) / 2, d % (2 * math.pi) < math.pi
    if shines < 0.02:
        name = "New moon"
    elif shines > 0.98:
        name = "Full moon"
    elif abs(shines - 0.5) < 0.06:
        name = "First half moon" if grows else "Last half moon"
    elif shines < 0.5:
        name = "Young moon" if grows else "Old moon"
    else:
        name = "Nearly full" if grows else "Getting smaller"
    return shines, grows, name


# ---- now, the next hours, the next days
def degrees(value, unit="C"):
    """27° (Fahrenheit where people count in it)"""
    value = round(value * 9 / 5 + 32 if unit == "F" else value)
    return f"{'−' if value < 0 else ''}{abs(value)}°"


def feels(temp, humid, wind):
    """How warm it is for a person: moist heat, or cold wind. (The way Yr counts it.)"""
    if temp > 26 and humid > 40:
        f, r = temp * 9 / 5 + 32, humid
        hot = (-42.379 + 2.04901523 * f + 10.14333127 * r - 0.22475541 * f * r - 6.83783e-3 * f * f - 5.481717e-2 * r * r + 1.22874e-3 * f * f * r + 8.5282e-4 * f * r * r - 1.99e-6 * f * f * r * r)
        return max(temp, min((hot - 32) * 5 / 9, 58))  # (their table ends there)
    if temp < 10 and wind > 1.33:
        v = (wind * 3.6) ** 0.16
        return min(temp, 13.12 + 0.6215 * temp - 11.37 * v + 0.3965 * temp * v)
    return temp


def wind_words(speed):
    return "No wind" if speed < 0.5 else "Light wind" if speed < 5.5 else "Some wind" if speed < 10.8 else "Strong wind" if speed < 17.2 else "Storm"


def _step(kept, hour):
    """The line of the forecast this hour belongs to, and the one after it. (None, None) when it says nothing about it."""
    steps = kept["steps"]
    n = bisect.bisect_right([s[0] for s in steps], hour) - 1
    if n < 0 or hour >= steps[n][0] + max(1, steps[n][7]):
        return None, None
    return steps[n], steps[n + 1] if n + 1 < len(steps) else None


def _between(a, b, n, hour):
    return a[n] if b is None else a[n] + (b[n] - a[n]) * (hour - a[0]) / (b[0] - a[0])


def at(kept, place, hour):
    """The weather of one hour: {"hour", "temp", "feels", "humid", "wind", "code", "night", "picture", "words", "mm", "long",
    "maybe": is there only perhaps a shower? Then the sky is the one that most people see}"""
    a, b = _step(kept, hour)
    if a is None:
        return None
    temp, humid, wind = (_between(a, b, n, hour) for n in (1, 2, 3))
    night = not sun_is_up(place, hour)
    maybe = _sure(kept["steps"], a) == 1
    code = _sky_of(a) if maybe else a[5] or "cloudy"
    return {"hour": hour, "temp": temp, "feels": feels(temp, humid, wind), "humid": round(humid), "wind": wind, "code": code, "night": night,
            "picture": picture(code, night), "words": words(code, night), "mm": a[6], "long": a[7] or 1, "maybe": maybe}


def _sky_of(step):
    """The sky behind a shower that perhaps never comes."""
    return "fair" if step[4] < 30 else "partlycloudy" if step[4] < 85 else "cloudy"


def _sure(steps, step):
    """Does it rain then? 0: no, 1: perhaps, 2: yes. A forecast speaks for a whole area. A little rain in a single hour is a
    shower somewhere in it, and most streets stay dry: near the equator nearly always."""
    _sky, what, _much, showers, thunder = meaning(step[5])
    if not what or not thunder and step[6] < (0.1 if step[7] <= 1 else 0.5):
        return 0
    if thunder:
        return 2
    if step[7] > 1:
        return 2 if step[6] >= (3 if showers else 1) else 1
    if step[6] >= (1 if showers else 0.3):
        return 2
    if showers and step[6] < 0.4:
        return 1
    here, total = bisect.bisect_left(steps, step[0], key=lambda s: s[0]), step[6]
    for way in (-1, 1):  # how much falls without a break
        n = here + way
        while 0 <= n < len(steps) and steps[n][7] <= 1 and steps[n][6] >= 0.1 and meaning(steps[n][5])[1]:
            total, n = total + steps[n][6], n + way
    return 2 if round(total, 1) >= (2.5 if showers else 1) else 1


# ---- what you see yourself
def seen(now, wet):
    """What somebody says who stands there: [from, to, 1 when it rains or 0]. It holds for this hour and the next one (rain: as
    long as a shower takes)."""
    first = int(now // HOUR)
    return [first, first + (2 if not wet or now % HOUR >= HOUR / 2 else 1), int(wet)]


def sound_seen(raw, now):
    """{spot: what was said there}, without what is over."""
    out = {}
    for at_spot, one in raw.items() if isinstance(raw, dict) else ():
        if isinstance(one, list) and len(one) == 3 and all(isinstance(v, int) for v in one) and one[0] <= now / HOUR < one[1] <= one[0] + 2:
            out[str(at_spot)] = [one[0], one[1], int(bool(one[2]))]
    return out


def corrected(kept, said):
    """The forecast, with what somebody sees there himself."""
    if not kept or not said:
        return kept
    begin, end, wet = said
    steps = []
    for s in kept["steps"]:
        if begin <= s[0] < end and s[7] <= 1:
            s = [*s]
            if wet and not (meaning(s[5])[1] and _sure(kept["steps"], s) == 2):
                s[5], s[6] = "rainshowers", max(s[6], 1.5)
            elif not wet and meaning(s[5])[1]:
                s[5], s[6] = _sky_of(s), 0.0
        steps.append(s)
    return {**kept, "steps": steps}


def right_now(kept, place, now):
    return at(kept, place, now / HOUR) if kept and place else None


def hours(kept, place, now, most=24):
    """The next hours, the one we are in first. Only as far as the forecast knows every single one."""
    first, out = int(now // HOUR), []
    for hour in range(first, first + most):
        one = at(kept, place, max(hour, now / HOUR) if hour == first else hour)
        if one is None or one["long"] != 1:
            break
        out.append({**one, "hour": hour})
    return out


def spells(kept, now, how=2):
    """The times when it rains (or snows), from now on: [{"from", "to", "what", "much", "thunder", "showers": is it nothing but
    showers?, "mm", "sure": does the forecast know the hour?}, ...]. An hour without rain in between doesn't make two of one.
    how=1: the times when there is perhaps a shower."""
    out = []
    for s in kept["steps"]:
        end = s[0] + max(1, s[7])
        if end <= now / HOUR or _sure(kept["steps"], s) != how:
            continue
        _sky, what, much, showers, thunder = meaning(s[5])
        last = out[-1] if out else None
        if last and last["sure"] == (s[7] <= 1) and last["what"] == what and s[0] - last["to"] <= (1 if s[7] <= 1 else 0):
            last.update(to=end, much=max(last["much"], much), thunder=last["thunder"] or thunder, showers=last["showers"] and showers, mm=round(last["mm"] + s[6], 1))
        else:
            out.append({"from": s[0], "to": end, "what": what, "much": much, "thunder": thunder, "showers": showers, "mm": s[6], "sure": s[7] <= 1})
    return out


def _name(spell):
    if spell["thunder"]:
        return "Thunderstorm"
    what = "showers" if spell["showers"] and spell["what"] == "rain" else spell["what"]
    return {1: "Light ", 2: "", 3: "Heavy "}[spell["much"]] + what if spell["much"] != 2 else what.capitalize()


def coming_picture(kept, place, now):
    """The picture for the rain that news() tells about; None when it stays dry."""
    spell = next(iter(spells(kept, now)), None) if kept else None
    if spell is None:
        return None
    if spell["thunder"] or spell["what"] != "rain":
        return "thunder" if spell["thunder"] else spell["what"]
    if spell["showers"] and spell["much"] < 3:
        return "shower_day" if sun_is_up(place, max(spell["from"], now / HOUR)) else "shower_night"
    return {1: "drizzle", 2: "rain", 3: "pour"}[spell["much"]]


def _part(when):
    """The part of the day, for when the hour isn't sure."""
    h = when.hour
    return "at night" if h < 5 or h >= 22 else "in the morning" if h < 12 else "in the afternoon" if h < 17 else "in the evening"


def _day(when, today):
    away = (when.date() - today).days
    return "today" if away == 0 else "tomorrow" if away == 1 else f"on {when.strftime('%A')}"


def news(kept, place, now, unit="C"):
    """What matters most about the weather of the next hours: (a sentence, the same in few words, which kind: wet, hot, cold,
    wind, fog, maybe or dry, and the fewest words, for half a line). None when the forecast has run out."""
    here = right_now(kept, place, now)
    if here is None:
        return None
    this = now / HOUR
    clock = local(place, this)
    today = clock.date()
    coming = spells(kept, now)
    first = coming[0] if coming else None
    name = _name(first) if first else ""
    short = "" if first is None else "Thunder" if first["thunder"] else first["what"].capitalize()
    there = f"{name} in the area" if first and first["showers"] and not first["thunder"] else name  # (a shower misses many streets)
    if first and first["from"] <= this:  # it is falling now
        end, left = local(place, first["to"]), first["to"] - this
        if not first["sure"]:
            return f"{there} {_part(clock)}", name, "wet", short
        if left > 20:
            return f"{there} all day", f"{name} all day", "wet", f"{short} all day"
        if left < 1 and first["to"] - first["from"] <= 1:
            return f"{there} just now", f"{name} now", "wet", f"{short} now"
        until = clock_words(end)
        return (f"{there} until {until}" + (" tomorrow" if end.date() > today and end.hour >= 5 else "")), f"{name} till {until}", "wet", f"{short} till {until}"
    if first and first["sure"] and first["from"] - this <= 24:
        begins, long = local(place, first["from"]), first["to"] - first["from"]
        same, hour = begins.date() == today, clock_words(begins)
        tonight = begins.hour < 5 and not same or same and clock.hour < 5 and begins.hour < 5
        if tonight:
            return f"{there} tonight, from about {hour}", f"{name} tonight", "wet", f"{short} tonight"
        if same:
            word = "from" if long >= 3 else "around"
            return f"{there} {word} {hour}", f"{name} {word} {hour}", "wet", f"{short} at {hour}"
        return f"{there} tomorrow from {hour}", f"{name} tomorrow", "wet", f"{short} tomorrow"
    night = hours(kept, place, now)
    soon = night[:15]
    if soon:
        hot, cold, wild = max(soon, key=lambda h: h["feels"]), min(night, key=lambda h: h["temp"]), max(soon, key=lambda h: h["wind"])
        if wild["wind"] >= 13.9:
            return f"{wind_words(wild['wind'])} around {clock_words(local(place, wild['hour']))}", wind_words(wild["wind"]), "wind", wind_words(wild["wind"])
        if hot["feels"] >= 42:  # (40 is an ordinary afternoon near the equator)
            return f"Feels like {degrees(hot['feels'], unit)} around {clock_words(local(place, int(hot['hour'])))}", f"Feels like {degrees(hot['feels'], unit)}", "hot", f"Feels {degrees(hot['feels'], unit)}"
        if cold["temp"] <= 0:
            return f"Down to {degrees(cold['temp'], unit)}: it can freeze", "It can freeze", "cold", "Freezing"
        fog = next((h for h in soon if meaning(h["code"])[0] == "fog"), None)
        if fog:
            return ("Fog just now" if fog is soon[0] else f"Fog around {clock_words(local(place, fog['hour']))}"), "Fog", "fog", "Fog"
    maybe = next(iter(spells(kept, now, 1)), None)
    if maybe and maybe["from"] - this <= 12 and (maybe["from"] <= this or local(place, maybe["from"]).date() == today or clock.hour >= 18):
        begins, ends = local(place, maybe["from"]), local(place, maybe["to"])
        what = "a shower" if maybe["showers"] and maybe["what"] == "rain" else f"a little {maybe['what']}"
        when = _part(clock if maybe["from"] <= this else begins) if not maybe["sure"] else "tonight" if (begins if maybe["from"] > this else clock).hour < 5 else f"until {clock_words(ends)}" if maybe["from"] <= this else f"around {clock_words(begins)}"
        return f"Maybe {what} {when}", f"Maybe {what}", "maybe", f"Maybe {maybe['what']}"
    if maybe and (first is None or maybe["from"] < first["from"]):  # ("dry until ..." must be true for the last street too)
        first = maybe
    end = clock.replace(hour=23, minute=59)
    if first is None:
        last = local(place, kept["steps"][-1][0]).date()
        if (last - today).days >= 5:
            return f"No rain until {last.strftime('%A')}" if (last - today).days < 7 else "No rain in sight", "No rain in sight", "dry", "No rain"
    elif (local(place, first["from"]).date() - today).days >= 2:
        day = local(place, first["from"])
        return f"Dry until {day.strftime('%A')}", f"Dry until {day.strftime('%A')}", "dry", f"Dry till {day.strftime('%a')}"
    told = "No rain tonight" if end.hour and clock.hour >= 18 else "No rain today"
    return told, told, "dry", "No rain"


def days(kept, place, now, most=9):
    """One line for each day: {"day", "high", "low", "code", "picture", "words", "mm", "wet": the first hour of rain or None,
    "maybe": perhaps a shower, and nothing more}.
    high is None for today when the forecast only began in the evening."""
    first, steps, out = local(place, now / HOUR).date(), kept["steps"], []
    begin, end = steps[0][0], steps[-1][0] + (0 if steps[-1][7] else 1)
    for n in range(most + 1):
        day = first + datetime.timedelta(days=n)
        start = hour_of(place, datetime.datetime.combine(day, datetime.time()))
        known = [h for h in (start + k for k in range(25)) if begin <= h <= end]
        if len(known) < 18 and n:
            break
        temps = [(h, _between(*_step(kept, h), 1, h)) for h in known if _step(kept, h)[0]]
        if not temps:
            continue
        sky = _of_the_day([s for s in steps if start <= s[0] < start + 24], start, steps)
        high = max(t for _h, t in temps) if temps[0][0] - start <= 14.5 else None
        mine = [s for s in steps if start <= s[0] < start + 24]
        mm, wet, about = round(sum(s[6] for s in mine), 1), [s for s in mine if _sure(steps, s) == 2], words(sky)
        perhaps = [] if wet else [meaning(s[5]) for s in mine if _sure(steps, s) == 1 and s[0] + max(1, s[7]) > now / HOUR]
        if wet and mm >= 0.5 and not meaning(sky)[1]:  # dry while you are awake
            about += f", {meaning(max(wet, key=lambda s: s[6])[5])[1]} at night"
        elif perhaps:
            about += ", maybe a shower" if any(m[3] for m in perhaps) else f", maybe a little {perhaps[0][1]}"
        out.append({"day": day, "high": high, "low": min(t for _h, t in temps), "code": sky, "picture": picture(sky), "words": about, "mm": mm if wet else 0.0, "maybe": bool(perhaps), "wet": next((s[0] for s in wet if s[0] + s[7] > now / HOUR), None)})
        if len(out) == most:
            break
    return out


_DRY = ("clearsky", "fair", "partlycloudy", "cloudy")


def _of_the_day(steps, start, around=None):
    """One picture for a whole day: thunder and real rain win, a short shower leaves the sun in it."""
    awake = [s for s in steps if start + 6 <= s[0] < start + 22] or steps
    wet = [s for s in awake if _sure(around or steps, s) == 2]
    if wet:
        long, mm = sum(max(1, s[7]) for s in wet), sum(s[6] for s in wet)
        worst = max(wet, key=lambda s: (meaning(s[5])[4] and s[6] >= 0.3, meaning(s[5])[2], s[6]))
        _sky, what, much, _showers, thunder = meaning(worst[5])
        if thunder and mm >= 0.5:
            return "rainandthunder" if what == "rain" else f"{what}andthunder"
        much = 3 if mm >= 30 or mm >= 20 and long <= 12 or much == 3 and mm >= 8 else 1 if mm < 1 else 2
        clouds = sum(s[4] for s in awake) / len(awake)
        kind = {1: "light", 2: "", 3: "heavy"}[much] + what
        return kind + ("showers" if long <= 7 and clouds < 85 and much < 3 else "")
    if any(s[5] == "fog" for s in awake) and sum(s[5] == "fog" for s in awake) * 2 > len(awake):
        return "fog"
    sky = [_DRY.index("cloudy" if s[5] == "fog" else s[5] if s[5] in _DRY else _sky_of(s)) for s in awake]
    return _DRY[min(3, int(sum(sky) / len(sky) + 0.5))] if sky else "cloudy"


def advice(kept, place, now, unit="C"):
    """What to do about it, in a sentence."""
    here = news(kept, place, now, unit)
    if here is None:
        return ""
    kind, this = here[2], now / HOUR
    clock = local(place, this)
    if kind == "wet":
        first = spells(kept, now)[0]
        if first["what"] != "rain":
            return "Take your time on the road: it can be slippery."
        if first["from"] - this > 12 or local(place, first["from"]).hour < 5:
            return "Bring in tonight what must stay dry." if clock.hour >= 15 else "The day stays dry. Bring in tonight what must not get wet."
        if first["thunder"]:
            return "Take an umbrella, and be under a roof when it thunders."
        if first["showers"] and first["much"] < 3:
            return "Showers fall on some streets and miss others. Take an umbrella."
        return "Take an umbrella, and a little extra for transport."
    if kind == "maybe":
        return "Most streets stay dry."
    if kind == "hot":
        return "Drink plenty of water, and look for shade at noon."
    if kind == "cold":
        return "Dress warmly, and take your time on the road."
    if kind == "wind":
        return "Tie down, or bring in, what can fly away."
    if kind == "fog":
        return "Drive slowly, and with your lights on."
    return "A good day to dry your washing outside." if 6 <= clock.hour < 13 and here[2] == "dry" and sum(s[4] for s in kept["steps"] if this <= s[0] < this + 7) < 7 * 75 else ""


# ---- for the widget and for the morning
def for_the_widget(kept, place, now, unit="C", most=66):
    """What the widget shows in each of the next hours, ready to read, so that it is right while the app is closed: {"name":
    Home, Work ... or the town, "town", "at": its spot, "hours": [[the hour, the picture, "27°", "Rain from 3 PM", "33° / 25°",
    is it about rain (1 or 0), "Rain at 3 PM"], ...]}"""
    out, first = [], int(now // HOUR)
    for hour in range(first, first + most):
        then = max(now, hour * HOUR + 60)
        one = at(kept, place, then / HOUR) if kept and place else None
        if one is None or one["long"] != 1:
            break
        today = days(kept, place, then, 1)
        told = news(kept, place, then, unit)
        out.append([hour, one["picture"], degrees(one["temp"], unit), told[1] if told else one["words"], f"{degrees(today[0]['high'], unit)} / {degrees(today[0]['low'], unit)}" if today and today[0]["high"] is not None else "", int(bool(told and told[2] == "wet")), told[3] if told else one["words"]])
    return {"name": name_of(place), "town": place["name"], "at": spot(place), "hours": out} if out else {}


def very_hot(hour):
    """A day to be careful: 38 degrees, or moist air that makes it feel like 44."""
    return hour["temp"] >= 38 or hour["feels"] >= 44


def _mornings(kept, place, now, hour, minute, unit, most, rain, heat):
    """Rain or great heat on one of the next days, for the mornings that are still to come and that the forecast knows hour by
    hour: [{"when": on the clock of that town, "what": rain, sleet, snow or "", "title", "till": "6 PM" or "", "hot": a
    sentence or ""}, ...]"""
    out, clock = [], local(place, now / HOUR)
    for n in range(most + 1):
        when = datetime.datetime.combine(clock.date() + datetime.timedelta(days=n), datetime.time(hour, minute))
        if when <= clock:
            continue
        at_that, wet, hot = hour_of(place, when), None, None
        if rain:
            wet = next((s for s in spells(kept, at_that * HOUR) if s["sure"] and s["what"] and local(place, max(s["from"], at_that)).date() == when.date() and local(place, max(s["from"], at_that)).hour < 21 and (s["mm"] >= 0.5 or s["thunder"])), None)
        if heat:
            day = [h for h in (at(kept, place, at_that + k + 0.5) for k in range(14)) if h and h["long"] == 1]
            hot = max((h for h in day if very_hot(h)), key=lambda h: h["feels"], default=None)
        if not wet and not hot:
            continue
        one = {"when": when, "what": "", "title": "Very hot today", "till": "", "hot": ""}
        if hot:
            felt, warm, then = degrees(hot["feels"], unit), degrees(max(h["temp"] for h in day), unit), clock_words(local(place, int(hot["hour"])))
            one["hot"] = f"It feels like {felt} around {then}." if hot["feels"] - hot["temp"] >= 2 else f"Up to {warm} around {then}."
        if wet:
            begins, ends = local(place, wet["from"]), local(place, wet["to"])
            one.update(what=wet["what"], title=f"{_name(wet)} this morning" if wet["from"] <= at_that + 0.5 else f"{_name(wet)} today from {clock_words(begins)}", till=clock_words(ends) if ends.date() == when.date() else "")
        out.append(one)
    return out[:most]


def _small(words):
    return words[:1].lower() + words[1:]


def _tip(rain):
    return "Take an umbrella, and a little extra for transport." if rain else "Take your time on the road."


def mornings(kept, place, now, hour=7, minute=0, unit="C", most=2, rain=True, heat=True):
    """[(when the phone says so, a title, a sentence), ...] for one place. when is on the clock of that town."""
    return [(one["when"], one["title"], _about(one)) for one in _mornings(kept, place, now, hour, minute, unit, most, rain, heat)]


def _about(one):
    if not one["what"]:
        return f"{one['hot']} Drink plenty of water, and stay in the shade at noon."
    return (f"Until about {one['till']}. " if one["till"] else "") + _tip(one["what"] == "rain") + (f" Very hot too: {_small(one['hot'])}" if one["hot"] else "")


def all_mornings(several, now, hour=7, minute=0, unit="C", most=2, rain=True, heat=True, named=False):
    """The same for several places [(what is kept, the place), ...], one notice for a day: [(the hour since 1970, the day, a
    title, a sentence, the spot it is about), ...]. With more than one place, and when named, it says where."""
    days_of = {}
    for kept, place in several:
        for one in _mornings(kept, place, now, hour, minute, unit, most, rain, heat):
            days_of.setdefault(one["when"].date(), []).append((place, one))
    out = []
    for day, found in sorted(days_of.items())[:most]:
        place, one = found[0]
        title, body = one["title"], _about(one)
        if len(found) > 1:
            wet, hot = [f for f in found if f[1]["what"]], [f for f in found if not f[1]["what"]]
            falls = listed([w for w in ("rain", "sleet", "snow") if any(f[1]["what"] == w for f in wet)] or [""]).capitalize()
            there = lambda some: listed([where(p) for p, _one in some])
            title = f"{falls} {there(wet)}, very hot {there(hot)}" if wet and hot else f"{falls} {there(wet)}" if wet else f"Very hot {there(hot)}"
            body = " ".join(f"{name_of(p)}: " + (_small(o["title"].replace(" today from", " from")) + (f" until about {o['till']}" if o["till"] else "") + "." + (f" {o['hot']}" if o["hot"] else "") if o["what"] else _small(o["hot"])) for p, o in found)
            body += " " + (_tip(any(f[1]["what"] == "rain" for f in wet)) if wet else "Drink plenty of water, and stay in the shade at noon.")
        elif named or len(several) > 1:
            there = where(place)
            title = f"{there[0].upper()}{there[1:]}: {_small(title)}"
        out.append((min(hour_of(p, o["when"]) for p, o in found), day, title, body, spot(place)))
    return out


def unit_of(saved, country):
    return saved if saved in ("C", "F") else "F" if country in FAHRENHEIT else "C"


def speed(value, country):
    return f"{round(value * 2.23694)} mph" if country in MILES else f"{round(value * 3.6)} km/h"


def old_words(kept, now):
    """When the forecast was asked for: 'today, 9:31 AM' (on the clock of the phone)."""
    then = datetime.datetime.fromtimestamp(kept["asked"])
    away = (datetime.datetime.fromtimestamp(now).date() - then.date()).days
    return ("today" if away <= 0 else "yesterday" if away == 1 else f"{then.day} {then.strftime('%B')}") + f", {clock_words(then, True)}"
