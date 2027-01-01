"""Several entries in one line, the way people write and speak: "lunch 1500, bus 300 and 5k fuel". It is used for what is typed
under the evening question, in the notification itself, and for the note in the window behind the + button. Nothing in here
knows about the screen, and nothing is asked of the internet."""
import re
from types import SimpleNamespace

import countries

MOST = 30            # entries in one line
LONGEST = 60         # letters of a note

_UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
          "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50,
          "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_TIMES = {"hundred": 100, "thousand": 1000, "k": 1000, "grand": 1000, "million": 1_000_000, "m": 1_000_000}
# a number with one of these behind it says how many, not how much
_MEASURE = ("kg|kgs|g|grams?|l|ltrs?|lit(?:re|er)s?|cl|ml|m|cm|mm|met(?:re|er)s?|yards?|inch(?:es)?|ft|pcs?|pieces?|packs?|packets?|bags?|sachets?|cups?|derica|mudu|cartons?|crates?|dozens?|tubers?|bottles?|cans?|"
            "tins?|plates?|wraps?|bunch(?:es)?|baskets?|trips?|times|days?|weeks?|months?|years?|hours?|hrs?|mins?|minutes?|people|persons?|gb|mb|am|pm|st|nd|rd|th|%")
# words that say nothing about what it was for, at the beginning and at the end
_BEFORE = {"i", "we", "spent", "spend", "bought", "buy", "paid", "pay", "used", "just", "also", "and", "then", "for", "on", "of", "the", "a", "an", "my", "our", "about", "like", "is", "was", "today", "it", "only", "plus", "with", "to"}
_AFTER = {"for", "at", "is", "was", "cost", "costs", "on", "of", "about", "and", "the", "a", "today", "only", "each", "by", "to", "with", "naira", "na"}
_CAME = re.compile(r"\b(received?|salary|wages|income|sold|sales?|refund(?:ed)?|got paid|paid me|gave me|sent me|credited)\b", re.I)
_NOTHING = re.compile(r"\W*(i\s+)?((did\s*n.?t|did not|no|never)\s+(spend|buy|chop)\s*(anything|nothing|money|a thing)?|(have\s+)?(spent|bought)?\s*(nothing|nothin|notin|notting|none|nil|zero|no|nope|nada|0|no spending|no money|not a \w+))"
                      r"(\s+(today|at all|yet|o+))*\W*", re.I)


def example():
    """"lunch 1500, bus 300", with amounts that fit this country."""
    lunch, bus = (1500, 300) if countries.money().size == 1000 else (countries.example(10_000), countries.example(3_000))
    return f"lunch {lunch}, bus {bus}"


def _marks():
    """What people write before and after an amount: ₦1500, N1500, #1500, 1500 naira, 1500/=."""
    m = countries.money()
    signs = {"₦", "$", "£", "€", "₵", "#", "=N=", m.sign, m.code} | ({"N"} if m.code == "NGN" else {"R"} if m.code == "ZAR" else {"Ksh", "Kshs"} if m.code == "KES" else {"GHC"} if m.code == "GHS" else set())
    words = {"naira", "nairas", "bucks", "cedis?", "shillings?", "bob", "rands?", "dollars?", "pounds?", "euros?", "francs?", "cfa", "fcfa", "kwachas?", "pesewas?", re.escape(m.code), re.escape(m.sign), *(re.escape(w) for w in m.name.lower().split()[-1:])}
    return "|".join(re.escape(s) for s in sorted(signs, key=len, reverse=True)), "|".join(sorted(words, key=len, reverse=True))


_kept = {}


