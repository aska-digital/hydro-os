"""Bars, steel shapes, concrete, wrap, dew point, areas and slopes.

Every number printed says how it was worked out. Results are a first look, not a
code check. Nothing here is copied from a code or a manual's tables, except the
nominal bar sizes, which are what a bar's number means.
"""
import math

from .reader import FEET, Quantity, Reader, Refused, Unclear, is_bare
from .units import ANGLE, AREA, LENGTH, NONE, TEMPERATURE, UNITS, VOLUME, kind, number, speak, write

INCHES, INCH, YARD3 = UNITS["in"], UNITS["in"].size, UNITS["cy"].size


class Answer:
    def __init__(self, answer, say, lines=(), notes=()):
        self.answer, self.say, self.lines, self.notes = answer, say, list(lines), list(notes)


def is_size(q):
    return q.dim == LENGTH or is_bare(q)


is_plain = is_bare


def is_share(q):
    return q.dim == NONE


def is_degrees(q):
    return q.dim in (TEMPERATURE, ANGLE) or is_plain(q)


class Items(Reader):
    """Reads sizes with labels in any order: 12 in x 12 in, 10 ft tall, h=10ft, 2 plies, lap 6 in."""

    def scan(self, labels, ignore):
        """Also keeps every amount in the order typed, those joined with x, and the one that stands before "round"."""
        sizes, named, last, chained = [], {}, None, False
        self.order, self.joined, self.across = [], [], None
        while not self.done():
            token = self.peek()
            if token.value in labels and not (token.value in UNITS and not self.next_is("=", ahead=1)):
                self.at += 1
                name, fits = labels[token.value]
                last_fits = last is not None and fits(last)
                if self.take("=") or not last_fits or chained and self.comes(fits, labels):
                    self.take("of", "at", "is")
                    value = self.quantity() if self.starts() else self.lost()
                    self.order.append(value)
                else:
                    value = last
                    sizes.remove(last)
                if not fits(value) or name in named:
                    raise Unclear(f"I do not understand the {token.raw} there.")
                named[name], last = value, None
            elif self.starts():
                last = self.quantity()
                sizes.append(last)
                self.order.append(last)
                chained = False
            elif self.next_is("x", "by") and (sizes or named):
                self.at += 1
                last = self.quantity() if self.starts() else self.lost()
                sizes.append(last)
                self.joined += [self.order[-1], last]
                self.order.append(last)
                chained = True
            elif token.value in ignore or token.value == ",":
                self.at += 1
                if token.value in ROUND and last and not chained:
                    self.across = last
                last = last if token.value == "square" else None
            else:
                self.lost()
        return sizes, named

    def starts(self):
        return self.peek().kind == "n" or self.next_is("a", "an") and self.unit_starts(1)

    def comes(self, fits, labels):
        """Is the next thing a quantity of the right kind, without a label of its own? Looks without moving."""
        at, notes = self.at, len(self.notes)
        try:
            return self.starts() and fits(self.quantity()) and self.peek().value not in labels
        except (Unclear, Refused):
            return False
        finally:
            self.at = at
            del self.notes[notes:]


GLUE = {"of", "a", "an", "the", "is", "in", "for", "with", "and", "at", "i", "do", "need", "are", "to", "much", "how", "what", "does", "it", "will", "take", "+"}
SHAPES = {"slab", "footing", "footings", "wall", "column", "beam", "pier", "caisson", "pad", "sidewalk", "driveway", "rectangle", "rectangular", "square", "pipe",
          "circle", "circular", "round", "cylinder", "tank", "trench", "hole", "room", "section", "box", "shaft", "pile", "opening", "duct", "cross", "sectional", "plate"}
UPRIGHT = {"column", "beam", "pier", "caisson", "pile", "shaft"}
ROUND = {"circle", "circular", "round", "cylinder", "pipe"}
ACROSS = {**dict.fromkeys(("diameter", "dia", "diam"), ("diameter", is_size)), "radius": ("radius", is_size)}
SIDES = {"thick": "thick", "thickness": "thick", "deep": "deep", "depth": "deep", "tall": "tall", "high": "tall", "height": "tall", "long": "long", "length": "long", "wide": "wide", "width": "wide"}
SIDE_LABELS = {word: (name, is_size) for word, name in SIDES.items()}


def across_at(reader, sizes, words):
    """Which size is the diameter: the one said to be round, the 24 in of a 10 ft x 24 in round pier, or the first."""
    if reader.across in sizes:
        return sizes.index(reader.across)
    return -1 if words & UPRIGHT and sizes[0].unit is FEET and sizes[-1].unit is INCHES else 0


