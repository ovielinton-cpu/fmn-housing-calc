"""Bill Storm: the rules of the game in your galaxy (what you see of it is in storm_page.py).

The bills fly at your worlds. A tap shoots one down before it lands. The game goes from month to month, from January on,
and every month brings more of them, and faster ones. Once a month your salary passes by: catch it and the shield gets
stronger. Every third month a debt comes: a big one that takes many shots, and gets smaller with each.

Bombs fly among them, with words on them that tempt you, as a scam does. They harm nobody, unless you touch one: then it
explodes and takes a part of your points with it.

The more worlds you have discovered (habits.py), the stronger the shield is with which you begin.
"""
import calendar
import math
import random

LONGEST = 13  # letters on a bill
EVERY_DAY = ("Rent", "Fuel", "Data", "Food", "Light bill", "Water bill", "Transport", "Airtime", "Repairs", "Snacks", "Late fee", "Subscription", "Taxi", "Takeaway", "Haircut", "Gas", "Internet", "TV", "Groceries", "Soap")
QUICK = ("Snacks", "Data", "Airtime", "Coffee", "Impulse buy", "Delivery fee", "Bank charge", "Tip", "Taxi", "Sale!")
HEAVY = ("Rent", "School fees", "Car repair", "New phone", "Wedding", "Insurance", "New laptop", "Fridge", "Doctor", "Travel")
SCAMS = ("Free money", "You won!", "Double it!", "Easy loan", "Click here", "Act now!", "Send your PIN", "100% profit", "Last chance", "Get rich", "Free iPhone", "Your OTP?")  # (on the bombs)
SEASON = {1: ("Rent", "School fees", "Rent"), 2: ("Flowers", "Chocolate"), 4: ("Easter trip", "Holiday"), 7: ("Holiday", "Travel"), 8: ("Holiday", "Travel"), 9: ("School fees", "Uniforms", "Books"),
          11: ("Black Friday", "Sale!"), 12: ("Gifts", "Party", "Travel", "New clothes", "Fireworks")}
SAID = {1: "The longest month of them all", 2: "Short, but not cheap", 3: "A debt is on its way", 4: "They get faster", 5: "Keep going", 6: "The next debt is bigger", 7: "Holidays cost money", 8: "Do you feel the heat?",
        9: "Back to school", 10: "Almost there", 11: "Sale! Everything must go", 12: "The most expensive month"}
POINTS = {"bill": 10, "fast": 20, "big": 30, "debt": 200}
CHIP = 5                                       # for every shot that only makes a big one smaller
LOSS = {"bill": 1, "fast": 1, "big": 2, "debt": 4}
BOMB = 50                                      # so many points a bomb takes at least; else a tenth of what you have
BEGIN = 3


def shield_for(worlds):
    """With how strong a shield you begin: 3, and 1 more for every world you have discovered."""
    return BEGIN + max(0, int(worlds))


def month_name(n):
    """The 1st month is January, the 13th "January, year 2"."""
    return calendar.month_name[(n - 1) % 12 + 1] + (f", year {(n - 1) // 12 + 1}" if n > 12 else "")


def month_words(n):
    if n > 12:
        return "Another year, more bills" if (n - 1) % 12 == 0 else "Nobody is safe now"
    return SAID[n]


def sound_name(words):
    """A name of a category, as it fits on a bill; "" when there is nothing to show."""
    words = " ".join(str(words or "").split())
    if len(words) > LONGEST:
        short = words.split("/")[0].split("&")[0].split(" and ")[0].strip()
        words = short if 2 <= len(short) <= LONGEST else words[:LONGEST - 1].rstrip() + "."
    return words