def _patterns():
    m = countries.money()
    if _kept.get("for") != m.code:
        before, after = _marks()
        # 1,500 or 1.500 (a dot with three digits behind it means thousands, unless this money has three decimals), 12.50, 1500
        point = r"(?:[.]\d{3}(?!\d))*" if m.decimals < 3 else ""
        cents = r"(?:[.,]\d{2}(?!\d)|[.]\d{1,3}(?!\d))?" if m.size <= 10 else r"(?:[.]\d{1,2}(?!\d))?"
        number = rf"\d{{1,3}}(?:,\d{{3}}(?!\d))+(?:[.]\d{{1,2}}(?!\d))?|\d{{1,3}}(?:[ ]000(?!\d))+|\d{{1,3}}{point}(?!\d){cents}|\d+{cents}"
        _kept.update({"for": m.code, "number": re.compile(number), "before": re.compile(rf"(?:(?<![^\W\d_])(?:{before})|[+])\s*$", re.I),
                      "after": re.compile(rf"\s*(?:(?:{after})\b|₦|/=|/-|-/)", re.I)})
    return _kept


def _value(text):
    m = countries.money()
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d{1,2})?", text):
        return float(text.replace(",", ""))
    if m.decimals < 3 and re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        return float(text.replace(".", ""))
    return float(text.replace(" ", "").replace(",", "."))


def _spoken(text):
    """"two thousand five hundred" -> 2500, for a line without a single digit."""
    total = part = 0
    for w in re.findall(r"[a-z]+", text.lower()):
        if w in _UNITS:
            part += _UNITS[w]
        elif w == "hundred" and part:
            part *= 100
        elif w in ("thousand", "million", "grand") and part:
            total, part = total + part * _TIMES[w], 0
        elif w != "and":
            return None
    return total + part or None


_number_words = re.compile(r"\b(?:(?:%s)(?:[\s-]+(?:and\s+)?(?:%s|hundred|thousand|million|grand))+)\b" % (("|".join(_UNITS),) * 2), re.I)


def _tokens(text, least):
    """[("w", words) or ("n", amount, came in?)]: what is an amount, and what are words."""
    p, out, at, words = _patterns(), [], 0, ""
    if not re.search(r"\d", text):
        text = _number_words.sub(lambda g: str(_spoken(g.group()) or g.group()), text)

    def add_words(piece):
        nonlocal words
        words += piece

    def add_number(value, plus):
        nonlocal words
        if words.strip():
            out.append(["w", words.strip()])
        words = ""
        out.append(["n", value, plus])
    while True:
        g = p["number"].search(text, at)
        if not g:
            add_words(text[at:])
            break
        start, end = g.span()
        before = text[at:start]
        mark = p["before"].search(before)
        front = before[:mark.start()] if mark else before
        glued = bool(front) and front[-1].isalpha() and not mark        # mp3, B12
        value = _value(g.group())
        times = re.match(r"\s?(k|thousand|grand|hundred|million)\b|(m)\b", text[end:], re.I)
        rest = end
        if times and not (times.group(2) and re.search(r"\d", text[:start] + text[end:])):       # "cable 5m 2000": metres
            value, rest = value * _TIMES[(times.group(1) or times.group(2)).lower()], end + times.end()
            more = re.match(r"\s*(?:and\s+)?(\d)\s*hundred\b", text[rest:], re.I) if value >= 1000 else None       # 2 thousand 5 hundred
            if more:
                value, rest = value + 100 * int(more.group(1)), rest + more.end()
        coming = text[rest:]
        sign = p["after"].match(coming)
        digits = re.sub(r"\D", "", g.group())
        measure = None if sign or times else re.match(rf"\s?(?:{_MEASURE})(?![\w])", coming, re.I)
        letters = re.match(r"[^\W\d_]+", coming) if not sign else None                                 # 7up, 3pin, 1500fuel
        clock = re.match(r":\d\d", coming) or (len(digits) >= 10 and digits[0] == "0") or re.match(r"[/-]\d", coming) and not sign
        product = None if sign else re.match(r"\s*(?:[x×*@]|at)\s*(?=[₦#nN]?\d)", coming, re.I)
        if product and value <= 200 and not glued:                                                         # 3 x 500
            other = p["number"].search(text, rest + product.end())
            if other and _value(other.group()) * value >= least:
                tail = re.match(r"\s?k\b", text[other.end():], re.I)
                add_words(front)
                add_number(value * _value(other.group()) * (1000 if tail else 1), bool(mark and "+" in mark.group()))
                at = other.end() + (tail.end() if tail else 0)
                sign = p["after"].match(text[at:])
                at += sign.end() if sign else 0
                continue
        twice = None if sign else re.match(r"\s*[x×*]\s*(\d{1,2})(?!\d)", coming, re.I)               # 200 x2
        if twice and value >= least and not glued:
            value, rest = value * int(twice.group(1)), rest + twice.end()
            coming, letters, measure = text[rest:], None, None
        if value < least or value > 1e12 or clock or measure or glued and value < least * 10 or letters and (value < least * 10 or len(letters.group()) < 3):
            add_words(text[at:rest])
            if clock and not isinstance(clock, bool):
                add_words(clock.group())
                rest += clock.end()
            at = rest
            continue
        add_words(front)
        add_number(value, bool(mark and "+" in mark.group()))
        at = rest + (sign.end() if sign else 0)
    if words.strip():
        out.append(["w", words.strip()])
    return out