def circle(reader, sizes, named, words):
    """The diameter, if this is a round shape. Takes it out of the sizes. Its unit must be said: a 24 pier 10 ft deep is not 24 ft."""
    if "radius" in named:
        radius = reader.fill_lengths([named["radius"]])[0]
        return Quantity(2 * radius.value, LENGTH, radius.parts, f"2 × {radius.text}", 1, unit=radius.unit)
    if "diameter" in named:
        return reader.fill_lengths([named["diameter"]])[0]
    if words & ROUND and (sizes or "wide" in named):
        across = named.pop("wide") if "wide" in named else sizes.pop(across_at(reader, sizes, words))
        across = reader.fill_lengths([across])[0]
        reader.note(f"Read {across.text} as the diameter.")
        return across
    return None


def sides(reader, sizes, named):
    """The sizes and the labelled sides, in the order typed."""
    kept = sizes + [named[name] for name in set(SIDES.values()) & named.keys()]
    return [q for q in reader.order if q in kept]


def round_area(reader, across):
    squared = reader.multiply(across, across)
    return Quantity(squared.value * math.pi / 4, AREA, squared.parts, f"π × ({across.text})² / 4", 1)


def geometry(given, notes, what):
    """area of 24 inch diameter, perimeter of 12 in x 18 in, volume of 4 ft diameter x 10 ft"""
    reader, words = Items(given, notes), {t.value for t in given}
    sizes, named = reader.scan({**ACROSS, **SIDE_LABELS}, GLUE | SHAPES | {what})
    count = len(sides(reader, sizes, named))
    if not all(map(is_size, sizes)) or not (sizes or named) or count > 3 or count == 1 and not (named.keys() & {"diameter", "radius"} or words & (ROUND | {"square"})):
        raise Unclear(f"To get {'an' if what[0] == 'a' else 'a'} {what} I need the sizes, such as 12 in x 18 in or 24 in diameter.")
    across = circle(reader, sizes, named, words)
    sizes = reader.fill_lengths(sides(reader, sizes, named))
    if what in ("circumference", "perimeter") and across and not sizes:
        return Quantity(math.pi * across.value, LENGTH, across.parts, f"π × {across.within(1)}", 1)
    if what == "perimeter" and len(sizes) == 2:
        return Quantity(2 * (sizes[0].value + sizes[1].value), LENGTH, sizes[0].parts, f"2 × ({sizes[0].text} + {sizes[1].text})", 1)
    if across and len(sizes) == (what == "volume"):
        area = round_area(reader, across)
        return reader.multiply(area, sizes[0]) if sizes else area
    if what == "area" and len(sizes) == 1 and "square" in words:
        sizes *= 2
    if not across and len(sizes) == {"area": 2, "volume": 3}.get(what):
        total = sizes[0]
        for size in sizes[1:]:
            total = reader.multiply(total, size)
        return total
    raise Unclear(f"I need {'three sizes' if what == 'volume' else 'two sizes'} for {'an' if what[0] == 'a' else 'a'} {what}, or a diameter.")


# ---- Concrete

def concrete_sizes(reader, sizes, named, words):
    """Fill in missing units the way slabs are said: 20 x 30 by 6 inch, or 6 inch slab 20 x 30, is feet, feet and inches."""
    def ask(q):
        raise Refused(f"Please say the unit of {q.text}, such as {q.text} ft or {q.text} in.")

    alone = [q for q in sizes if q not in reader.joined]
    down = named.get("thick") or named.get("deep")
    thick = named.get("thick") or (alone[0] if len(alone) == 1 else down or sizes[-1])
    apart = alone == [thick]        # 4 inch slab, 20 x 30
    side = thick in (named.get("long"), named.get("wide")) or thick is named.get("tall") and thick.unit is not INCHES
    flat = not side and not words & UPRIGHT         # the last size can be the thickness of something lying down
    a, b = (q for q in sizes if q is not thick)
    unit, last = a.unit or b.unit or FEET, thick.unit
    if is_bare(a) or is_bare(b):
        q = a if is_bare(a) else b
        if is_bare(a) and is_bare(b):
            sure = flat and last in (None, INCHES)
        elif unit.size < 0.1:           # 12 x 12 in column, 10 ft. In 4 in x 20 x 30 ft the 20 could be either.
            sure = apart
        else:
            sure = q is not down and (apart or flat and last is not unit)
        if not sure:
            ask(q)
    if is_bare(thick):
        if not flat or (b.unit or unit) is not unit or thick.value >= 4 and unit is not FEET:
            ask(thick)
        last = INCHES if thick.value >= 4 else unit
    given = {q: u for q, u in ((a, unit), (b, unit), (thick, last)) if is_bare(q)}
    if not given:
        return sizes
    filled = [Quantity(q.value * given[q].size, LENGTH, given[q].parts, f"{q.text} {given[q].symbol}", unit=given[q]) if q in given else q for q in sizes]
    texts, spoken = [q.text for q in given], [u.spoken for u in given.values()]
    note = f"Read {', '.join(texts[:-1])}{' and ' if texts[1:] else ''}{texts[-1]} as {', '.join(spoken[:-1]) + ' and ' + spoken[-1] if len(set(spoken)) > 1 else spoken[0]}."
    if thick in given and unit is FEET:
        other = FEET if last is INCHES else INCHES
        note += f" If the {thick.text} is {other.spoken}, it is {write(math.prod(q.value for q in filled) * other.size / last.size, UNITS['cy'], 4)}."
    reader.note(note)
    return filled


