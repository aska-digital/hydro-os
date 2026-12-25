"""eng: a calculator that reads feet, inches and units the way an engineer writes or says them."""
import math
import re
import sys

from . import lookups
from .lookups import Answer
from .reader import FEET, Quantity, Reader, Refused, Token, Unclear, best_unit, clean, evaluate, split_target, system, tokens
from .units import (ANGLE, AREA, LENGTH, MONEY, NONE, SHOW, TEMPERATURE, TIME, UNITS, VOLUME, bridge, feet_inches, kind, number, speak, speak_feet_inches,
                    write)

HELP = """eng: sums with feet, inches and units, conversions, and quick lookups

  eng "12'-6 1/2\\" + 3'-9 3/4\\""        eng "5000 psi in MPa"
  eng "15% of 72,000"                    eng "20x30 by 6 inch slab in yards"
  eng "area of 24 inch diameter"         eng "2% grade over 150 ft"

  eng bar 5            size, area and weight. Also: eng "6 #5 bars", eng "#5 @ 12 in"
  eng shape W8x31      a steel W shape, from FreeCAD's list. Also: eng "W8x31 20 ft"
  eng concrete 20ft x 30ft x 6in waste 10% truck=8
  eng wrap column 11.5in x 11.5in h=24ft plies=2 lap=6in     also: 24in dia h=10ft
  eng dewpoint 75F 60% surface 65F

Put a sum in quotes so the shell leaves the marks alone. --json gives answer, say, lines and note.
The first line is the answer, the rest is the working. Results are a first look, for an engineer to check.
Exit: 0 worked out, 1 has no right answer (it says why), 2 not a calculation."""

_FILLER = re.compile(r"^(?:(?:hey|ok|okay|jarvis|please|so|can you|could you|tell me|what is|what's|whats|what are|how much is|how much are|calculate|calc|compute|work out|"
                     r"figure out|convert|change|solve|evaluate|the)\b[ ,:]*)+", re.I)
_PERCENT = re.compile(r"^(?:(?:what|how many) (?:percent|%) of (?P<b>.+?) is (?P<a>.+)|(?P<a2>.+?) is what (?:percent|%) of (?P<b2>.+)|(?:what is )?(?P<a3>.+?) as an? (?:percent|%) of (?P<b3>.+))$", re.I)


def others(value, dim, main=None):
    """Other usual units for the same amount: up to two US ones, then an SI one."""
    found = []
    for names, most in zip(SHOW.get(dim, ("", "")), (2, 0 if main and main.symbol in SHOW.get(dim, ("", ""))[1].split() else 1)):
        units = [UNITS[n] for n in names.split() if UNITS[n] is not main]
        sensible = [u for u in units if 0.5 <= abs(value / u.size) < 1e5]
        found += (sensible or sorted(units, key=lambda u: abs(math.log(abs(value) / u.size)))[:1] if value else [])[:most]
    return found


def present(q, notes):
    """A worked-out quantity as an Answer."""
    working = [q.text] if q.text else []
    if q.how == "percent":
        return Answer(f"{number(q.value * 100)}%", f"That is {number(q.value * 100, 4)} percent.", working, notes)
    if q.dim == NONE:
        text = number(q.value, 10)
        fraction = re.fullmatch(r"(\d+) / (2|4|8|16|32|64)", q.text)
        if fraction and int(fraction[1]) < int(fraction[2]):
            working.append(f'As inches: {fraction[1]}/{fraction[2]}" = {write(q.value * 0.0254, UNITS["mm"])}')
        return Answer(text, f"That is {number(q.value, 6)}.", working, notes)
    if q.dim == MONEY:
        return Answer(write(q.value, UNITS["$"]), f"That is {number(round(q.value, 2), 4)} dollars.", working, notes)
    if q.dim == TEMPERATURE:
        unit = q.unit or UNITS["°F"]
        return temperature(q, unit, UNITS["°C" if unit.symbol == "°F" else "°F"], working, notes)
    metric = system(q.parts) == "metric"
    if q.dim == LENGTH and not metric and (q.unit is None or q.unit.symbol in ("ft", "in")):
        return us_length(q, working, notes)
    unit = q.unit if q.unit and q.unit.dim == q.dim else best_unit(q.value, q.dim, q.parts)
    if q.dim == ANGLE:
        unit = UNITS["deg"]
        working.append(f"= {write(q.value, UNITS['rad'])}")
    rest = [write(q.value, u) for u in others(q.value, q.dim, unit)]
    return Answer(write(q.value, unit), f"That is {speak(q.value, unit)}.", working + ([f"= {' = '.join(rest)}"] if rest and q.dim != ANGLE else []), notes)