def _clean(words):
    """"I bought the fuel for" -> "Fuel"."""
    parts = re.sub(r"\s+", " ", words).strip(" .,:;=-–—_|+*/()[]\"'“”!?\t\n").split(" ")
    while parts and parts[0].lower().strip(":,.-=") in _BEFORE | {""}:
        parts.pop(0)
    while parts and parts[-1].lower().strip(":,.-=") in _AFTER | {""}:
        parts.pop()
    text = " ".join(parts).strip(" .,:;=-–—_|+*/\"'“”")
    return (text[:1].upper() + text[1:])[:LONGEST].strip()


def _pieces(text):
    """Cut where a new one begins: at commas, lines and "and", but "rice and beans 1500" is one."""
    text = re.sub(r"[\u00a0\u2007\u2009\u202f]", " ", str(text or ""))
    comma = r",(?!\d{3}(?!\d)|(?<=\d,)\d\d(?!\d))" if countries.money().size <= 10 else r",(?!\d{3}(?!\d))"        # 2,50 is one amount in Europe
    rough = re.split(rf"[\n;•|]+|(?<=\S)[.]\s+|\s/\s|{comma}|(?<!\d),(?=\d)|(?<=\d{{4}}),", text)
    out = []
    for piece in rough:
        for k, part in enumerate(re.split(r"\s(?:and|&|plus|then|also)\s", piece or "", flags=re.I)):
            had = re.search(r"\d", out[-1]) if out else None
            if k and out and not had:
                out[-1] += " and " + part
            elif part.strip():
                out.append(part)
    return out


def read(text, kind="expense"):
    """{"entries": [{"note", "amount", "type"}], "left": [words without an amount], "nothing": was "nothing" the answer}."""
    text = str(text or "")[:1000]
    least = max(countries.money().size / 50, 0.01)  # "Flat 12", "Iphone 13": nothing costs ₦13
    found, left, waiting = [], [], ""
    if _NOTHING.fullmatch(text):
        return SimpleNamespace(entries=[], left=[], nothing=True)
    number_first = False
    for piece in _pieces(text):
        tokens = _tokens(piece, least)
        tokens = [t for t in tokens if t[0] == "n" or _clean(t[1])]
        numbers = [t for t in tokens if t[0] == "n"]
        if not numbers:
            words = " ".join(t[1] for t in tokens)
            if words and found and number_first:        # "1500 rice, beans, oil"
                found[-1][0] += ", " + words
            elif words:                                # "rice, beans, oil 5000"
                waiting += (", " if waiting else "") + words
            continue
        # "iphone 13 250000", "30 eggs 3000": the first number belongs to the words
        k = 0
        while k + 1 < len(tokens) and len(numbers) > 1:
            a, b = tokens[k], tokens[k + 1]
            pair = a[0] == b[0] == "n" and k and tokens[k - 1][0] == "w" and b[1] >= 10 * a[1] and a[1] < 1000 * least
            three = k == 0 and [t[0] for t in tokens] == ["n", "w", "n"] and a[1] < tokens[2][1] and a[1] < (100 if least >= 1 else 21) and a[1] == int(a[1])
            if pair:
                tokens[k - 1:k + 1] = [["w", f"{tokens[k - 1][1]} {a[1]:g}"]]
            elif three:
                tokens[0:2] = [["w", f"{a[1]:g} {b[1]}"]]
            else:
                k += 1
                continue
            numbers.remove(a)
        number_first = tokens[0][0] == "n" and not waiting
        mine = []
        if number_first:
            for t in tokens:
                if t[0] == "n":
                    mine.append(["", t[1], t[2]])
                else:
                    mine[-1][0] += (" " if mine[-1][0] else "") + t[1]
        else:
            words = ""
            for t in tokens:
                if t[0] == "w":
                    words = (words + " " + t[1]).strip()
                else:
                    mine.append([words, t[1], t[2]])
                    words = ""
            if words and re.match(r"(for|from|to|at|with|by|on|in)\b", words, re.I):        # "fuel 5000 at Total"
                mine[-1][0] += " " + words
            elif words:
                left.append(_clean(words))
        if waiting:
            mine[0][0] = waiting + (", " + mine[0][0] if mine[0][0] else "")
            waiting = ""
        found += mine
    if waiting:
        left.append(_clean(waiting))
    entries = []
    for words, amount, plus in found[:MOST]:
        amount = round(amount, countries.money().decimals)
        if amount > 0:
            entries.append({"note": _clean(words), "amount": amount, "type": "income" if plus or kind == "income" or _CAME.search(words) else "expense"})
    return SimpleNamespace(entries=entries, left=[w for w in left if re.search(r"[^\W\d_]", w)], nothing=False)