def concrete(given, notes, target=None):
    reader, words = Items(given, notes), {t.value for t in given}
    labels = {**ACROSS, **SIDE_LABELS, **dict.fromkeys(("waste", "extra", "overage"), ("waste", is_share)), **dict.fromkeys(("truck", "trucks"), ("truck", lambda q: is_plain(q) or q.dim in (LENGTH, VOLUME)))}
    ignore = GLUE | SHAPES | {"concrete", "volume", "yard", "yards", "cubic", "many", "pour", "add", "plus"}
    sizes, named = reader.scan(labels, ignore)
    loose = [q for q in sizes if q.how == "percent"]
    if loose and "waste" not in named:
        named["waste"] = loose[0]
        reader.note(f"Read {loose[0].text} as waste.")
    sizes = [q for q in sizes if q.how != "percent"]
    count = len(sides(reader, sizes, named))
    needed = 1 if named.keys() & {"diameter", "radius"} else 2 if words & ROUND and count == 2 else 3
    if count != needed or not all(map(is_size, sizes)):
        raise Unclear("For concrete I need three sizes, such as 20 ft x 30 ft x 6 in, or a diameter and a depth.")
    across = circle(reader, sizes, named, words) if count < 3 else None
    if across:
        volume = reader.multiply(round_area(reader, across), reader.fill_lengths(sides(reader, sizes, named))[0])
    else:
        a, b, c = concrete_sizes(reader, sides(reader, sizes, named), named, words)
        volume = reader.multiply(reader.multiply(a, b), c)
    waste = named["waste"].value if "waste" in named else 0
    if "waste" in named and named["waste"].how != "percent":
        waste /= 100
    if not 0 <= waste <= 1 or volume.value <= 0:
        raise Refused("Waste must be between 0% and 100%, and every size more than zero.")
    truck = 10.0
    if "truck" in named:
        q = named["truck"]
        truck = q.value / (YARD3 if q.dim == VOLUME else UNITS["yd"].size if q.dim == LENGTH else 1)
        if truck <= 0:
            raise Refused("A truck must hold more than zero.")
    total = volume.value * (1 + waste)
    loads = math.ceil(total / YARD3 / truck - 1e-9)
    unit = target if target is not None and target.dim == VOLUME else UNITS["cy"]
    lines = [f"{volume.text} = " + " = ".join(write(volume.value, UNITS[u]) for u in ("ft³", "yd³", "m³"))]
    if waste:
        lines.append(f"With {number(waste * 100)}% waste: {write(total, unit)}")
    else:
        reader.note("No waste is included. Add it with: waste 10%.")
    lines.append(f"{loads} truck{'s' if loads != 1 else ''} at {number(truck)} yd³ a load" + ("" if "truck" in named else " (for another size, add: truck=8)"))
    text = f"{write(total, unit, 4)}{f' with {number(waste * 100)}% waste' if waste else ''}"
    return Answer(text, f"That is {number(total / unit.size, 3)} {unit.spoken} of concrete{f', with {number(waste * 100)} percent waste' if waste else ''}.", lines, notes)


# ---- FRP wrap

