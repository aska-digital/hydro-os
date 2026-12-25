"""Units: what each one is worth, what people call it, and how results are written.

Every size comes from its definition: 1 in = 25.4 mm, 1 lb = 0.45359237 kg,
standard gravity = 9.80665 m/s2, 1 US gallon = 231 in3. Other units are built
from those, so there is no second number to get wrong.

A dimension is a tuple of powers: (length, mass, time, temperature, angle, money).
"lb" is a force, as on drawings. Where a mass is wanted, standard gravity links
the two, which makes 1 lb exactly 0.45359237 kg.
"""
import math

GRAVITY = 9.80665
LB = 0.45359237 * GRAVITY
FOOT = 0.3048

NONE = (0, 0, 0, 0, 0, 0)
LENGTH = (1, 0, 0, 0, 0, 0)
AREA = (2, 0, 0, 0, 0, 0)
VOLUME = (3, 0, 0, 0, 0, 0)
MASS = (0, 1, 0, 0, 0, 0)
TIME = (0, 0, 1, 0, 0, 0)
TEMPERATURE = (0, 0, 0, 1, 0, 0)
ANGLE = (0, 0, 0, 0, 1, 0)
MONEY = (0, 0, 0, 0, 0, 1)
FORCE = (1, 1, -2, 0, 0, 0)
STRESS = (-1, 1, -2, 0, 0, 0)
ACCELERATION = (1, 0, -2, 0, 0, 0)

NAMES = {
    NONE: "plain number", LENGTH: "length", AREA: "area", VOLUME: "volume", (4, 0, 0, 0, 0, 0): "moment of inertia",
    MASS: "mass", FORCE: "force", (0, 1, -2, 0, 0, 0): "load per length", STRESS: "stress", (2, 1, -2, 0, 0, 0): "moment",
    (-2, 1, -2, 0, 0, 0): "unit weight", (-3, 1, 0, 0, 0, 0): "density", (-2, 1, 0, 0, 0, 0): "mass per area",
    (-1, 1, 0, 0, 0, 0): "mass per length", TIME: "time", (1, 0, -1, 0, 0, 0): "speed", ACCELERATION: "acceleration",
    (3, 0, -1, 0, 0, 0): "flow", TEMPERATURE: "temperature", ANGLE: "angle", MONEY: "sum of money"}


class Unit:
    """size: how many SI base units. parts: the simple units it is made of, with powers."""
    __slots__ = ("symbol", "spoken", "size", "dim", "parts", "zero")

    def __init__(self, symbol, spoken, size, dim, parts=None, zero=0.0):
        self.symbol, self.spoken, self.size, self.dim, self.zero = symbol, spoken, size, dim, zero
        self.parts = {symbol: 1} if parts is None else parts


def article(word):
    return ("an " if word[0] in "aeiou" else "a ") + word


def kind(dim):
    return article(NAMES[dim]) if dim in NAMES else "a mixed unit"


