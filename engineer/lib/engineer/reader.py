"""Reads sums the way an engineer writes or says them, and works them out.

Two rules keep it honest. Every word must be understood, or the whole request is
refused (Unclear). Any reading that could be taken another way adds a note.
"""
import math
import re

from .units import (ANGLE, AREA, ATOMS, FORCE, LENGTH, METRIC, MONEY, NONE, SHOW, STRESS, TEMPERATURE, TIME, UNITS, VOLUME, bridge, from_parts, kind, number,
                    shift, write)


class Unclear(Exception):
    """Not a calculation, as far as we can tell."""


class Refused(Exception):
    """A calculation, but one with no right answer."""


# ---- Text to tokens

CHARACTERS = str.maketrans({
    "×": "x", "÷": "/", "−": "-", "–": "-", "—": "-", "·": "*", "⋅": "*", "∙": "*", "⁄": "/", "’": "'", "‘": "'", "′": "'", "`": "'", "″": '"', "”": '"', "“": '"',
    "º": "°", "²": "^2", "³": "^3", "⁴": "^4", "√": "sqrt ", "π": " pi ", "\u00a0": " ", "\u2011": "-", "ø": "#", "Ø": "#",
    **{chr(base + n): str(n) for base in (0x0660, 0x06F0) for n in range(10)},
    **{sign: f" {top}/{bottom}" for sign, top, bottom in (("½", 1, 2), ("¼", 1, 4), ("¾", 3, 4), ("⅓", 1, 3), ("⅔", 2, 3), ("⅛", 1, 8), ("⅜", 3, 8), ("⅝", 5, 8), ("⅞", 7, 8))}})
PHRASES = {"multiplied by": "*", "divided by": "/", "to the power of": "^", "square root of": "sqrt", "percentage": "percent",
           "times": "*", "plus": "+", "negative": "minus", "metric tons": "tonne", "metric ton": "tonne",
           "short tons": "ton", "short ton": "ton", "fluid ounces": "floz", "fluid ounce": "floz", "fl oz": "floz", "survey feet": "usft", "survey foot": "usft",
           "us usft": "usft", "decimal feet": "feet", "decimal inches": "inches"}
_PHRASE = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, PHRASES), key=len, reverse=True)) + r")\b", re.I)
# dates, phone numbers, times, network addresses: numbers that are not sums
_NOT_SUMS = re.compile(r"(?<![\d.,])(?:(?:\d\d?|\d{4})([/-])\d\d?\1\d{2,4}(?!\d)|(?:\+?1[-. ])?\(?\d{3}\)?[-. ]?\d{3}[-.]\d{4}(?!\d)|\d{3}-\d{4}(?![\d.])|\d+\.\d+\.\d+|\d{1,2}:\d\d\s*[ap]\.?m)|://|@[a-z]", re.I)
_TOKEN = re.compile(r"\s*(?:((?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?(?:e[+-]?\d+(?![\w.]))?|\.\d+)|([^\W\d_]+)|(.))", re.I)


class Token:
    __slots__ = ("kind", "value", "raw", "gap")     # kind: n number, w word, s sign. gap: a space came before it

    def __init__(self, kind, value, raw, gap):
        self.kind, self.value, self.raw, self.gap = kind, value, raw, gap

    def __repr__(self):
        return self.raw


def clean(text):
    if len(text) > 400:
        raise Unclear("That is too long for one sum.")
    text = " ".join(text.translate(CHARACTERS).split()).replace("''", '"').lstrip(" =").rstrip(" =?!.;")
    if _NOT_SUMS.search(text):
        raise Unclear("That looks like a date, a time or a phone number, not a sum. For a sum, put spaces around each sign.")
    text = re.sub(r"(?<=[a-z])\.(?!\d)", " ", text, flags=re.I)          # ft. in. cu. yd.
    return _PHRASE.sub(lambda m: f" {PHRASES[m[0].lower()]} ", text)


def tokens(text):
    """Every piece of the text, with number words already turned into numbers."""
    found, at = [], 0
    text = text.rstrip()
    while at < len(text):
        match = _TOKEN.match(text, at)
        gap, at = match.end() - match.start() > len(match[match.lastindex]), match.end()
        raw = match[match.lastindex]
        if match[1]:
            if re.match(r"[.,]?\d", text[at:]):
                raise Unclear(f"I cannot read the number near {raw}{text[at:at + 4]}. Use commas only for thousands.")
            found.append(Token("n", float(raw.replace(",", "")), raw, gap))
        elif match[2]:
            word = raw.lower()
            if len(word) > 1 and word[-1] == "x" and word[:-1] in UNITS and re.match(r"\s*[\d.(]", text[at:]):    # 20ftx30ft
                found += [Token("w", word[:-1], raw[:-1], gap), Token("w", "x", "x", False)]
                continue
            found.append(Token("w", word, raw, gap))
            power = re.match(r"([234])(?![\w.])", text[at:])
            if power and word in UNITS and UNITS[word].dim in (LENGTH, TIME):      # ft2, in4, s2
                found += [Token("s", "^", "^", False), Token("n", float(power[1]), power[1], False)]
                at += 1
        else:
            found.append(Token("s", raw, raw, gap))
    if any(t.value in ("f", "c", "fahrenheit", "celsius", "degf", "degc") for t in found):       # 300 K in F
        for t in found:
            t.value = "kelvin" if t.value == "k" else t.value
    return number_words(found)