def wrap(given, notes):
    reader, words = Items(given, notes), {t.value for t in given}
    labels = {**ACROSS, **dict.fromkeys(("h", "height", "tall", "high", "long", "length"), ("height", is_size)), **dict.fromkeys(("plies", "ply", "layers", "layer"), ("plies", is_plain)),
              **dict.fromkeys(("lap", "overlap"), ("lap", is_size)), **dict.fromkeys(("count", "qty", "columns"), ("count", is_plain))}
    ignore = GLUE | {"wrap", "column", "round", "circular", "square", "rectangular", "frp", "cfrp", "gfrp", "carbon", "glass", "fiber", "fabric", "area", "each", "per"}
    sizes, named = reader.scan(labels, ignore)
    is_round = bool(named.keys() & {"diameter", "radius"} or words & ROUND)
    if "height" not in named and len(sizes) == (1 if named.keys() & {"diameter", "radius"} else 2 if is_round else 3):
        named["height"] = sizes.pop(-1 if len(sizes) != 2 else across_at(reader, sizes, words) - 1)
        reader.note(f"Read {named['height'].text} as the height.")
    if "square" in words and len(sizes) == 1:
        sizes *= 2
    if "height" in named and len(sizes) == 1 and not is_round and is_size(sizes[0]):
        raise Unclear(f"Is the {sizes[0].text} column round or square? Add one of those words.")
    if "height" not in named or not all(map(is_size, sizes)) or len(sizes) != (0 if named.keys() & {"diameter", "radius"} else 1 if is_round else 2):
        raise Unclear("For a wrap I need the column and its height, such as: wrap column 12in x 12in h=10ft plies=2 lap=8in.")
    height = reader.fill_lengths([named["height"]])[0]
    plies, count = (named[k].value if k in named else 1 for k in ("plies", "count"))
    if plies != int(plies) or count != int(count) or not 1 <= plies <= 50 or count < 1:
        raise Refused("Plies and count must be whole numbers, 1 or more.")
    lap = reader.fill_lengths([named["lap"]])[0] if "lap" in named else None
    if is_round:
        across = circle(reader, sizes, named, words)
        around, how = math.pi * across.value, f"π × {across.within(0)}"
    else:
        a, b = reader.fill_lengths(sizes)
        around, how = 2 * (a.value + b.value), f"2 × ({a.text} + {b.text})"
    extra = lap.value if lap else 0
    if min(around, height.value) <= 0 or not 0 <= extra < around:
        raise Refused("The sizes must be more than zero, and the lap shorter than the way around the column.")
    surface, fabric = around * height.value * count, (around + extra) * height.value * plies * count
    feet, sqft = lambda v: write(v, FEET), lambda v: write(v, UNITS["sf"])
    each = f" × {number(count)} columns" if count > 1 else ""
    lines = [f"Around: {how} = {feet(around)}" + (f", plus {lap.text} lap on each ply" if lap else ""),
             f"Concrete covered: {feet(around)} × {height.text}{each} = {sqft(surface)}",
             f"Fabric: {feet(around + extra)} × {height.text} × {number(plies)} {'plies' if plies > 1 else 'ply'}{each} = {sqft(fabric)} = {write(fabric, UNITS['m²'])}"]
    if "plies" not in named:
        reader.note("No plies were given, so this is for 1 ply. Add plies=2 for two.")
    if not lap:
        reader.note("No lap is included. Add it with lap=8in, from the product data sheet.")
    reader.note("Flat geometry only: no waste, and rounded corners are not deducted.")
    return Answer(f"{write(fabric, UNITS['sf'], 4)} of fabric", f"That is {number(fabric / UNITS['sf'].size, 3)} square feet of fabric, for {number(plies)} {'plies' if plies > 1 else 'ply'}"
                  f"{'' if lap else ' with no lap'}.", lines, notes)


# ---- Reinforcing bars. Nominal diameter in, area in2, weight lb/ft: what the bar number stands for (ASTM A615).

BARS = {3: (0.375, 0.11, 0.376), 4: (0.500, 0.20, 0.668), 5: (0.625, 0.31, 1.043), 6: (0.750, 0.44, 1.502), 7: (0.875, 0.60, 2.044), 8: (1.000, 0.79, 2.670),
        9: (1.128, 1.00, 3.400), 10: (1.270, 1.27, 4.303), 11: (1.410, 1.56, 5.313), 14: (1.693, 2.25, 7.65), 18: (2.257, 4.00, 13.60)}


def is_bar(given):
    values = [t.value for t in given]
    marked = any(v in ("#", "no", "number") and given[i + 1].kind == "n" and (v == "#" or {"bar", "bars", "rebar"} & set(values)) for i, v in enumerate(values[:-1]))
    return marked or values[0] in ("bar", "rebar") and len(given) > 1