# symbol, spoken, size in SI units, dimension, other names people type
SIMPLE = [
    ("in", "inches", 0.0254, LENGTH, 'inch inches "'),
    ("ft", "feet", FOOT, LENGTH, "foot feet ' lf"),
    ("yd", "yards", 3 * FOOT, LENGTH, "yard yards yds"),
    ("mi", "miles", 5280 * FOOT, LENGTH, "mile miles"),
    ("mil", "mils", 0.0254 / 1000, LENGTH, "mils"),
    ("US survey ft", "US survey feet", 1200 / 3937, LENGTH, "usft"),
    ("mm", "millimeters", 0.001, LENGTH, "millimeter millimeters millimetre millimetres"),
    ("cm", "centimeters", 0.01, LENGTH, "centimeter centimeters centimetre centimetres"),
    ("m", "meters", 1.0, LENGTH, "meter meters metre metres"),
    ("km", "kilometers", 1000.0, LENGTH, "kilometer kilometers kilometre kilometres"),
    ("acre", "acres", 43560 * FOOT ** 2, AREA, "acres"),
    ("ha", "hectares", 10000.0, AREA, "hectare hectares"),
    ("gal", "gallons", 231 * 0.0254 ** 3, VOLUME, "gallon gallons gals"),
    ("qt", "quarts", 57.75 * 0.0254 ** 3, VOLUME, "quart quarts"),
    ("pt", "pints", 28.875 * 0.0254 ** 3, VOLUME, "pint pints"),
    ("fl oz", "fluid ounces", 231 / 128 * 0.0254 ** 3, VOLUME, "floz"),
    ("L", "liters", 0.001, VOLUME, "l liter liters litre litres"),
    ("mL", "milliliters", 1e-6, VOLUME, "ml milliliter milliliters"),
    ("lb", "pounds", LB, FORCE, "lbs pound pounds lbf"),
    ("kip", "kips", 1000 * LB, FORCE, "kips k"),
    ("ton", "tons", 2000 * LB, FORCE, "tons"),
    ("oz", "ounces", LB / 16, FORCE, "ounce ounces"),
    ("N", "newtons", 1.0, FORCE, "n newton newtons"),
    ("kN", "kilonewtons", 1000.0, FORCE, "kn kilonewton kilonewtons"),
    ("MN", "meganewtons", 1e6, FORCE, "mn meganewton meganewtons"),
    ("kgf", "kilograms force", GRAVITY, FORCE, ""),
    ("kg", "kilograms", 1.0, MASS, "kgs kilo kilos kilogram kilograms"),
    ("g", "grams", 0.001, MASS, "gram grams"),
    ("tonne", "metric tons", 1000.0, MASS, "tonnes"),
    ("slug", "slugs", LB / FOOT, MASS, "slugs"),
    ("lbm", "pounds", 0.45359237, MASS, ""),
    ("Pa", "pascals", 1.0, STRESS, "pascal pascals"),
    ("kPa", "kilopascals", 1e3, STRESS, "kpa kilopascal kilopascals"),
    ("MPa", "megapascals", 1e6, STRESS, "mpa megapascal megapascals"),
    ("GPa", "gigapascals", 1e9, STRESS, "gpa gigapascal gigapascals"),
    ("bar", "bar", 1e5, STRESS, "bars"),
    ("atm", "atmospheres", 101325.0, STRESS, "atmosphere atmospheres"),
    ("s", "seconds", 1.0, TIME, "sec secs second seconds"),
    ("min", "minutes", 60.0, TIME, "mins minute minutes"),
    ("hr", "hours", 3600.0, TIME, "h hrs hour hours"),
    ("day", "days", 86400.0, TIME, "days"),
    ("week", "weeks", 604800.0, TIME, "weeks"),
    ("rad", "radians", 1.0, ANGLE, "radian radians"),
    ("°", "degrees", math.pi / 180, ANGLE, "deg degs degree degrees"),
    ("'", "arc minutes", math.pi / 10800, ANGLE, "arcmin"),
    ('"', "arc seconds", math.pi / 648000, ANGLE, "arcsec"),
    ("%", "percent", 0.01, NONE, "percent percentage pct"),
    ("$", "dollars", 1.0, MONEY, "dollar dollars"),
]

# symbol, spoken, made of, other names
BUILT = [
    ("ft²", "square feet", "ft2", "sf sqft"), ("in²", "square inches", "in2", "sqin"), ("yd²", "square yards", "yd2", "sy sqyd"),
    ("m²", "square meters", "m2", "sqm"), ("mm²", "square millimeters", "mm2", ""),
    ("ft³", "cubic feet", "ft3", "cf cuft"), ("in³", "cubic inches", "in3", ""), ("yd³", "cubic yards", "yd3", "cy cuyd"),
    ("m³", "cubic meters", "m3", ""), ("mm³", "cubic millimeters", "mm3", ""), ("acre·ft", "acre feet", "acre ft", "acft"),
    ("in⁴", "inches to the fourth", "in4", ""), ("ft⁴", "feet to the fourth", "ft4", ""),
    ("mm⁴", "millimeters to the fourth", "mm4", ""),
    ("lb/ft", "pounds per foot", "lb ft-1", "plf"), ("kip/ft", "kips per foot", "kip ft-1", "klf"),
    ("lb/in", "pounds per inch", "lb in-1", "pli"), ("kip/in", "kips per inch", "kip in-1", ""),
    ("kN/m", "kilonewtons per meter", "kN m-1", ""), ("N/m", "newtons per meter", "N m-1", ""), ("kg/m", "kilograms per meter", "kg m-1", ""),
    ("psi", "psi", "lb in-2", ""), ("ksi", "ksi", "kip in-2", ""),
    ("psf", "pounds per square foot", "lb ft-2", ""), ("ksf", "kips per square foot", "kip ft-2", ""),
    ("lb·ft", "foot pounds", "lb ft", "lbft ftlb ftlbs"), ("kip·ft", "kip feet", "kip ft", ""),
    ("lb·in", "inch pounds", "lb in", ""), ("kip·in", "kip inches", "kip in", ""),
    ("kN·m", "kilonewton meters", "kN m", "knm"), ("N·m", "newton meters", "N m", "nm"),
    ("lb/ft³", "pounds per cubic foot", "lb ft-3", "pcf"), ("kip/ft³", "kips per cubic foot", "kip ft-3", "kcf"),
    ("lb/in³", "pounds per cubic inch", "lb in-3", "pci"), ("kN/m³", "kilonewtons per cubic meter", "kN m-3", ""),
    ("kg/m³", "kilograms per cubic meter", "kg m-3", ""), ("kg/m²", "kilograms per square meter", "kg m-2", ""),
    ("oz/yd²", "ounces per square yard", "oz yd-2", "osy"), ("g/m²", "grams per square meter", "g m-2", "gsm"),
    ("ft/s", "feet per second", "ft s-1", "fps"), ("mph", "miles per hour", "mi hr-1", ""),
    ("m/s", "meters per second", "m s-1", ""), ("km/h", "kilometers per hour", "km hr-1", "kph kmh"),
    ("ft/s²", "feet per second squared", "ft s-2", ""), ("m/s²", "meters per second squared", "m s-2", ""),
    ("ft³/s", "cubic feet per second", "ft3 s-1", "cfs"), ("ft³/min", "cubic feet per minute", "ft3 min-1", "cfm"),
    ("gal/min", "gallons per minute", "gal min-1", "gpm"), ("gal/day", "gallons per day", "gal day-1", "gpd"),
    ("million gal/day", "million gallons per day", "", "mgd"),
    ("m³/s", "cubic meters per second", "m3 s-1", ""), ("L/s", "liters per second", "L s-1", "lps"),
]