def us_length(q, working, notes):
    text, exact = feet_inches(q.value)
    unit = FEET if abs(q.value) >= FEET.size else UNITS["in"]
    rest = [write(q.value, unit), *([write(q.value, UNITS["in"])] if unit is FEET else []), write(q.value, UNITS["m" if unit is FEET else "mm"])]
    if exact:
        return Answer(text, f"That is {speak_feet_inches(text)}.", [*working, "= " + " = ".join(rest)], notes)
    return Answer(rest[0], f"That is {speak(q.value, unit)}, or about {speak_feet_inches(text)}.", [*working, f"= {text} to the nearest 1/16 in", "= " + " = ".join(rest[1:])], notes)


def temperature(q, unit, other, working, notes):
    if q.how == "reading":
        a, b = (f"{number((q.value - u.zero) / u.size, 5)}{'' if u.symbol == 'K' else ''}{' K' if u.symbol == 'K' else u.symbol}" for u in (unit, other))
        return Answer(a, f"That is {number((q.value - unit.zero) / unit.size, 4)} {unit.spoken}.", [*working, f"= {b}"], notes)
    a, b = (f"{write(q.value, u, 5)} change" for u in (unit, other))
    return Answer(a, f"That is a change of {speak(q.value, unit)}.", [*working, f"= {b}"], notes)


def convert(q, unit, notes):
    """q in the unit asked for. Ready to say why not."""
    def note(text):
        notes.append(text)

    if unit == "ftin":
        if q.dim != LENGTH:
            raise Refused(f"{q.text} is {kind(q.dim)}, so it cannot be given in feet and inches.")
        text, exact = feet_inches(q.value)
        if not exact:
            note("Rounded to the nearest 1/16 in.")
        return Answer(text, f"That is {'' if exact else 'about '}{speak_feet_inches(text)}.", [f"{q.text} = {write(q.value, FEET)}"], notes)
    if unit.dim == TEMPERATURE and q.dim == ANGLE and q.unit and unit.symbol != "K":
        guess = UNITS["°C" if unit.symbol == "°F" else "°F"]
        degrees = q.value / q.unit.size
        note(f"Read {number(degrees)} degrees as {number(degrees)}{guess.symbol}.")
        q = Quantity(degrees * guess.size + guess.zero, TEMPERATURE, text=f"{number(degrees)}{guess.symbol}", how="reading", unit=guess)
    if unit.dim == TEMPERATURE == q.dim:
        other = q.unit if q.unit and q.unit is not unit else UNITS["°C" if unit.symbol != "°C" else "°F"]
        return temperature(q, unit, other, [], notes)
    value = q.value
    if unit.dim == ANGLE and q.dim == NONE and (q.how or any(p for p in q.parts.values()) or q.unit or re.search(r"ft|in|m", q.text)):
        note(f"Read {q.text} as a slope.")
        return Answer(write(math.atan(value), unit), f"That is {speak(math.atan(value), unit)}.", [f"arctan({number(value)})"], notes)
    if unit.symbol == "%" and q.dim == ANGLE:
        note(f"Read {q.text} as a slope.")
        value, q = math.tan(value), Quantity(0, text=f"tan({q.text})")
    if unit.symbol == "yd" and q.dim in (AREA, VOLUME):
        unit = UNITS["yd²" if q.dim == AREA else "yd³"]
        note(f"Read yards as {unit.spoken}.")
    value = bridge(value, q.dim, unit.dim)
    if value is None:
        if q.dim == NONE:
            raise Refused(f"{q.text} has no unit. Say what it is in, such as {q.text} {'F' if unit.dim == TEMPERATURE else 'deg' if unit.dim == ANGLE else SHOW.get(unit.dim, ('lb',))[0].split(' ')[0]}.")
        raise Refused(f"{q.text} is {kind(q.dim)}, and {unit.symbol} is {'for ' if unit.dim == NONE else ''}{kind(unit.dim)}, so one cannot be changed into the other.")
    digits = 10 if "survey" in unit.symbol + (q.unit.symbol if q.unit else "") else 6       # they differ in the sixth place
    text = write(value, unit, digits)
    lines = [f"{q.text} = {text}"]
    if q.unit and q.dim != NONE and q.unit is not unit and not q.loose and q.unit.symbol[0] != "$" and q.value != q.unit.size:
        standard = "" if q.dim == unit.dim else ", at standard gravity"
        lines.append(f"1 {q.unit.symbol} = {write(bridge(q.unit.size, q.dim, unit.dim), unit, digits)}{standard}")
    if unit.symbol == "ft" or unit.symbol == "in" and abs(value) >= FEET.size:
        shown, exact = feet_inches(value)
        lines.append(f"= {shown}" + ("" if exact else " to the nearest 1/16 in"))
    return Answer(text, f"That is {speak(value, unit)}.", lines, notes)