ONES = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                   "seventeen eighteen nineteen".split())}
TENS = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SCALES = {"thousand": 1e3, "million": 1e6}
PARTS = {"half": 2, "halves": 2, "third": 3, "thirds": 3, "quarter": 4, "quarters": 4, "fourth": 4, "fourths": 4, "fifth": 5, "fifths": 5, "sixth": 6, "sixths": 6,
         "eighth": 8, "eighths": 8, "tenth": 10, "tenths": 10, "sixteenth": 16, "sixteenths": 16}
NUMBER_WORDS = {*ONES, *TENS, *SCALES, *PARTS, "hundred", "point"}


def number_words(given):
    """five thousand -> 5000, six and a half -> 6.5, three eighths -> 3/8, 2.5 million -> 2500000"""
    given = [t for i, t in enumerate(given) if not (t.raw == "-" and 0 < i < len(given) - 1 and not t.gap and not given[i + 1].gap        # twenty-four
                                                    and given[i - 1].value in NUMBER_WORDS and given[i + 1].value in NUMBER_WORDS)]
    word = lambda i: given[i].value if i < len(given) and given[i].kind == "w" else None

    def small(i):
        if word(i) in ONES:
            return ONES[word(i)], i + 1
        if word(i) in TENS:
            return (TENS[word(i)] + ONES[word(i + 1)], i + 2) if 0 < ONES.get(word(i + 1), 0) < 10 else (TENS[word(i)], i + 1)
        if word(i) in ("a", "an") and word(i + 1) in {"hundred", *SCALES, *PARTS}:
            return 1, i + 1
        return None, i

    def hundreds(i):
        value, i = small(i)
        if value is not None and word(i) == "hundred":
            rest, j = small(i + 2 if word(i + 1) == "and" else i + 1)
            fraction = word(j) in PARTS
            value, i = (value * 100 + rest, j) if rest is not None and rest < 100 and not fraction and word(i + 1) not in ("a", "an") else (value * 100, i + 1)
        return value, i

    def whole(i):
        value, start = (given[i].value, i + 1) if given[i].kind == "n" else hundreds(i)
        i = start
        if value is not None and given[i - 1].kind == "n" and word(i) == "hundred":
            value, i = value * 100, i + 1
        while value is not None and word(i) in SCALES:
            value, i = value * SCALES[word(i)], i + 1
            rest, j = hundreds(i + 1 if word(i) == "and" else i)
            if rest is not None and word(j) not in PARTS and word(i) not in ("a", "an") and given[start - 1].kind == "w":
                value, i = value + rest * SCALES.get(word(j), 1), j + (word(j) in SCALES)
        return value, i

    done, i = [], 0
    while i < len(given):
        token, start = given[i], i
        value, i = whole(i)
        text = None
        if word(i) == "point" and (value is not None or word(i + 1) in ONES):        # two point five
            digits, i = "", i + 1
            while i < len(given) and (ONES.get(word(i), 10) < 10 or given[i].kind == "n" and given[i].raw.isdigit()):
                digits, i = digits + (given[i].raw if given[i].kind == "n" else str(ONES[word(i)])), i + 1
            value = float(f"{int(value or 0)}.{digits}") if digits else None
        elif word(i) in PARTS and (value is None or value == int(value) and (value == 1 or word(i)[-1] == "s")):    # three eighths, half
            top = 1 if value is None else int(value)
            if value is not None or word(i) == "half":
                value, text, i = top / PARTS[word(i)], f"{top}/{PARTS[word(i)]}", i + 1
                if word(i) in ("a", "an"):       # half an inch
                    i += 1
        if value is not None and text is None and word(i) == "and":      # six and a half, 6 and 3/4
            top, j = small(i + 1)
            if top is None and j < len(given) and given[j].kind == "n":
                top, j = given[j].value, j + 1
            if top is not None and word(j) in PARTS and top < PARTS[word(j)]:
                text = f"{number(value)} {number(top)}/{PARTS[word(j)]}"
                value, i = value + top / PARTS[word(j)], j + 1
        if value is None:
            i = start + 1
            done.append(token)
        elif i == start + 1 and token.kind == "n":
            done.append(token)
        else:
            done.append(Token("n", value, text or number(value, 10), token.gap))
    return done


# ---- Quantities