UNITS = {}      # every name, in small letters except the symbol itself -> Unit
for _symbol, _spoken, _size, _dim, _names in SIMPLE:
    _unit = Unit(_symbol, _spoken, _size, _dim)
    for _name in [_symbol, _symbol.lower(), *_names.split()]:
        UNITS.setdefault(_name, _unit)
UNITS["'"], UNITS['"'] = UNITS["ft"], UNITS["in"]   # marks are feet and inches; after degrees the reader uses arcmin, arcsec
ATOMS = {u.symbol: u for u in UNITS.values()}
ATOMS.update({"'": UNITS["arcmin"], '"': UNITS["arcsec"]})


def from_parts(parts, symbol="", spoken=""):
    size, dim = 1.0, NONE
    for atom, power in parts.items():
        unit = ATOMS[atom]
        size *= unit.size ** power
        dim = tuple(a + b * power for a, b in zip(dim, unit.dim))
    return Unit(symbol, spoken, size, dim, parts)


for _symbol, _spoken, _made, _names in BUILT:
    _parts = {}
    for _piece in _made.split():
        _atom = _piece.rstrip("-1234")
        _parts[_atom] = int(_piece[len(_atom):] or 1)
    _unit = from_parts(_parts, _symbol, _spoken)
    if not _made:
        _unit = Unit(_symbol, _spoken, 1e6 * ATOMS["gal"].size / 86400, (3, 0, -1, 0, 0, 0))
        ATOMS[_symbol] = _unit
    for _name in [_symbol, *_names.split()]:
        UNITS[_name] = _unit

UNITS["°F"] = ATOMS["°F"] = Unit("°F", "degrees Fahrenheit", 5 / 9, TEMPERATURE, zero=273.15 - 32 * 5 / 9)
UNITS["°C"] = ATOMS["°C"] = Unit("°C", "degrees Celsius", 1.0, TEMPERATURE, zero=273.15)
UNITS["K"] = ATOMS["K"] = Unit("K", "kelvin", 1.0, TEMPERATURE)
for _name, _symbol in (("f", "°F"), ("fahrenheit", "°F"), ("degf", "°F"), ("c", "°C"), ("celsius", "°C"), ("centigrade", "°C"), ("degc", "°C"), ("kelvin", "K")):
    UNITS[_name] = UNITS[_symbol]

METRIC = {"mm", "cm", "m", "km", "ha", "L", "mL", "N", "kN", "MN", "kgf", "kg", "g", "tonne", "Pa", "kPa", "MPa", "GPa", "bar", "°C", "K"}

# For each kind of result: US units to show, then SI units to show.
SHOW = {
    LENGTH: ("ft in mi", "m mm km"), AREA: ("ft² in² yd² acre", "m² mm²"), VOLUME: ("ft³ yd³ gal in³", "m³ L mm³"),
    (4, 0, 0, 0, 0, 0): ("in⁴ ft⁴", "mm⁴"), MASS: ("lbm", "kg g tonne"), FORCE: ("lb kip ton oz", "kN N"),
    (0, 1, -2, 0, 0, 0): ("lb/ft kip/ft lb/in kip/in", "kN/m N/m"), (-1, 1, 0, 0, 0, 0): ("lb/ft", "kg/m"),
    STRESS: ("psi ksi psf ksf", "MPa kPa Pa"), (2, 1, -2, 0, 0, 0): ("lb·ft kip·ft kip·in lb·in", "kN·m N·m"),
    (-2, 1, -2, 0, 0, 0): ("lb/ft³ kip/ft³", "kN/m³"), (-3, 1, 0, 0, 0, 0): ("lb/ft³", "kg/m³"),
    (-2, 1, 0, 0, 0, 0): ("oz/yd² psf", "g/m² kg/m²"), TIME: ("hr min s day", ""), (1, 0, -1, 0, 0, 0): ("ft/s mph", "m/s km/h"),
    ACCELERATION: ("ft/s²", "m/s²"), (3, 0, -1, 0, 0, 0): ("ft³/s gal/min gal/day", "L/s m³/s"), ANGLE: ("° rad", ""),
}


