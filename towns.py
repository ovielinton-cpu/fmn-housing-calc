"""Finding a town: the list is in places.py. The towns of your own country are there at once; the whole world takes a
moment, so that is read beside the app (load_all). In Nigeria people also know where they live by their state and their local
government: those are in lgas.py."""
import difflib
import math
import re

import countries

_kept = {"own": {}, "all": None, "starts": None, "states": None}

# Parts of large towns, by which people know where they live. They are not in the list of towns (and the weather is the same
# a few kilometres further on).
PARTS = {"NG": """Ajah|6.47|3.57;Victoria Island|6.43|3.42;Ikoyi|6.45|3.44;Lagos Island|6.45|3.40;Apapa|6.45|3.36;Yaba|6.51|3.38;Ebute Metta|6.49|3.38;Festac|6.47|3.28;Amuwo Odofin|6.47|3.30;
Satellite Town|6.45|3.26;Mile 2|6.46|3.31;Ojo|6.46|3.16;Okokomaiko|6.47|3.19;Isolo|6.53|3.32;Okota|6.51|3.31;Ikotun|6.55|3.27;Egbeda|6.59|3.29;Ipaja|6.61|3.27;Iyana Ipaja|6.61|3.29;Ayobo|6.61|3.24;
Abule Egba|6.64|3.30;Ogba|6.63|3.34;Ojodu Berger|6.64|3.36;Magodo|6.62|3.39;Ketu|6.60|3.39;Ojota|6.59|3.38;Mile 12|6.61|3.40;Maryland|6.57|3.37;Gbagada|6.55|3.39;Bariga|6.54|3.39;Somolu|6.54|3.37;
Sangotedo|6.47|3.63;Ibeju-Lekki|6.44|3.92;Mowe|6.81|3.44;Ibafo|6.75|3.42;Arepo|6.70|3.41;Sango Ota|6.70|3.24;Agbara|6.51|3.11;
Gwarinpa|9.11|7.41;Wuse|9.08|7.47;Garki|9.03|7.49;Maitama|9.09|7.50;Asokoro|9.04|7.52;Kubwa|9.15|7.33;Lugbe|8.98|7.37;Nyanya|9.02|7.57;Karu|9.02|7.61;Mararaba|9.03|7.60;Gwagwalada|8.94|7.08;Bwari|9.28|7.38;
Jabi|9.07|7.42;Utako|9.07|7.44;Lokogoma|8.97|7.46;Trans Amadi|4.81|7.04;Rumuokoro|4.87|7.00;Obio Akpor|4.85|6.99;Diobu|4.79|6.99;Eleme|4.79|7.12;Bodija|7.42|3.91;Effurun|5.56|5.78;Oron|4.82|8.23;Otukpo|7.19|8.13"""}
# What people at home call these towns, where the list only has the English name.
AT_HOME = {"munchen": "Munich", "nurnberg": "Nuremberg", "wien": "Vienna", "roma": "Rome", "milano": "Milan", "torino": "Turin", "firenze": "Florence", "napoli": "Naples", "venezia": "Venice",
           "genova": "Genoa", "lisboa": "Lisbon", "praha": "Prague", "warszawa": "Warsaw", "kobenhavn": "Copenhagen", "goteborg": "Gothenburg", "bruxelles": "Brussels", "brussel": "Brussels",
           "antwerpen": "Antwerp", "den haag": "The Hague", "geneve": "Geneva", "genf": "Geneva", "bucuresti": "Bucharest", "beograd": "Belgrade", "athina": "Athens", "moskva": "Moscow", "kiev": "Kyiv",
           "bombay": "Mumbai", "calcutta": "Kolkata", "madras": "Chennai", "bangalore": "Bengaluru", "peking": "Beijing", "saigon": "Ho Chi Minh City", "rangoon": "Yangon", "le caire": "Cairo", "alger": "Algiers",
           "tanger": "Tangier", "marrakech": "Marrakesh", "lourenco marques": "Maputo", "salisbury": "Harare", "leopoldville": "Kinshasa", "ciudad de mexico": "Mexico City", "la habana": "Havana"}


class Town:
    __slots__ = ("name", "also", "country", "lat", "lon", "clock", "size", "plain", "bare", "state")

    def __init__(self, line, country, state=""):
        name, lat, lon, clock, size = line.split("|")
        self.name, _, self.also = name.partition("=")
        self.country, self.lat, self.lon, self.clock, self.size, self.state = country, float(lat), float(lon), int(clock), int(size), state
        self.plain = spelled(f"{self.name} {self.also}" if self.also else self.name)
        self.bare = [spelled(n).replace(" ", "") for n in (self.name, self.also)] if self.also else [self.plain.replace(" ", "")]


_ODD = str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ð": "d", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i", "þ": "th", "ħ": "h", "ə": "a"})


def spelled(name):
    """For comparing: 'Ado-Ekiti' and 'ado ekiti' are the same."""
    if name.isascii():
        return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    return re.sub(r"[^a-z0-9]+", " ", countries.plain(name).translate(_ODD).replace("'", "")).strip()


def _sounds(bare):
    """Without the letters that people leave out or write twice."""
    return re.sub(r"(.)\1+", r"\1", bare.replace("ph", "f").replace("ck", "k").replace("h", ""))


def _blocks():
    """Where each country begins and ends in the long text."""
    import places
    if _kept["starts"] is None:
        _kept["starts"] = {m.group(1): m.end() + 1 for m in re.finditer(r"^\*([A-Z]{2})$", places.TOWNS, re.M)}
    return places.TOWNS, _kept["starts"]