class Quantity:
    """value: in SI units. parts: the units it was made with. how: '' or percent, reading (a temperature), slope."""
    __slots__ = ("value", "dim", "parts", "text", "loose", "how", "unit")

    def __init__(self, value, dim=NONE, parts=None, text="", loose=0, how="", unit=None):
        self.value, self.dim, self.parts, self.text, self.loose, self.how, self.unit = value, dim, parts or {}, text, loose, how, unit

    def within(self, level):
        return f"({self.text})" if self.loose > level else self.text


def is_bare(q):
    """A number typed without a unit. 1/4 in/ft has no dimension left, but it is not bare."""
    return q.dim == NONE and not q.how and q.unit is None


def is_extent(q):
    return q.dim in (LENGTH, AREA, VOLUME)


def join_parts(a, b, sign=1):
    """Multiply units: kip/ft x ft -> kip. Feet and inches in one product become one of them."""
    total = dict(a)
    for atom, power in b.items():
        same = next((x for x in total if x == atom), None) or next((x for x in total if ATOMS[x].dim == ATOMS[atom].dim), atom)
        total[same] = total.get(same, 0) + sign * power
        if not total[same]:
            del total[same]
    return total


def system(parts):
    return "metric" if parts and all(a in METRIC for a in parts if a not in ("s", "min", "hr", "day", "rad", "°")) else "us"


def best_unit(value, dim, parts):
    """The unit to answer in: what the inputs lead to (kips and feet give kip·ft), or a sensible size."""
    clean_parts = {a: p for a, p in parts.items() if a != "%"}
    names = SHOW.get(dim)
    if names and any(names):
        choices = [UNITS[n] for n in (names[system(parts) == "metric"] or names[0]).split()]
        for unit in choices:
            if unit.parts == clean_parts:
                return unit
        for unit in choices:
            if 0.1 <= abs(value / unit.size) < 1e5 or not value:
                return unit
        return choices[0]
    if clean_parts and from_parts(clean_parts).dim == dim:
        return compose(clean_parts)
    return compose({a: p for a, p in zip(("lb", "ft", "s", "°F", "rad", "$"), (dim[1], dim[0] - dim[1], dim[2] + 2 * dim[1], *dim[3:])) if p})


def power_text(symbol, p):
    return symbol + ("" if p == 1 else {2: "²", 3: "³", 4: "⁴"}.get(p, f"^{p:g}"))


def compose(parts):
    """A unit written from its pieces, such as $/ft² or psi/°F."""
    for unit in UNITS.values():
        if unit.parts == parts:
            return unit
    up = [(a, p) for a, p in parts.items() if p > 0]
    down = [(a, -p) for a, p in parts.items() if p < 0]
    symbol = ("·".join(power_text(a, p) for a, p in up) or "1") + "".join("/" + power_text(a, p) for a, p in down)
    says, power = {2: "square ", 3: "cubic "}, lambda p: "" if p <= 3 else f" to the power {p:g}"
    spoken = " ".join(says.get(p, "") + ATOMS[a].spoken + power(p) for a, p in up) + "".join(f" per {says.get(p, '')}{ATOMS[a].spoken.rstrip('s').replace('feet', 'foot').replace('inche', 'inch')}{power(p)}" for a, p in down)
    return from_parts(parts, symbol, spoken)


# ---- The grammar

FUNCTIONS = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
             "ln": math.log, "log": math.log10, "exp": math.exp, "abs": abs}
WORDS = {*FUNCTIONS, "x", "by", "of", "and", "a", "an", "pi", "minus", "square", "sq", "cubic", "cu", "linear", "lineal", "running", "squared", "cubed", "per",
         "change", "difference", "rise", "drop", "over"}
FEET = UNITS["ft"]