def shift(dim, by, times=1):
    return tuple(a + b * times for a, b in zip(dim, by))


def bridge(value, dim, wanted):
    """The value in the wanted dimension, trading weight for mass at standard gravity. None if they differ otherwise."""
    if dim == wanted:
        return value
    if dim[1] and dim == shift(wanted, ACCELERATION):          # a speed and a time also differ by an acceleration
        return value / GRAVITY
    if dim[1] and wanted == shift(dim, ACCELERATION):
        return value * GRAVITY
    return None


def number(x, digits=6):
    """1234.5 -> 1,234.5. Keeps `digits` figures, and never drops whole ones."""
    if x == 0 or not math.isfinite(x):
        return "0" if x == 0 else str(x)
    size = math.floor(math.log10(abs(x)))
    if size < -5 or size > 14:
        mantissa, power = f"{x:.{digits - 1}e}".split("e")
        return f"{mantissa.rstrip('0').rstrip('.')}e{int(power)}"
    text = f"{x:,.{max(0, digits - 1 - size)}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def money(x):
    return f"{'-' if x < 0 else ''}${abs(x):,.2f}"


def feet_inches(meters):
    """(12'-6 1/2", True). False when it had to be rounded to the nearest 1/16 in."""
    inches = abs(meters) / 0.0254
    for bottom in (16, 32, 64):
        top = round(inches * bottom)
        if abs(inches * bottom - top) < 1e-6 * max(1, inches):
            break
    else:
        bottom, top = 16, round(inches * 16)
        return _feet_inches(top, bottom, meters < 0), False
    return _feet_inches(top, bottom, meters < 0), True


def _feet_inches(top, bottom, negative):
    whole, top = divmod(top, bottom)
    feet, inches = divmod(whole, 12)
    shrink = math.gcd(top, bottom)
    fraction = f"{top // shrink}/{bottom // shrink}" if top else ""
    inch_text = " ".join(filter(None, [str(inches) if inches or not fraction or feet else "", fraction])) + '"'
    return ("-" if negative and (feet or inches or top) else "") + (f"{feet:,}'-{inch_text}" if feet else inch_text)


_TOPS = {1: "one", 3: "three", 5: "five", 7: "seven", 9: "nine", 11: "eleven", 13: "thirteen", 15: "fifteen"}
_BOTTOMS = {"2": "half", "4": "quarter", "8": "eighth", "16": "sixteenth"}


def speak_feet_inches(text):
    """12'-6 1/2" -> 12 feet 6 and one half inches"""
    minus, text = ("minus ", text[1:]) if text.startswith("-") else ("", text)
    feet, _, inches = text.rpartition("'-")
    whole, _, fraction = inches.rstrip('"').rpartition(" ") if "/" in inches else (inches.rstrip('"'), "", "")
    if fraction:
        top, bottom = fraction.split("/")
        if int(top) in _TOPS and bottom in _BOTTOMS:
            fraction = f"{_TOPS[int(top)]} {_BOTTOMS[bottom]}{'s' if top != '1' else ''}"
    said = [f"{feet} {'foot' if feet == '1' else 'feet'}"] if feet else []
    if not (feet and whole == "0" and not fraction):
        said.append(" and ".join(filter(None, [whole if whole != "0" or not fraction else "", fraction]))
                    + (" inch" if whole == "1" and not fraction or not whole and fraction or whole == "0" and fraction else " inches"))
    return minus + " ".join(said)


def one(spoken):
    """'cubic feet' -> 'cubic foot', 'pounds per foot' -> 'pound per foot'"""
    first, per, rest = spoken.partition(" per ")
    words = first.split(" ")
    words[-1] = {"feet": "foot", "inches": "inch", "Fahrenheit": "Fahrenheit", "Celsius": "Celsius", "psi": "psi", "ksi": "ksi"}.get(words[-1], words[-1].rstrip("s"))
    return " ".join(words) + per + rest


def speak(value, unit):
    """Value (in SI) as words in this unit, to 4 figures."""
    text = number(value / unit.size, 4)
    return f"{text} {one(unit.spoken) if text == '1' else unit.spoken}"


def write(value, unit, digits=6):
    """Value (in SI) as text in this unit."""
    x = value / unit.size
    if unit.symbol.startswith("$"):
        return money(x) + unit.symbol[1:]
    symbol = "lb" if unit.symbol == "lbm" else unit.symbol
    return number(x, digits) + ("" if symbol in "°%" else " " if symbol[0] != "°" else "") + symbol