def bar(given, notes):
    reader, size, count, spacing, length, asked = Reader(given, notes), None, None, None, None, None
    ignore = {"bar", "bars", "rebar", "rebars", "reinforcing", "steel", "of", "a", "an", "the", "size", "what", "is", "does", "for", "long", "x", ",", "(", ")", "-", "each",
              "way", "oc", "o", "c", "on", "center", "centers", "in"}
    properties = {"area": "area", "weight": "weight", "weigh": "weight", "weighs": "weight", "diameter": "diameter", "dia": "diameter"}
    numbered = any(t.value in ("#", "no", "number") for t in given)
    while not reader.done():
        token = reader.peek()
        if reader.take("#", "no", "number") or token.kind == "n" and not numbered and size is None:
            if size is not None or reader.peek().kind != "n":
                reader.lost()
            size = reader.take_number().value
        elif reader.take("@", "at", "spaced", "spacing", "every"):
            reader.take("@", "at", "of", "=")
            spacing = reader.quantity()
            if spacing.dim == NONE and not spacing.how:
                spacing = Quantity(spacing.value * INCH, LENGTH, {"in": 1}, f"{spacing.text} in", unit=INCHES)
                reader.note(f"Read the spacing as {spacing.text}.")
        elif token.kind == "n":
            q = reader.quantity()
            if q.dim == LENGTH and length is None:
                length = q
            elif q.dim == NONE and not q.how and count is None and size is None and q.value == int(q.value) >= 1:
                count = q.value
            else:
                reader.lost()
        elif token.value in properties:
            asked = properties[token.value]
            reader.at += 1
        elif token.value in ignore:
            reader.at += 1
        else:
            reader.lost()
    if size is None:
        raise Unclear("Which bar? Type it like #5.")
    if size not in BARS:
        raise Refused(f"There is no #{number(size)} bar. Bars are #3 to #11, #14 and #18.")
    diameter, area, weight = BARS[size]
    name = f"#{int(size)}"
    facts = {"diameter": f"{diameter:.3f} in diameter", "area": f"{area:.2f} in²", "weight": f"{number(weight)} lb/ft"}
    metric = f"{diameter * 25.4:.1f} mm diameter, {number(area * 645.16, 3)} mm², {write(weight * UNITS['plf'].size / 9.80665, UNITS['kg/m'], 4)}"
    note = "Nominal sizes, as used in design."
    if spacing or length or count:
        note = f"Uses the nominal {facts['area']} and {facts['weight']} for one {name}."
    reader.note(note)
    if spacing:
        if spacing.dim != LENGTH or spacing.value <= 0:
            raise Refused("The spacing must be a length, such as 12 in.")
        if length or count:
            raise Unclear("Ask for a spacing or a number of bars, not both.")
        per_foot = area * FEET.size / spacing.value
        return Answer(f"{number(per_foot, 3)} in²/ft", f"Number {int(size)} bars at {spacing.text.replace(' in', ' inches')} give {number(per_foot, 3)} square inches per foot.",
                      [f"{name} at {spacing.text}: {area:.2f} in² × 12 in / {spacing.text} = {number(per_foot, 3)} in²/ft = {number(per_foot * 645.16 / 0.3048, 4)} mm²/m",
                       f"Weight: {number(weight * FEET.size / spacing.value, 4)} lb/ft² one way"], notes)
    count = int(count or 1)
    bars = f"{count} {name} bars" if count > 1 else f"One {name} bar"
    if length:
        total = count * weight * length.value / FEET.size
        return Answer(f"{number(total, 4)} lb", f"{bars.replace('#', 'number ')}, {length.text.replace(' ft', ' feet')} long, {'weigh' if count > 1 else 'weighs'} {number(total, 3)} pounds.",
                      [f"{count} × {length.text} × {number(weight)} lb/ft = {number(total, 4)} lb = {number(total * 0.45359237, 4)} kg"], notes)
    if count > 1:
        if asked == "weight":
            return Answer(f"{number(count * weight, 4)} lb/ft", f"{bars.replace('#', 'number ')} weigh {number(count * weight, 4)} pounds per foot.", [f"{count} × {number(weight)} lb/ft"], notes)
        return Answer(f"{count * area:.2f} in²", f"{bars.replace('#', 'number ')} have {count * area:.2f} square inches of steel.",
                      [f"{count} × {area:.2f} in² = {count * area:.2f} in² = {number(count * area * 645.16, 4)} mm²", f"Weight: {number(count * weight, 4)} lb/ft"], notes)
    said = {"diameter": f"{number(diameter)} inches across", "area": speak(area * INCH ** 2, UNITS["in²"]), "weight": f"{number(weight)} pounds per foot"}
    if asked:
        return Answer(facts[asked], f"A number {int(size)} bar is {said[asked]}.", [f"{name}: " + ", ".join(facts.values()), metric], notes)
    return Answer(f"{name}: " + ", ".join(facts.values()), f"A number {int(size)} bar is {said['diameter']}, {said['area']}, and {said['weight']}.", [metric], notes)