class Storm:
    """One game."""

    def __init__(self, worlds=0, own=(), seed=None):
        """own: what you spend your money on, the most important first (it comes flying too)."""
        self.r = random.Random(seed)
        self.own = [w for w in dict.fromkeys(sound_name(o) for o in own) if w][:8]
        self.shield = self.began = shield_for(worlds)
        self.month = self.score = self.streak = self.longest = 0
        self.shot = self.debts = self.taps = self.landed_on_you = self.paid = self.bombs = 0
        self.over = False

    # ---------------------------------------------------------------- how hard it is
    def speed(self, kind, n=None):
        """How much of the screen's height it flies in a second."""
        n = n or self.month
        usual = min(0.44, 0.128 + 0.0125 * n)
        return usual * {"bill": 1.0, "fast": 1.7, "big": 0.72, "debt": 0.36, "coin": 1.25, "gift": 1.15, "bomb": 0.82}[kind]

    def shots(self, kind, n=None):
        """How many shots it takes."""
        n = n or self.month
        return {"big": 2 if n < 8 else 3, "debt": min(36, 9 + 3 * (n // 3))}.get(kind, 1)

    def plan(self):
        """What comes in this month: [(after how many seconds, what, the word on it)]."""
        n, r = self.month, self.r
        many, pause = min(40, 9 + 2 * n), 0.36 + 1.16 * math.exp(-n / 10)
        fast, big = min(0.34, 0.050 * (n - 1)), min(0.22, 0.045 * (n - 2)) if n > 2 else 0.0
        out, at, last = [], 0.0, ""
        for k in range(many):
            dice = r.random()
            kind = "fast" if dice < fast else "big" if dice < fast + big else "bill"
            word = self.word(kind, last)
            out.append((at, kind, word))
            last = word
            at += pause * r.uniform(0.55, 1.45)
            if n >= 4 and r.random() < 0.10:   # now and then two at once
                at = max(out[-1][0], at - pause * 0.6)
        out.append((at * r.uniform(0.45, 0.80), "coin", "Salary"))
        if n >= 3 and r.random() < 0.55:
            out.append((at * r.uniform(0.60, 0.92), "gift", "Bonus"))
        if n % 3 == 0:
            out.append((at + 0.8, "debt", "Debt"))
        names = r.sample(SCAMS, len(SCAMS))
        for k in range(self.bombs_in(n)):
            out.append((at * r.uniform(0.35 if n == 1 else 0.05, 0.95) + (r.uniform(0.5, 4) if n % 3 == 0 and k % 3 == 0 else 0), "bomb", names[k % len(names)]))  # (some of them fly in front of the debt)
        return sorted(out, key=lambda e: e[0])

    @staticmethod
    def bombs_in(n):
        """How many bombs there are in a month."""
        return 1 if n <= 1 else min(14, n + 1)

    def word(self, kind, last=""):
        season = SEASON.get((self.month - 1) % 12 + 1, ())
        for _ in range(6):
            dice = self.r.random()
            if kind == "bill" and self.own and dice < 0.45:
                word = self.r.choice(self.own)
            elif season and kind != "fast" and dice > 0.72:
                word = self.r.choice(season)
            else:
                word = self.r.choice({"fast": QUICK, "big": HEAVY}.get(kind, EVERY_DAY))
            if word != last:
                return word
        return word

    # ---------------------------------------------------------------- what happens
    def next_month(self):
        self.month += 1
        return self.plan()

    @property
    def times(self):
        """Hits in a row without a miss count more and more."""
        return 1 + min(4, self.streak // 6)

    def hit(self, kind, left=0):
        """A shot has hit one; left: how many shots it still takes. Returns the points."""
        self.taps += 1
        if left > 0:
            self.score += CHIP
            return CHIP
        self.streak += 1
        self.longest = max(self.longest, self.streak)
        points = POINTS[kind] * self.times
        self.score += points
        if kind == "debt":
            self.debts += 1
        else:
            self.shot += 1
        return points

    def missed(self):
        self.taps += 1
        self.streak = 0

    def landed(self, kind):
        """It got through. Returns how much of the shield is gone."""
        lost = min(self.shield, LOSS[kind])
        self.shield -= lost
        self.landed_on_you += 1
        self.streak = 0
        if self.shield <= 0:
            self.over = True
        return lost

    def coin(self):
        """You caught your salary: the shield gets stronger, and at most 3 more than at the beginning."""
        self.taps += 1
        self.paid += 1
        self.score += 25
        if self.shield < self.began + 3:
            self.shield += 1
            return True
        return False

    def gift(self, kinds):
        """The bonus pays all bills that are in the sky. Returns the points."""
        self.taps += 1
        points = sum(POINTS[k] for k in kinds)
        self.shot += len(kinds)
        self.score += points
        return points

    def bomb(self):
        """You touched one: it takes a tenth of your points (and at least BOMB, as far as you have them), and the row of hits
        is over. Returns the points that are gone."""
        self.taps += 1
        self.bombs += 1
        self.streak = 0
        lost = min(self.score, max(BOMB, self.score // 100 * 10))
        self.score -= lost
        return lost

    def month_over(self):
        """What is left of the shield is worth something. Returns the points."""
        points = self.shield * 10
        self.score += points
        return points

    def result(self):
        return {"score": self.score, "month": self.month, "shot": self.shot, "debts": self.debts, "streak": self.longest, "bombs": self.bombs}


def better(new, best):
    """Is this the best game so far?"""
    return new["score"] > 0 and (not best or new["score"] > best.get("score", 0))


def sound_best(saved):
    """The best game, as it was saved; None when there is none."""
    try:
        out = {k: int(saved[k]) for k in ("score", "month")}
        out.update({k: int(saved.get(k) or 0) for k in ("shot", "debts", "streak", "bombs")})
        return out if out["score"] > 0 and 1 <= out["month"] <= 999 else None
    except Exception:
        return None


# ---------------------------------------------------------------- where they fly
def ground(x, wide, high, tall):
    """The edge of the home planet at the bottom: how far down it is at this place. (The picture is a piece of a large
    circle, four times as wide as high.)"""
    R = 1.02 * wide
    drop = R - math.sqrt(max(0.0, R * R - (x - wide / 2) ** 2))
    return high - tall + tall * 0.20 + drop * tall / (0.25 * wide)


def way(r, targets, wide, high, tall, kind="bill"):
    """(x, y, target): where it comes from, beyond the edge of the screen, and where it goes. targets: [(x, y, half its size, key)].
    Everything flies at least half the height of the screen, so that there is time to see it."""
    if kind == "debt" or not targets or r.random() < max(0.26, 1 / (len(targets) + 1)):
        x = wide / 2 if kind == "debt" else r.uniform(0.10, 0.90) * wide
        goal = (x, ground(x, wide, high, tall) + 6, 0, "home")
        if kind == "debt":
            return wide / 2 + r.uniform(-0.12, 0.12) * wide, -max(0.16 * high, 150.0), goal
    else:
        goal = r.choice(targets)
    far = 0.52 * high
    best = None
    for _ in range(50):
        side = r.random()
        if side < 0.62:
            x, y = r.uniform(-0.05, 1.05) * wide, -90.0
        elif side < 0.81:
            x, y = -90.0, r.uniform(0.0, 0.66) * high
        else:
            x, y = wide + 90.0, r.uniform(0.0, 0.66) * high
        d = math.hypot(x - goal[0], y - goal[1])
        if d >= far:
            return x, y, goal
        if best is None or d > best[0]:
            best = (d, x, y)
    return best[1], best[2], goal


def across(r, wide, high, top=0.18, low=0.55):
    """(from, to) for what only passes by: your salary, the bonus and the bombs."""
    left = r.random() < 0.5
    y0, y1 = r.uniform(top, low) * high, r.uniform(top, low) * high
    a, b = (-70.0, y0), (wide + 70.0, y1)
    return (a, b) if left else (b, a)