def how_many(given, notes):
    """how many inches are in 5 feet -> (5 feet, inches)"""
    links = ("in", "are", "is", "of", "for", "make", "makes", "do", "there", "i", "need")
    at = next((i for i in range(3, len(given)) if given[i].value in links and given[i - 1].value not in ("square", "sq", "cubic", "cu", "per", "/", "-")), None)
    reader = Reader(given[2:at], notes)
    if at is None or not reader.unit_starts():
        return None, None
    unit = reader.unit()
    if not any(t.value == "concrete" for t in given):
        while at < len(given) and given[at].value in links:
            at += 1
    return (given[at:], unit) if reader.done() else (None, None)


def spoken_verbs(given):
    """add A to B, subtract A from B, multiply A by B, divide A by B"""
    sign = lambda s: Token("s", s, s, True)
    verb, rest = given[0].value, given[1:]
    link = {"add": ("to", "and"), "subtract": ("from",), "take": ("from",), "multiply": ("by",), "divide": ("by",)}.get(verb)
    at = next((i for word in link for i, t in enumerate(rest) if t.value == word), None) if link else None
    if not at or at == len(rest) - 1:
        return given
    a, b = [sign("("), *rest[:at], sign(")")], [sign("("), *rest[at + 1:], sign(")")]
    if verb == "add":
        if rest[at].value == "and":
            return [sign("+") if t.value == "and" else t for t in rest]
        return [*b, sign("+"), *a[:1], *[sign("+") if t.value == "and" else t for t in a[1:-1]], sign(")")]
    return {"multiply": [*a, sign("*"), *b], "divide": [*a, sign("/"), *b]}.get(verb) or [*b, sign("-"), *a]


def bare(given, notes):
    """Only an amount, such as 12'-6 1/2" or 5000 psi: show it in the other usual units."""
    reader = Reader(given, [])
    try:
        q = reader.quantity()
    except (Unclear, Refused):
        return None
    if not reader.done():
        return None
    if q.dim in (NONE, TIME, MONEY):
        raise Unclear("There is nothing to work out. Type a sum, or what to change it into, such as 5000 psi in MPa.")
    notes += reader.notes
    if q.dim == TEMPERATURE and q.how == "reading":
        return convert(q, UNITS["°C" if q.unit.symbol != "°C" else "°F"], notes)
    if q.dim == ANGLE:
        notes.append("Read degrees as an angle. For a temperature, type 75F.")
    if q.dim == LENGTH and system(q.parts) == "us" and q.unit.symbol != "mi":
        units = [UNITS[u] for u in (("ft", "in", "m") if q.value >= FEET.size else ("in", "mm"))]
    else:
        units = others(q.value, q.dim, q.unit) or [best_unit(q.value, q.dim, q.parts)]
    units = [u for u in units if write(q.value, u).replace(",", "") != q.text.replace(",", "")] or [q.unit]
    return Answer(" = ".join(write(q.value, u) for u in units), f"That is {speak(q.value, units[0])}.", [q.text], notes)