class Reader:
    def __init__(self, given, notes=None):
        self.given, self.at, self.notes = given, 0, notes if notes is not None else []

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    # looking at the next token
    def peek(self, ahead=0):
        i = self.at + ahead
        return self.given[i] if i < len(self.given) else Token("", None, "", False)

    def next_is(self, *values, ahead=0):
        return self.peek(ahead).value in values

    def take(self, *values):
        if self.next_is(*values):
            self.at += 1
            return self.given[self.at - 1]
        return None

    def done(self):
        return self.at >= len(self.given)

    def lost(self):
        raise Unclear(f"I do not understand “{self.peek().raw}” there." if not self.done() else "That sum is not finished.")

    # units
    def unit_starts(self, ahead=0):
        token = self.peek(ahead)
        if token.value in ("square", "sq", "cubic", "cu", "linear", "lineal", "running"):
            following = self.peek(ahead + 1).value
            return following in UNITS and UNITS[following].dim == LENGTH
        if token.value in ("#", "$"):            # #5 is a bar, $12 is an amount
            return self.peek(ahead + 1).kind != "n"
        return token.value in UNITS and token.kind in "ws"

    def simple_unit(self):
        token = self.peek()
        if token.value == "#":
            self.at += 1
            self.note("Read # as pounds.")
            return UNITS["lb"]
        if token.value in ("square", "sq", "cubic", "cu"):
            self.at += 1
            unit, power = self.simple_unit(), 2 if token.value.startswith("sq") else 3
            return self.raised(unit, power, f"{'square' if power == 2 else 'cubic'} {unit.spoken}")
        if token.value in ("linear", "lineal", "running"):
            self.at += 1
            return self.simple_unit()
        self.at += 1
        if token.value in ("°", "deg", "degree", "degrees") and self.next_is("f", "c", "fahrenheit", "celsius", "centigrade"):
            self.at += 1
            return UNITS[self.given[self.at - 1].value]
        if token.raw == "K":
            self.note("Read K as kelvin." if token.value == "kelvin" else "Read K as kips (1,000 lb).")
        if token.value == "m" and token.raw == "M":
            self.note("Read M as meters.")
        if token.value in ("ton", "tons"):
            self.note("Read ton as the US short ton, 2,000 lb.")
        if token.value == "mn" and token.raw == "mN":
            raise Unclear("Write MN for meganewtons.")
        return UNITS[token.value]

    def raised(self, unit, power, spoken=""):
        if power != int(power) or not 1 <= abs(power) <= 9 or unit.zero:
            raise Refused(f"{unit.symbol} cannot be raised to the power {number(power)}.")
        known = compose({a: p * int(power) for a, p in unit.parts.items()})
        if known.symbol not in UNITS and spoken:
            known.spoken = spoken
        return known

    def powered_unit(self):
        if self.take("("):                      # lb/(ft s)
            unit = self.unit()
            return unit if self.take(")") else self.lost()
        unit = self.simple_unit()
        if self.next_is("^") and (self.peek(1).kind == "n" or self.next_is("-", ahead=1) and self.peek(2).kind == "n"):
            self.at += 1
            sign = -1 if self.take("-") else 1
            self.at += 1
            return self.raised(unit, sign * self.given[self.at - 1].value)
        if self.next_is("squared", "cubed"):
            power = 2 if self.take("squared") else self.take("cubed") and 3
            self.note(f"Read that as {power_text(unit.symbol, power)}. To {'square' if power == 2 else 'cube'} the whole number, put it in brackets.")
            return self.raised(unit, power)
        return unit

    def unit(self):
        """psi, lb/ft^2, kips per square foot, foot pounds, kN-m, in-lb"""
        unit = self.powered_unit()
        while True:
            if self.next_is("/", "per") and (self.unit_starts(1) or self.next_is("(", ahead=1) and self.unit_starts(2)):
                self.at += 1
                other, sign = self.powered_unit(), -1
            elif self.next_is("*", "-") and self.unit_starts(1):
                self.at += 1
                other, sign = self.powered_unit(), 1
            elif self.unit_starts() and self.next_unit_joins(unit):
                other, sign = self.powered_unit(), 1
            else:
                return unit
            parts = dict(unit.parts)
            for atom, power in other.parts.items():
                parts[atom] = parts.get(atom, 0) + sign * power
            parts = {a: p for a, p in parts.items() if p}
            unit = compose(parts)

    def next_unit_joins(self, unit):
        """'foot pounds' and 'acre feet' are one unit; '100 in ft' is not."""
        if self.peek().value in ("'", '"'):
            return False
        following = UNITS.get(self.peek().value)
        return following and ({unit.dim, following.dim} == {FORCE, LENGTH} or unit.symbol == "acre" and following is FEET)

    # numbers
    def fraction(self, ahead):
        """The 1/2 of 6 1/2, if one is written here."""
        top, slash, bottom = self.peek(ahead), self.peek(ahead + 1), self.peek(ahead + 2)
        if top.raw.isdigit() and slash.value == "/" and bottom.raw.isdigit() and not slash.gap and not bottom.gap and 0 < top.value < bottom.value:
            return top.value / bottom.value, f"{top.raw}/{bottom.raw}"
        return None

    def amount(self):
        """A number as written: 5,000  6 1/2  3/8  6-1/2 (before a unit)  6 and 3/4"""
        first = self.take_number()
        if not first.raw.isdigit():
            return first.value, first.raw
        tight = self.next_is("-") and not self.peek().gap and not self.peek(1).gap
        link = 1 if tight or self.next_is("and") else 0
        fraction = self.fraction(link)
        if fraction and (link or self.peek().gap):
            text = f"{first.raw} {fraction[1]}"
            if not tight or self.unit_starts(4):
                self.at += link + 3
                if tight:
                    self.note(f"Read {first.raw}-{fraction[1]} as {text}.")
                return first.value + fraction[0], text
            self.note(f"Read {first.raw}-{fraction[1]} as {first.raw} minus {fraction[1]}. For a mixed number, type {text}.")
        bottom, before = self.peek(1), self.given[self.at - 2].value if self.at > 1 else None
        if self.next_is("/") and bottom.raw.isdigit() and bottom.value and self.unit_starts(2) and self.is_one_number(first, bottom, before):       # 3/8 in
            text = f"{first.raw}/{bottom.raw}"
            if first.value >= bottom.value or bottom.gap or before == "/":
                self.note(f"Read {text} as one number, then its unit.")
            self.at += 2
            return first.value / bottom.value, text
        return first.value, first.raw

    def is_one_number(self, top, bottom, before):
        """3/8 in is one number, but 100 kips/4/12 in² goes from left to right. Spaces and what comes before decide."""
        spaced = self.peek().gap or bottom.gap
        if before in ("/", "per", "over"):
            if spaced:
                return False
            usual = top.value < bottom.value and math.gcd(int(top.value), int(bottom.value)) == 1        # 3/8, not 4/12
            if usual != top.gap:
                raise Refused(f"That can be read two ways. If {top.raw}/{bottom.raw} is one number, put it and its unit in brackets. If not, put a space on each side of every /.")
            return usual
        if before == "*":
            return not spaced or self.given[self.at - 3].kind == "n"
        return before not in ("$", "^")

    def take_number(self):
        if self.peek().kind != "n":
            self.lost()
        self.at += 1
        return self.given[self.at - 1]

    def quantity(self):
        """A number with its unit, and smaller units after it: 12 ft 6 1/2 in, 2 hr 15 min, 12'-6"."""
        if self.take("$"):
            value, text = self.amount()
            if self.next_is("k") and not self.peek().gap:
                self.at += 1
                value *= 1000
            unit = UNITS["$"]
            if self.next_is("/", "per") and self.unit_starts(1):
                self.at += 1
                other = self.unit()
                parts = join_parts(unit.parts, other.parts, -1)
                unit = compose(parts)
                return Quantity(value / other.size, shift(MONEY, other.dim, -1), parts, f"${text}/{other.symbol}", unit=unit)
            return Quantity(value, MONEY, unit.parts, f"${number(value)}", unit=unit)
        if self.take("a", "an"):
            if not self.unit_starts():
                self.lost()
            value, text = 1.0, "1"
        else:
            value, text = self.amount()
        if self.take("percent", "%"):
            return Quantity(value / 100, text=f"{text}%", how="percent", unit=UNITS["%"])
        if not self.unit_starts():
            return Quantity(value, text=text)
        mark = self.peek().value == "'"
        unit = self.unit()
        shown = (write(unit.size, unit)[1:].strip() if not unit.symbol.startswith("$") else unit.symbol) if unit.parts else ""       # 0.02 ft/ft has none left
        result = Quantity(value * unit.size, unit.dim, unit.parts, f"{text}{'' if unit.symbol[0] == '°' else ' '}{shown}".strip(), unit=unit)
        if unit.symbol == "bar":
            self.note("Read bar as the pressure unit. For a reinforcing bar, type #5.")
        if unit.dim == TEMPERATURE:
            if self.take("change", "difference", "rise", "drop"):
                result.text += " change"
            else:
                result.value, result.how = value * unit.size + unit.zero, "reading"
            return result
        if len(unit.parts) == 1:
            self.smaller_units(result, unit, mark)
        return result

    def smaller_units(self, result, unit, mark):
        """What follows a bigger unit: the 6 1/2" of 12'-6 1/2", the 15 min of 2 hr 15 min."""
        while True:
            start, notes = self.at, len(self.notes)
            hyphen = self.peek() if self.next_is("-") else None
            tight = hyphen is not None and not hyphen.gap and not self.peek(1).gap
            if hyphen and unit is FEET and hyphen.raw == "-" and (mark or tight):
                self.at += 1
            joined_with_and = self.take("and")
            if self.peek().kind != "n":
                self.at = start
                return
            value, text = self.amount()
            if joined_with_and and value < 1 and "/" in text and not self.unit_starts():      # a foot and a half
                result.value += value * unit.size
                result.text = f"({result.text} + {text} {unit.symbol})"
                self.note(f"Read “and {text}” as {text} {unit.symbol}.")
                return
            smaller = None
            if unit.dim == ANGLE and self.next_is("'", '"', "min", "minutes", "minute", "sec", "seconds"):
                smaller = UNITS["arcmin" if self.peek().value in ("'", "min", "minute", "minutes") else "arcsec"]
                self.at += 1
            elif self.unit_starts():
                smaller = self.unit()
            elif unit is FEET and not joined_with_and and value < 12 and not self.next_is("/", "^", "%", "(") and (self.peek().kind != "w" or self.next_is("x", "by", "minus")):       # twelve foot six
                smaller = UNITS["in"]
                self.note(f"Read the {text} after feet as inches.")
            whole_feet = abs(result.value / unit.size - round(result.value / unit.size)) < 1e-9
            if not smaller or smaller.dim != result.dim or smaller.size >= unit.size or len(smaller.parts) != 1 or hyphen and (value >= 12 or not whole_feet):       # 10' - 18" is a sum
                self.at = start
                del self.notes[notes:]
                return
            if hyphen and not (tight and mark):
                self.note("Read the - after feet as part of the length. To subtract, type minus.")
            result.value += value * smaller.size
            result.text += f" {text}{'' if smaller.dim == ANGLE else ' '}{smaller.symbol}"
            unit = smaller

    # sums
    def multiply(self, a, b, sign=1):
        for q in (a, b):
            if q.how == "reading":
                self.note(f"Read {q.text} as a change in temperature.")
                q.how, q.value = "", q.value - q.unit.zero
        if not b.value and sign < 0:
            raise Refused("That divides by zero.")
        value = a.value * b.value if sign > 0 else a.value / b.value
        text = f"{a.within(1)} {'×' if sign > 0 else '/'} {b.within(1 if sign > 0 else 0)}"
        return Quantity(value, shift(a.dim, b.dim, sign), join_parts(a.parts, b.parts, sign), text, 1)

    def add(self, a, b, sign):
        word = "+" if sign > 0 else "−"
        text = f"{a.text} {word} {b.within(1)}"
        if b.how == "percent" and a.how != "percent":
            self.note(f"Read {word} {b.text} as {b.text} of {a.within(0)}.")
            return Quantity(a.value * (1 + sign * b.value), a.dim, a.parts, text, 2, a.how, a.unit)
        if a.dim == b.dim == TEMPERATURE:
            if a.how == b.how == "reading" and sign < 0:
                return Quantity(a.value - b.value, a.dim, a.parts, text, 2, "", a.unit)
            if a.how == b.how == "reading":
                self.note(f"Read the second temperature, {b.text}, as a change.")
                return Quantity(a.value + b.value - b.unit.zero, a.dim, a.parts, text, 2, "reading", a.unit)
            if b.how == "reading" and (a.how != "reading"):
                raise Refused("Put the temperature first and the change after it, such as 75F + 5F.")
            return Quantity(a.value + sign * b.value, a.dim, a.parts, text, 2, a.how, a.unit)
        other = bridge(b.value, b.dim, a.dim)
        if other is None:
            bare = a if a.dim == NONE else b if b.dim == NONE else None
            if bare:
                raise Refused(f"{bare.text} has no unit, and {(b if bare is a else a).text} is {kind((b if bare is a else a).dim)}. Please give both a unit.")
            raise Refused(f"{a.text} is {kind(a.dim)} and {b.text} is {kind(b.dim)}, so they cannot be {'added' if sign > 0 else 'subtracted'}.")
        return Quantity(a.value + sign * other, a.dim, a.parts, text, 2, a.how if a.how == b.how else "", a.unit)

    def expression(self):
        total = self.term()
        while self.next_is("+", "-", "minus"):
            sign = self.take("+", "-", "minus").raw
            before, total = total, self.term()
            if sign == "-" and before.unit is FEET and total.unit is UNITS["in"] and before.text.endswith("ft"):
                self.note(f"Read the - as minus. For {before.text} {total.text}, leave out the -.")
            total = self.add(before, total, 1 if sign == "+" else -1)
        return total

    def term(self):
        total, divided, fraction = self.unary(), False, None
        while True:
            before, over, fraction = self.given[self.at - 1], fraction, None
            if self.next_is("x", "by"):
                total = self.sizes(total, over)
            elif self.take("*"):
                total = self.multiply(total, self.unary())
            elif sign := self.take("/", "per", "over"):
                if self.unit_starts():
                    unit = self.unit()
                    total = self.multiply(total, Quantity(unit.size, unit.dim, unit.parts, unit.symbol, unit=unit), -1)
                else:
                    fraction = total, self.divisor()
                    if sign.value == "over" and total.dim == STRESS and fraction[1].dim == AREA:        # 100 psf over 20 by 30 ft
                        self.note("Read over as spread over that area, so the answer is the whole load.")
                        total, fraction = self.multiply(*fraction), None
                        continue
                    total, divided = self.multiply(*fraction, -1), True
            elif self.next_is("of") and (total.how == "percent" or total.dim == NONE and "/" in total.text):
                self.at += 1
                share = total.text
                total = self.multiply(total, self.unary())
                total.text = f"{share} of {total.text[len(share) + 3:]}"
            elif self.next_is("(", "pi", *FUNCTIONS) and (before.kind == "n" or before.value == ")"):        # 2(3 + 4), 2 pi
                if divided:
                    self.note(f"Read from left to right: {total.text} first, then times the rest.")
                total = self.multiply(total, self.power())
            else:
                return total

    def divisor(self):
        """What comes after a division. In 100 kips / 12x12 in, it is the whole size."""
        q, start, notes = self.unary(), self.at, len(self.notes)
        if self.next_is("by") or self.next_is("x") and not self.peek().gap and not self.peek(1).gap:
            size = self.sizes(q)
            if is_extent(size):
                return size
            self.at = start
            del self.notes[notes:]
        return q

    def sizes(self, first, over=None):
        """a x b x c. With * a bare number is a count. With x or by it may be a length without its unit.

        over: what was just divided by what, if first is a division."""
        items, close = [first], True
        while self.next_is("x", "by"):
            close = close and (self.next_is("by") or not self.peek().gap and not self.peek(1).gap)
            self.at += 1
            if self.next_is("+", "-", "minus"):          # 2x + 3 is algebra, not 2 times 3
                self.lost()
            items.append(self.unary())
        if over and over[0].dim != NONE and not is_extent(over[0]):          # 500 lb / 2 ft x 3 ft
            (top, bottom), size = over, items[1]
            if is_extent(size) and (is_extent(bottom) or is_bare(bottom)):
                raise Refused(f"That can be read two ways. Type {top.within(1)} / ({bottom.text} x {size.text}), or ({first.text}) x {size.text}.")
            if is_extent(bottom) and is_bare(size):
                self.note(f"Read from left to right: {first.text} first, then times the rest.")
        length = next((q for q in items if q.dim == LENGTH and q.unit), None)
        plain = list(filter(is_bare, items))
        bare = plain[0] if plain else None
        if length and bare and not all(q.dim == LENGTH for q in items if q not in plain):         # 2 klf x 20 ft x 1.6
            dim = tuple(map(sum, zip(*(q.dim for q in items))))
            if dim[0] + dim[2] / 2 < 0:         # still a load per foot, so the bare number may be the missing length
                raise Refused(f"Please say the unit of {bare.text}, such as {bare.text} ft or {bare.text} in. If it is a plain number, type * instead of x.")
            self.note(f"Read {' and '.join(q.text for q in plain)} as {'plain numbers' if plain[1:] else 'a plain number'}.")
        elif length and bare:
            own_unit = self.given[self.at - 1].value in ("'", '"') or " ft " in length.text       # 3 x 12'-6"
            if len(items) == 2 and not close and (bare is items[1] or own_unit):
                self.note(f"Read {bare.text} as a count. For an area, give it a unit too: {bare.text} {length.unit.symbol}.")
            else:
                items = self.fill_lengths(items)
                if len(items) == 2:
                    self.notes[-1] += f" To multiply by a plain {bare.text}, type *."
        total = items[0]
        for item in items[1:]:
            total = self.multiply(total, item)
        return total

    def fill_lengths(self, items):
        """Give bare numbers in 12x24 in the unit of their neighbour, and say so."""
        filled, unit, mixed = [], None, len({o.unit.symbol for o in items if o.dim == LENGTH and o.unit}) > 1
        for i, q in enumerate(items):
            if q.dim == LENGTH and q.unit:
                unit = q.unit
            elif is_bare(q):
                near = unit or next((o.unit for o in items[i:] if o.dim == LENGTH and o.unit), None)
                if near is None or q.loose or mixed or not unit and len(items) > 2:
                    raise Refused(f"Please say the unit of {q.text}, such as {q.text} ft or {q.text} in.")
                self.note(f"Read {q.text} as {q.text} {near.symbol}.")
                q = Quantity(q.value * near.size, LENGTH, near.parts, f"{q.text} {near.symbol}", unit=near)
            filled.append(q)
        return filled

    def unary(self):
        if self.take("+"):
            return self.unary()
        if self.next_is("-", "minus"):
            self.at += 1
            q, squared = self.unary(), self.given[self.at - 2].value == "^"
            if squared:
                self.note(f"Read as −({q.text}). To square a negative number, put it in brackets.")
            value = q.value - 2 * (q.value - q.unit.zero) if q.how == "reading" else -q.value        # -5F is five below zero
            return Quantity(value, q.dim, q.parts, f"−{q.within(0)}", q.loose, q.how, q.unit)
        return self.power()

    def power(self):
        base = self.primary()
        while self.next_is("^", "squared", "cubed") or self.next_is("*") and self.next_is("*", ahead=1):
            if self.take("squared"):
                exponent = 2.0
            elif self.take("cubed"):
                exponent = 3.0
            else:
                self.at += 1
                self.take("*")
                top = self.unary()
                if top.dim != NONE:
                    raise Refused(f"A power must be a plain number, not {kind(top.dim)}.")
                exponent = top.value
            base = self.raise_to(base, exponent)
        return base

    def raise_to(self, base, exponent, text=None):
        dim = tuple(d * exponent for d in base.dim)
        if any(d != int(d) for d in dim) or base.how == "reading":
            hint = " For a formula such as 7.5√f'c, type the number without its unit." if base.dim[1] else ""
            raise Refused(f"The {'square root' if exponent == 0.5 else 'power'} of {kind(base.dim)} is not something I can give a unit.{hint}")
        try:
            value = base.value ** exponent
        except ZeroDivisionError:
            raise Refused("That divides by zero.") from None
        except OverflowError:
            raise Refused("That number is too large.") from None
        if isinstance(value, complex):
            raise Refused("That is the root of a negative number, which has no real answer.")
        parts = {a: p * exponent for a, p in base.parts.items() if p * exponent == int(p * exponent)}
        dim = tuple(int(d) for d in dim)
        parts = {a: int(p) for a, p in parts.items()}
        if any(dim) and (not parts or from_parts(parts).dim != dim):
            parts = {}
        return Quantity(value, dim, parts, text or f"{base.text if base.text[-1] == ')' or base.dim == NONE and ' ' not in base.text and '/' not in base.text else f'({base.text})'}{power_text('', exponent)}")

    def primary(self):
        token = self.peek()
        if token.value == "(":
            self.at += 1
            q = self.expression()
            if not self.take(")"):
                self.lost()
            if self.unit_starts() and q.dim == NONE:         # (3 + 4) ft
                unit = self.unit()
                return Quantity(q.value * unit.size, unit.dim, unit.parts, f"({q.text}) {unit.symbol}", unit=unit)
            q.text, q.loose = f"({q.text})" if q.loose else q.text, 0
            return q
        if token.value == "pi":
            self.at += 1
            return Quantity(math.pi, text="π")
        if token.value in FUNCTIONS:
            self.at += 1
            return self.function(token.value)
        if token.kind == "n" or token.value in ("$", "a", "an"):
            return self.quantity()
        self.lost()

    def function(self, name):
        start = self.at
        inside = self.primary() if self.next_is("(") else self.power()
        has_pi = any(t.value == "pi" for t in self.given[start:self.at])
        text = f"{'√' if name == 'sqrt' else name}{inside.text if inside.text.startswith('(') else f'({inside.text})'}"
        if name == "sqrt":
            return self.raise_to(inside, 0.5, text)
        if name == "abs":
            return Quantity(abs(inside.value), inside.dim, inside.parts, text, unit=inside.unit)
        x = inside.value
        if name in ("sin", "cos", "tan"):
            if inside.dim == NONE:
                self.note(f"Read {inside.text.strip('()')} as {'radians' if has_pi else 'degrees'}.")
                x = x if has_pi else math.radians(x)
            elif inside.dim != ANGLE:
                raise Refused(f"{name} needs an angle, and {inside.text} is {kind(inside.dim)}.")
            if name == "tan" and abs(math.cos(x)) < 1e-12:
                raise Refused("The tangent of 90 degrees has no value.")
        elif inside.dim != NONE:
            raise Refused(f"{name} needs a plain number, and {inside.text} is {kind(inside.dim)}.")
        if name == "log":
            self.note("Read log as base 10. For the natural log, type ln.")
        try:
            value = FUNCTIONS[name](x)
        except (ValueError, OverflowError):
            raise Refused(f"{text} has no answer.") from None
        if abs(value) < 1e-15:
            value = 0.0
        return Quantity(value, ANGLE if name[0] == "a" else NONE, {"°": 1} if name[0] == "a" else None, text, unit=UNITS["deg"] if name[0] == "a" else None)