def of_country(country):
    """Its towns, the largest first."""
    if country not in _kept["own"]:
        text, starts = _blocks()
        at = starts.get(country)
        if at is None:
            return []
        end = text.find("\n*", at)
        own = [Town(line, country) for line in text[at:end if end > 0 else None].split("\n") if line]
        known = {t.plain for t in own}
        more = (one.strip().split("|") for one in PARTS.get(country, "").split(";") if one.strip())
        _kept["own"][country] = own + [Town(f"{name}|{lat}|{lon}|{own[0].clock}|1", country) for name, lat, lon in more if spelled(name) not in known]
    return _kept["own"][country]


def states(country):
    """{"Abia State": [its local governments, by the alphabet], ...} for Nigeria, {} for other countries."""
    if country != "NG":
        return {}
    if _kept["states"] is None:
        import lgas
        out, clock = {}, of_country(country)[0].clock
        for line in lgas.AREAS.split("\n"):
            if line[:1] == "*":
                out[line[1:]] = own = []
                state = line[1:]
            elif line:
                own.append(Town(f"{line}|{clock}|3", country, state))
        _kept["states"] = out
    return _kept["states"]


def state_of(place):
    """In which state a town of Nigeria is, as far as the nearest local government tells. "" elsewhere."""
    if place.get("state"):
        return place["state"]
    near = [(math.hypot((t.lon - place["lon"]) * math.cos(math.radians(t.lat)), t.lat - place["lat"]), t.state) for own in states(place.get("country")).values() for t in own]
    return min(near)[1] if near else ""


def states_called(words, country):
    """The states whose name begins like this, for somebody who types one."""
    asked = spelled(words)
    return [s for s in states(country) if len(asked) > 1 and spelled(s).startswith(asked)]


def load_all():
    """The whole world. (In a thread of its own: it takes a phone a second.)"""
    if _kept["all"] is None:
        _text, starts = _blocks()
        _kept["all"] = [t for c in starts for t in of_country(c)]
    return _kept["all"]


def find(words, country, most=40):
    """The towns with that name: in your own country first, then elsewhere, the large ones first. Without words: the
    largest of your country."""
    own, asked = of_country(country), spelled(words)
    if not asked:
        return own[:most]
    bare = asked.replace(" ", "")

    def fits(t):
        """0: it begins like this; 1: a word of it does; None: no"""
        if any(b.startswith(bare) for b in t.bare):
            return 0
        return 1 if f" {asked}" in t.plain else None
    english = AT_HOME.get(asked)
    hits = [(0, 1, -99, n, t) for n, t in enumerate(_kept["all"] or []) if english and t.name == english and t.size >= 4]
    governments = [t for g in states(country).values() for t in g if fits(t) is not None]
    same = lambda t: any(set(g.bare) & set(t.bare) and far(g, t) < 30 for g in governments)  # then the one that says its state
    hits += [(fits(t), 0, -t.size - 10 * (bare in t.bare), n, t) for n, t in enumerate(own) if fits(t) is not None and not (governments and same(t))]
    hits += [(fits(t), 0, -t.size - 10 * (bare in t.bare), n, t) for n, t in enumerate(governments, len(own))]
    hits += [(fits(t), 1, -t.size, n, t) for n, t in enumerate(_kept["all"] or []) if t.country != country]
    hits = [h for h in hits if h[0] is not None]
    if not any(h[4].country == country and not h[4].state or bare in h[4].bare for h in hits) and len(bare) > 3:  # Oshogbo or Osogbo, Shaki or Saki; then a letter that is wrong
        sounds = _sounds(bare)
        alike = [t for t in own if any(_sounds(b) == sounds or len(sounds) > 3 and _sounds(b).startswith(sounds) for b in t.bare)]
        if not alike and not hits:
            names = {b: t for t in reversed(own) for b in t.bare}
            alike = [names[b] for b in difflib.get_close_matches(bare, names, 4, 0.8)]
        hits += [(0, 0, -t.size, n, t) for n, t in enumerate(alike)]
    hits.sort(key=lambda h: (h[1] if len(asked) < 4 else 0 if h[1] == 0 else 1, h[0], h[2], h[3]))
    out = []
    for h in hits:
        if not any(h[4] is t for t in out[:6]):  # (a name from home finds its town twice)
            out.append(h[4])
        if len(out) == most:
            break
    return out


def far(a, b):
    """Kilometres, near enough."""
    x = (a.lon - b.lon) * math.cos(math.radians((a.lat + b.lat) / 2))
    return math.hypot(x, a.lat - b.lat) * 111.2


def near(town):
    """'near Lagos' for a smaller place, or its state, so that two with one name can be told apart. "" when there is nothing
    large."""
    if town.state:
        return town.state
    if town.size >= 7:  # everybody knows it
        return ""
    larger = [(far(town, t), t.size, t.name) for t in of_country(town.country) if t.size > max(town.size, 4) and t is not town]
    away, _size, name = min((x for x in larger if x[1] >= 7 and x[0] < 60), default=min(larger, default=(999, 0, "")))
    return f"near {name}" if away < 130 else ""


def to_keep(town):
    """What weather.town() reads."""
    import places
    clock = [[int(x) for x in part.split(":")] for part in places.CLOCKS[town.clock].split(";")]
    return {"name": town.name if not town.also or town.also not in ("Ikorodu", "Ife") else town.also, "country": town.country, "lat": town.lat, "lon": town.lon, "clock": clock, **({"state": town.state} if town.state else {})}