def answer(text, shapes=None):
    """Work out one request. Raises Unclear (not a calculation) or Refused (no right answer)."""
    cleaned, notes = clean(text), []
    share = _PERCENT.match(_FILLER.sub("", cleaned) if not cleaned.lower().startswith("what percent") else cleaned)
    if share:
        a, b = ([p for p in (share[k], share[k + "2"], share[k + "3"]) if p][0] for k in "ab")
        ratio = Reader([]).multiply(evaluate(tokens(_FILLER.sub("", a)), notes), evaluate(tokens(b), notes), -1)
        if ratio.dim != NONE:
            raise Refused(f"{a} and {b} are not the same kind of thing.")
        return present(Quantity(ratio.value, text=ratio.text, how="percent"), notes)
    given = tokens(_FILLER.sub("", cleaned))
    while given and given[-1].value in ("please", "equal", "equals"):
        given.pop()
    if not given:
        raise Unclear("There is nothing to work out.")
    given = spoken_verbs(given)
    target = None
    if [t.value for t in given[:2]] == ["how", "many"]:
        given, target = how_many(given, notes)
        if not given:
            raise Unclear("I did not understand that as a sum.")
    else:
        given, target, target_notes = split_target(given)
        notes += target_notes
    if target is None and lookups.shape_at(given) is None and (result := bare(given, notes)):
        return result
    words = {t.value for t in given}
    q = None
    if given[0].value == "shape" or lookups.shape_at(given) is not None:
        result = lookups.shape(given, notes, shapes)
    elif lookups.is_bar(given):
        result = lookups.bar(given, notes)
    elif "wrap" in words:
        result = lookups.wrap(given, notes)
    elif "dewpoint" in words or {"dew", "point"} <= words:
        result = lookups.dewpoint(given, notes)
    elif words & {"concrete", "slab", "footing", "footings", "sidewalk", "driveway"} and not words & {"area", "perimeter"}:
        result = lookups.concrete(given, notes, target)
        if target not in (None, "ftin") and target.symbol == "yd":
            notes.append("Read yards as cubic yards.")
        return result
    elif what := next((w for w in ("area", "circumference", "perimeter", "volume") if w in words), None):
        q = lookups.geometry(given, notes, what)
    elif lookups.is_slope(given) or ":" in words and target is not None and (target == "ftin" or target.dim == ANGLE or target.symbol == "%"):
        ratio, length = lookups.slope(given, notes)
        if length is None and target is None:
            return slopes(ratio, notes)
        q = ratio
        if length is not None:
            q = Quantity(ratio.value * length.value, LENGTH, length.parts, f"{ratio.text} × {length.text}", 1)
    else:
        if len(given) > 3 and given[-1].value in lookups.SHAPES and words & {"x", "by"}:        # a 12 by 14 foot room
            given = given[given[0].value in ("a", "the"):-1]
        q = evaluate(given, notes)
    if q is None:
        if target is not None:
            raise Unclear("Ask for that without the unit at the end. Both US and SI are shown.")
        return result
    return convert(q, target, notes) if target is not None else present(q, notes)


def slopes(ratio, notes):
    rise = ratio.value
    if rise <= 0:
        raise Refused("A slope must be more than zero.")
    degrees = f"{number(math.degrees(math.atan(rise)), 4)}°"
    return Answer(f"{number(rise * 100, 4)}% = {degrees}", f"That slope is {number(rise * 100, 3)} percent, or {number(math.degrees(math.atan(rise)), 3)} degrees.",
                  [f"{ratio.text}: 1 up for every {number(1 / rise, 4)} along", f"= {number(rise * 12, 4)} in per ft"], notes)


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if not argv or argv[0] in ("--help", "-h", "help"):
        print(HELP)
        return 0 if argv else 2
    try:
        result = answer(" ".join(argv))
    except Unclear as problem:
        print(problem, file=sys.stderr)
        return 2
    except Refused as problem:
        print(problem, file=sys.stderr)
        return 1
    except OverflowError:
        print("That number is too large.", file=sys.stderr)
        return 1
    except RecursionError:
        print("That has too many brackets to be a sum.", file=sys.stderr)
        return 2
    note = " ".join(dict.fromkeys(result.notes))
    say = result.say
    if note.startswith("Read "):
        say += " I r" + re.split(r"\.(?:\s|$)", note)[0][1:] + "."
    if as_json:
        import json
        print(json.dumps({"answer": result.answer, "say": say, "lines": result.lines, "note": note}, ensure_ascii=False))
    else:
        print(result.answer, *("  " + line for line in result.lines), *(["  " + note] if note else []), sep="\n")
    return 0