# ---------------------------------------------------------------------------
# WHICH CATEGORY
# ---------------------------------------------------------------------------
# What people buy from day to day. (The to-do list has its own words, for bills and plans: see guess_todo_category in main.py.)
_EVERY_DAY = (
    ("Housing", "rent|landlord|landlady|caution fee|agent fee"),
    ("Fee", "school fees?|fees?|tuition|levy|levies|dues|fine|stamp duty|bank charges?|charges?"),
    ("Airtime/Data", "airtime|data|recharge|recharge card|credit card|mtn|glo|airtel|9mobile|etisalat|safaricom|sub|subscription|call card|bundles?"),
    ("Utilities", "light|light bill|nepa|phcn|electricity|electric|power|token|prepaid|meter|dstv|gotv|startimes|cable|wifi|internet|cooking gas|gas|kerosene|charcoal|waste|lawma|water bill|water rate|generator|gen"),
    ("Transport", "transport|transportation|tfare|t-fare|fare|bus|okada|keke|danfo|brt|taxi|cab|uber|bolt|indrive|boda|bodaboda|boda boda|matatu|trotro|tro-tro|dala dala|tuktuk|bike|train|flight|ferry|fuel|petrol|diesel|engine oil|mechanic|"
                  "vulcani[sz]er|tyres?|tires?|car wash|parking|park|toll|driver"),
    ("Health", "drugs?|medicines?|medication|pharmacy|chemist|hospital|clinic|doctor|dentist|lab|lab test|test|scan|injection|panadol|paracetamol|malaria|glasses|hmo"),
    ("Food", "food|foodstuffs?|chop|swallow|lunch|breakfast|dinner|supper|brunch|snacks?|water|pure water|drinks?|cokes?|coca cola|fanta|sprite|pepsi|7up|malt|malta|beer|wine|juice|tea|coffee|milk|sugar|salt|milo|bournvita|bread|eggs?|rice|beans|garri|gari|yams?|plantains?|boli|"
             "eba|amala|fufu|semo|semovita|poundo|ugali|nshima|sadza|jollof|waakye|kenkey|banku|chapati|soup|stew|pepper|tomato(?:es)?|onions?|maggi|palm oil|groundnut oil|groundnuts?|vegetable oil|oil|ogbono|egusi|okra|okro|vegetables?|ugu|fish|stockfish|"
             "crayfish|meat|beef|goat meat|chicken|turkey|ponmo|suya|kilishi|shawarma|pizza|burger|pies?|meat pie|gala|biscuits?|chin ?chin|puff ?puff|buns?|akara|moi ?moi|okpa|masa|ofada|dodo|pepper ?soup|nkwobi|asun|indomie|noodles|spaghetti|pasta|flour|corn|maize|mama put|buka|canteen|restaurant|eatery|kfc|"
             "provisions?|grocer(?:y|ies)|market|supermarket|shoprite|fruits?|oranges?|bananas?|apples?|mango(?:es)?|pineapples?|watermelon|ice cream|yogh?urt|zobo|kunu|kunun|palm wine|suga"),
    ("Entertainment", "movies?|cinema|netflix|showmax|spotify|club|party|outing|games?|football|viewing cent(?:re|er)|bet|betting|bet9ja|sportybet|lotto|lottery|concert|beach"),
    ("Miscellaneous", "offering|tithes?|church|mosque|sadaqah|sadaka|zakat|donation|charity|gifts?|barbers?|barbing|haircut|hair|salon|saloon|make ?up|nails|cream|perfume|cloth(?:es)?|cloths|clothing|dress|shirts?|trousers?|shoes?|slippers|bags?|tailor|laundry|dry clean(?:ing|er)?|"
                      "soap|detergent|tissue|toiletries|toothpaste|pampers|diapers?|toys?|stationery|books?|pens?"))