# ---- "in MPa"

def split_target(given):
    """Cut '... in MPa' off the end. Returns (sum, target unit or 'ftin' or None)."""
    for i in range(1, len(given) - 1):
        if given[i].value not in ("in", "to", "into", "as"):
            continue
        rest = given[i + 1:]
        after_number = given[i].value == "in" and given[i - 1].kind == "n" and given[i - 2].value != "^"
        if given[i - 1].value in ("-", "*", "/", "per", "square", "sq", "cubic", "cu") or after_number and rest[0].value in ("in", "to", "into", "as"):
            continue            # here "in" is inches: k-in, 20 in in ft
        named = [t.value for t in rest if t.value not in ("and", "-")]
        if len(named) == 2 and UNITS.get(named[0]) is FEET and UNITS.get(named[1]) is UNITS["in"]:
            return given[:i + after_number], "ftin", []
        reader = Reader(rest)
        try:
            unit = reader.unit() if reader.unit_starts() else None
        except (Unclear, Refused):
            unit = None
        if unit is None or not reader.done():
            continue
        half_more = i > 2 and "/" in given[i - 1].raw and given[i - 2].value == "and" and given[i - 3].value in UNITS      # a foot and a half in inches
        if after_number and not half_more:
            if unit.dim == LENGTH:          # 3/8 in mm
                return given[:i + 1], unit, [f"Read “in” as inches, then changed to {unit.symbol}."]
            if unit.dim == FORCE:           # 10 in lb
                continue
        return given[:i], unit, reader.notes
    return given, None, []


def check_words(given):
    for t in given:
        if t.kind == "w" and t.value not in UNITS and t.value not in WORDS:
            raise Unclear(f"I do not know the word “{t.raw}” in a sum.")


def evaluate(given, notes):
    if not given:
        raise Unclear("There is nothing to work out.")
    check_words(given)
    reader = Reader(given, notes)
    result = reader.expression()
    if not reader.done():
        reader.lost()
    if not math.isfinite(result.value):
        raise Refused("That number is too large.")
    return result