# ---- Steel W shapes, from the plate sizes in FreeCAD's own (LGPL) list

SHAPE_FILE = "/usr/share/freecad/Mod/BIM/Presets/profiles.csv"


def shape_list(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            rows = [line.strip().split(",") for line in f if line.startswith("American Wide Flange,")]
        return {row[1].upper(): [float(x) / 25.4 for x in row[3:7]] for row in rows}
    except (OSError, ValueError, IndexError):
        raise Refused("The steel shape list comes with FreeCAD, and I cannot read it on this computer.") from None


def shape_at(given):
    """Where W 8 x 31 is written, or None."""
    for i in range(len(given) - 3):
        if given[i].value == "w" and given[i + 1].kind == given[i + 3].kind == "n" and given[i + 2].value in ("x", "by"):
            return i
    return None


def shape(given, notes, path=None):
    at = shape_at(given)
    if at is None:
        raise Refused("I have steel W shapes only. Type one like W8x31.")
    name = f"W{given[at + 1].raw}X{given[at + 3].raw}"
    reader, length, asked = Reader(given[:at] + given[at + 4:], notes), None, None
    ignore = {"shape", "shapes", "steel", "beam", "column", "section", "of", "a", "an", "the", "for", "does", "is", "what", "long", "x", "how", "much", ","}
    named = {"area": "area", "weight": "weight", "weigh": "weight", "weighs": "weight", "depth": "depth", "deep": "depth", "width": "width", "inertia": "Ix", "modulus": "Sx",
             **{p.lower(): p for p in ("Ix", "Sx", "Zx", "rx", "Iy", "Sy", "Zy", "ry")}}
    while not reader.done():
        token = reader.peek()
        if token.value in named:
            asked = named[token.value]
            reader.at += 1
        elif token.value in ignore or token.value == "moment" and asked is None:
            reader.at += 1
        elif token.kind == "n" and length is None:
            length = reader.quantity()
            if length.dim != LENGTH:
                reader.lost()
        else:
            reader.lost()
    shapes = shape_list(path or SHAPE_FILE)
    if name not in shapes:
        near = [s.replace("X", "x") for s in shapes if s.startswith(name.split("X")[0] + "X")]
        raise Refused(f"{name.replace('X', 'x')} is not in the list." + (f" The {name.split('X')[0]} shapes in it are {', '.join(near)}." if near else " It goes from W4x13 to W27x178."))
    width, depth, web, flange = shapes[name]
    weight, name = float(name.split("X")[1]), name.replace("X", "x")
    clear = depth - 2 * flange
    area = 2 * width * flange + clear * web
    ix, iy = (width * depth ** 3 - (width - web) * clear ** 3) / 12, (2 * flange * width ** 3 + clear * web ** 3) / 12
    zx, zy = width * flange * (depth - flange) + web * clear ** 2 / 4, flange * width ** 2 / 2 + clear * web ** 2 / 4
    values = {"weight": (weight, "lb/ft"), "depth": (depth, "in"), "width": (width, "in"), "area": (area, "in²"),
              "Ix": (ix, "in⁴"), "Sx": (2 * ix / depth, "in³"), "Zx": (zx, "in³"), "rx": (math.sqrt(ix / area), "in"),
              "Iy": (iy, "in⁴"), "Sy": (2 * iy / width, "in³"), "Zy": (zy, "in³"), "ry": (math.sqrt(iy / area), "in")}
    text = lambda key: f"{number(values[key][0], 3)} {values[key][1]}"
    if length or asked in ("weight",):
        total = weight * (length.value / FEET.size if length else 1)
        reader.note("The weight is the number in the shape's name.")
        if length:
            return Answer(f"{number(total)} lb", f"That beam weighs {number(total, 4)} pounds.", [f"{name}: {number(weight)} lb/ft × {length.text} = {number(total)} lb = {number(total * 0.45359237, 5)} kg"], notes)
        return Answer(text("weight"), f"A {name.replace('x', ' by ')} weighs {number(weight)} pounds per foot.", [f"= {number(weight * 0.45359237 / FEET.size, 4)} kg/m"], notes)
    reader.note("Computed without fillets from the plate sizes in FreeCAD's list, so a little lower than the AISC tables. Use the AISC Manual for design.")
    lines = [f"Depth {depth:.2f} in, flange {width:.2f} × {flange:.3f} in, web {web:.3f} in",
             "Strong way: " + ", ".join(f"{k} {text(k)}" for k in ("Ix", "Sx", "Zx", "rx")), "Weak way: " + ", ".join(f"{k} {text(k)}" for k in ("Iy", "Sy", "Zy", "ry")),
             f"= {number(depth * 25.4, 4)} mm deep, {number(area * 645.16, 4)} mm², {number(weight * 0.45359237 / FEET.size, 4)} kg/m"]
    said = f"A {name.replace('x', ' by ')}"
    if asked:
        spoken = {"in²": "square inches", "in⁴": "inches to the fourth", "in³": "cubic inches", "in": "inches"}[values[asked][1]]
        return Answer(text(asked), f"{said} has {asked if asked[0] in 'ISZr' else 'a ' + asked} of about {number(values[asked][0], 3)} {spoken}.".replace("a area", "an area"), [f"{name}: {number(weight)} lb/ft, {text('area')}", *lines], notes)
    return Answer(f"{name}: {number(weight)} lb/ft, {number(depth, 3)} in deep, {text('area')}",
                  f"{said} is {number(depth, 3)} inches deep and weighs {number(weight)} pounds per foot, with an area of about {number(area, 3)} square inches.", lines, notes)


# ---- Dew point

MAGNUS_A, MAGNUS_B = 17.62, 243.12      # over water, -45 to 60 °C (Sonntag 1990; also in the WMO guide to instruments)


def dew_point_c(celsius, humidity):
    """Magnus formula. humidity from 0 to 1."""
    g = math.log(humidity) + MAGNUS_A * celsius / (MAGNUS_B + celsius)
    return MAGNUS_B * g / (MAGNUS_A - g)


def dewpoint(given, notes):
    reader = Items(given, notes)
    labels = {**dict.fromkeys(("surface", "concrete", "substrate"), ("surface", is_degrees)), "air": ("air", is_degrees), **dict.fromkeys(("humidity", "rh"), ("humidity", is_share))}
    ignore = GLUE | {"dew", "point", "dewpoint", "relative", "temperature", "temp", "when", "outside", "if"}
    sizes, named = reader.scan(labels, ignore)
    percents = [q for q in sizes if q.how == "percent"]
    rest = [q for q in sizes if q.how != "percent"]
    humidity = named.get("humidity") or (percents.pop(0) if percents else None)
    air = named.get("air") or (rest.pop(0) if rest else None)
    if not humidity or not air or percents or rest:
        raise Unclear("For a dew point I need the air temperature and the humidity, such as: dewpoint 75F 60%. Add the concrete with: surface 65F.")

    def fahrenheit(q):
        if not is_degrees(q):
            raise Refused(f"{q.text} is {kind(q.dim)}, not a temperature.")
        if q.dim != TEMPERATURE:
            value = q.value / (UNITS["deg"].size if q.dim == ANGLE else 1)
            reader.note(f"Read {number(value)} as {number(value)}°F.")
            return value
        return (q.value - UNITS["°F"].zero) / UNITS["°F"].size

    air_f = fahrenheit(air)
    share = humidity.value / (1 if humidity.how == "percent" else 100)
    air_c = (air_f - 32) / 1.8
    if not 0.01 <= share <= 1:
        raise Refused("Humidity must be between 1% and 100%.")
    if not -45 <= air_c <= 60:
        raise Refused("This formula holds from -49°F to 140°F.")
    dew_c = dew_point_c(air_c, share)
    dew_f = dew_c * 1.8 + 32
    lines = [f"Air {air_f:.4g}°F at {share * 100:.4g}% humidity: dew point {dew_f:.1f}°F = {dew_c:.1f}°C", f"The air is {air_f - dew_f:.1f}°F above it."]
    say = f"The dew point is {dew_f:.0f} degrees Fahrenheit."
    if "surface" in named:
        surface = fahrenheit(named["surface"])
        gap = surface - dew_f
        words = f"{abs(gap):.1f}°F {'above' if gap > 0 else 'below'} the dew point"
        lines.insert(1, f"Surface {surface:.4g}°F is {words}" + ("." if gap > 0 else ": water will form on it."))
        say = f"The dew point is {dew_f:.0f}, and the surface is {abs(gap):.1f} degrees {'above' if gap > 0 else 'below'} it."
        reader.note("FRP specifications often ask for a surface more than 5°F above the dew point (Iowa DOT DS-23013 is one). Check the product data sheet.")
    lines.append(f"Magnus formula: g = ln(RH) + {MAGNUS_A} T / ({MAGNUS_B} + T), dew point = {MAGNUS_B} g / ({MAGNUS_A} - g), T in °C")
    return Answer(f"{dew_f:.1f}°F", say, lines, notes)


# ---- Slopes

def is_slope(given):
    values = {t.value for t in given}
    if "over" in values:            # 1/4 in per ft over 40 ft
        reader = Reader(given[:[t.value for t in given].index("over")], [])
        try:
            rise = reader.quantity()
            if reader.done() and rise.dim == NONE and rise.unit:
                return True
        except (Unclear, Refused):
            pass
    return bool(values & {"slope", "grade", "pitch", "incline"}) or ":" in values and ("h" in values or "v" in values or "ramp" in values)


def slope(given, notes):
    """2% grade over 150 ft, 4:12 pitch, 2H:1V, 3 ft in 150 ft slope. Returns (rise/run, length or None)."""
    keep = [t for t in given if t.value not in {"slope", "grade", "pitch", "incline", "roof", "ramp", "a", "an", "the", "of", "with", "side", "long", "at", "is"}]
    reader = Items(keep, notes)

    def item():
        if reader.peek().kind == "n" and (reader.next_is(":", ahead=1) or reader.next_is("h", "v", ahead=1) and reader.next_is(":", ahead=2)):
            first, mark = reader.take_number(), reader.take("h", "v")
            reader.at += 1
            second, other = reader.take_number(), reader.take("h", "v")
            if not first.value or not second.value or bool(mark) != bool(other) or mark and mark.value == other.value:
                reader.lost()
            if not mark:
                return unmarked(first.value, second.value, first.raw, second.raw, f"{first.raw}:{second.raw}")
            run, rise = (first.value, second.value) if mark.value == "h" else (second.value, first.value)
            return Quantity(rise / run, text=f"{number(run)}H:{number(rise)}V", how="slope")
        q = reader.quantity()
        if q.dim == ANGLE:
            return Quantity(math.tan(q.value), text=q.text, how="slope")
        at = reader.at
        if is_size(q) and reader.take("to", "on") and reader.starts():           # 3 to 1, the same as 3:1
            other = reader.quantity()
            if is_size(other) and other.dim == q.dim and q.value and other.value:
                return unmarked(q.value, other.value, q.text, other.text, f"{q.text} {reader.given[at].value} {other.text}")
        reader.at = at
        return q

    def unmarked(first, second, first_text, second_text, typed):
        """3:1 does not say which is the rise. The longer is the run: 3:1 for earth, 4:12 for a roof, 1:12 for a ramp."""
        (rise, rise_text), (run, run_text) = sorted(((first, first_text), (second, second_text)), key=lambda side: side[0])
        if run != rise:
            reader.note(f"Read {typed} as {run_text} horizontal to {rise_text} vertical. The other way round it is {number(math.degrees(math.atan(run / rise)), 4)}°.")
        return Quantity(rise / run, text=f"{rise_text} in {run_text}", how="slope")

    if not keep:
        raise Unclear("Which slope? Type it like 2% grade, 4:12 pitch or 2H:1V.")
    first, second = item(), None
    if reader.take("in", "on", "over", "for", "across", "per", "/", "along", "to"):
        second = item()
    if not reader.done():
        reader.lost()
    if second is not None and first.dim == second.dim and first.how != "percent" and first.how != "slope" and first.dim in (LENGTH, NONE):
        if not second.value:
            raise Refused("That divides by zero.")
        return Quantity(first.value / second.value, text=f"{first.text} in {second.text}", how="slope"), None
    if first.dim != NONE or not (first.how or first.text.count("/") == 1 or first.unit) or second is not None and second.dim != LENGTH:
        raise Unclear("Which slope? Type it like 2% grade, 4:12 pitch or 2H:1V.")
    return Quantity(first.value, text=first.text, how="slope"), second