_daily = [(cat, re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.I)) for cat, words in _EVERY_DAY]
_IN = (("Salary", re.compile(r"\b(salary|wages|pay ?slip|pay ?day)\b", re.I)), ("Borrowed", re.compile(r"\b(borrowed|loan)\b", re.I)), ("Business", re.compile(r"\b(sold|sales?|business|customers?|profit)\b", re.I)))


def learn(entries, most=3000):
    """What you call things: {type: ({note: category}, {word: category})}, from the entries you named yourself. The newest count first."""
    notes, votes = {"expense": {}, "income": {}}, {"expense": {}, "income": {}}
    for t in (entries or [])[:most]:
        if not isinstance(t, dict) or not t.get("category") or t["category"] == "Other":
            continue
        note = re.sub(r"^\s*Auto:\s*", "", str(t.get("note") or ""))
        if not note or t.get("alert") and re.sub(r"^\s*Auto:\s*", "", str(t["alert"])) == note or str(t.get("note")).startswith("Auto:") and not t.get("alert"):
            continue  # the words of the bank
        kind = "income" if t.get("type") == "income" else "expense"
        notes[kind].setdefault(" ".join(note.lower().split()), t["category"])
        for w in set(re.findall(r"[^\W\d_]{3,}", note.lower())) - _BEFORE - _AFTER:
            mine = votes[kind].setdefault(w, {})
            mine[t["category"]] = mine.get(t["category"], 0) + 1
    sure = {}
    for kind, words in votes.items():
        sure[kind] = {}
        for w, cats in words.items():
            best = max(cats, key=cats.get)
            if cats[best] >= 2 and cats[best] >= 0.7 * sum(cats.values()):
                sure[kind][w] = best
    return {k: (notes[k], sure[k]) for k in notes}


def category(note, kind, names, learned=None, guess=None):
    """The category for these words. names: the ones there are. learned: see learn(). guess: a last opinion."""
    low = " ".join(str(note or "").lower().split())
    if not low:
        return "Other"
    notes, words = (learned or {}).get(kind) or ({}, {})
    if notes.get(low) in names:
        return notes[low]
    spoken = re.findall(r"[^\W_]+", low)
    for name in names:                                       # "wife 2000" when there is a category "Wife"
        if name != "Other" and any(part in spoken for part in re.findall(r"[^\W_]{3,}", name.lower())):
            return name
    for w in spoken:
        if words.get(w) in names:
            return words[w]
    if kind == "income":
        return next((cat for cat, p in _IN if cat in names and p.search(low)), "Other")
    hits = [(p.search(low), cat) for cat, p in _daily if cat in names]
    hits = [(-(g.end() - g.start()), g.start(), cat) for g, cat in hits if g]  # the longest words say most: "meat pie", "school fees"
    if hits:
        return min(hits)[2]
    last = guess(note) if guess else "Other"
    return last if last in names else "Other"
