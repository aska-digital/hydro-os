"""eng: every unit against its definition, every lookup against a known answer, and what must be refused."""
import json
import math
import os
import random
import subprocess
import sys
import unittest

PART = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PART, "lib"))
from engineer import lookups  # noqa: E402
from engineer.calc import answer  # noqa: E402
from engineer.reader import Refused, Unclear, evaluate, split_target, tokens  # noqa: E402
from engineer.units import bridge, feet_inches, number, speak_feet_inches  # noqa: E402

ENG = os.path.join(PART, "bin", "eng")
FREECAD = os.path.exists(lookups.SHAPE_FILE)

# from, to, size. Exact by definition, or the ten figure value in NIST SP 811.
DEFINITIONS = """
in mm 25.4 | ft m 0.3048 | yd m 0.9144 | mile m 1609.344 | mile ft 5280 | mil mm 0.0254 | usft m 0.3048006096012192 | m cm 100 | km m 1000 | ft in 12 | yd ft 3
acre ft^2 43560 | acre m^2 4046.8564224 | hectare m^2 10000 | hectare acre 2.471053814671653 | sf m^2 0.09290304 | sq in mm^2 645.16 | sy sf 9
gal in^3 231 | gal liter 3.785411784 | qt gal 0.25 | pt gal 0.125 | floz ml 29.5735295625 | cf liter 28.316846592 | cy m^3 0.764554857984 | cy cf 27 | cf gal 7.480519480519481
acre-ft m^3 1233.48183754752 | acre-ft gal 325851.4285714286 | m^3 liter 1000 | in^4 mm^4 416231.4256
lb N 4.4482216152605 | kip kN 4.4482216152605 | kip lb 1000 | ton lb 2000 | lb oz 16 | MN kN 1000 | kgf N 9.80665 | kip tonne 0.45359237
lb kg 0.45359237 | oz g 28.349523125 | tonne kg 1000 | tonne lb 2204.62262184878 | slug kg 14.593902937206364 | lbm lb 1 | kg N 9.80665
psi kPa 6.894757293168361 | ksi MPa 6.894757293168361 | ksi psi 1000 | psf Pa 47.88025898033584 | ksf psi 6.944444444444445 | psi psf 144 | GPa MPa 1000 | MPa N/mm^2 1
bar kPa 100 | atm kPa 101.325 | atm psi 14.695948775513449 | kg/cm^2 psi 14.223343307119563
plf N/m 14.593902937206364 | klf kN/m 14.593902937206364 | plf kg/m 1.4881639435695537 | lb/in plf 12 | kip/in klf 12
lb-ft N-m 1.3558179483314004 | kip-ft kN-m 1.3558179483314004 | kip-ft kip-in 12 | in-lb N-m 0.1129848290276167 | foot pounds lb-in 12
pcf kg/m^3 16.018463373960142 | pcf kN/m^3 0.1570874638462462 | kcf pcf 1000 | pci pcf 1728 | g/cm^3 pcf 62.42796057614461
osy gsm 33.9057474748823 | psf kg/m^2 4.882427636383051
mph ft/s 1.4666666666666666 | mph m/s 0.44704 | mph km/h 1.609344 | ft/s^2 m/s^2 0.3048
cfs gpm 448.8311688311688 | cfs liter/s 28.316846592 | mgd cfs 1.5472286522633745 | mgd gpm 694.4444444444445 | gpm gpd 1440 | cfm cfs 0.016666666666666666
min s 60 | hr min 60 | day hr 24 | week day 7 | rad deg 57.29577951308232
"""

# what is typed, and the first line that comes back
CASES = [line.split(" => ") for line in """
12'-6 1/2" + 3'-9 3/4" => 16'-4 1/4"
12' 6 1/2" + 3' 9 3/4" => 16'-4 1/4"
12’-6½” + 3′ 9¾″ => 16'-4 1/4"
12 ft 6 1/2 in + 3 ft 9 3/4 in => 16'-4 1/4"
12 ft. 6 in. + 1 ft. => 13'-6"
12'-6-1/2" + 0" => 12'-6 1/2"
25'-0" - 12'-6 1/2" => 12'-5 1/2"
12' - 6' => 6'-0"
12' minus 6" => 11'-6"
10' - 18" => 8'-6"
9' - 37" => 5'-11"
10'-18" => 8'-6"
10.5' - 6" => 10'-0"
12 ft - 3 ft 6 in => 8'-6"
5 ft - 3 in => 4'-9"
-12'-6" + 1' => -11'-6"
5' 3/4" * 2 => 10'-1 1/2"
3/8 in + 1/4 in => 5/8"
1/64 in * 3 => 3/64"
12' 6" x 3 => 37'-6"
3 x 12'-6" => 37'-6"
12' 6 1/2" / 2 => 6'-3 1/4"
100 ft / 3 => 33'-4"
10 ft / 7 => 1.42857 ft
10 ft / 2 ft => 5
20 ft x 30 ft => 600 ft²
20'x30' => 600 ft²
20ftx30ft => 600 ft²
12x24 in => 288 in²
12 x 24 in => 288 in²
12 by 24 inches => 288 in²
20 ft by 30 => 600 ft²
3 1/2 x 5 1/2 in => 19.25 in²
12' 6" x 3' 4" => 41.6667 ft²
12 ft 6.5 in => 12.5417 ft = 150.5 in = 3.8227 m
12'-6 => 12.5 ft = 150 in = 3.81 m
twelve foot six => 12.5 ft = 150 in = 3.81 m
3/8 => 0.375
3/8 in => 0.375 in = 9.525 mm
5,000 psi => 5 ksi = 720 ksf = 34.4738 MPa
five thousand psi => 5 ksi = 720 ksf = 34.4738 MPa
5000 psi in MPa => 34.4738 MPa
convert 5000 psi to mpa => 34.4738 MPa
convert 3 kips to kN => 13.3447 kN
what is 24 feet 6 inches in meters => 7.4676 m
24 feet 6 in in m => 7.4676 m
3/8 in mm => 9.525 mm
100 in ft => 8.33333 ft
25.4 mm in in => 1 in
3.81 m in feet and inches => 12'-6"
3.8 m in ft-in => 12'-5 5/8"
10 k-in in k-ft => 0.833333 kip·ft
100 lb per sq ft in kPa => 4.78803 kPa
18 oz/yd^2 in gsm => 610.303 g/m²
150 pcf in kg/m3 => 2,402.77 kg/m³
2 hr 15 min in minutes => 135 min
5 K in kN => 22.2411 kN
300 K in F => 80.33°F
75F in C => 23.889°C
75°F to °C => 23.889°C
75 degrees in celsius => 23.889°C
-40 F in C => -40°C
100 C in F => 212°F
75F - 65F => 10°F change
75F + 5F => 80°F
10 F change in C => 5.5556°C change
6.5e-6 /F * 100 ft * 50 F => 0.39 in
how many inches in 5 feet => 60 in
how many feet in a mile => 5,280 ft
how many ounces in a pound => 16 oz
how many sq in in 5 sq ft => 720 in²
how many cubic yards in a 20x30 by 6 inch slab => 11.11 yd³
what is 15% of 72,000 => 10,800
15% of $72,000 => $10,800.00
$12.50/sqft * 4,800 sqft => $60,000.00
$60,000 / 4,800 sqft => $12.50/ft²
$72k * 15% => $10,800.00
72,000 + 15% => 82,800
100 - 10% => 90
30 is what percent of 72 => 41.6667%
what percent of 72 is 30 => 41.6667%
30 as a percent of 72 => 41.6667%
10% + 5% => 15%
half of 25 ft => 12'-6"
3/4 of 20 ft => 15'-0"
three eighths of an inch in mm => 9.525 mm
half an inch in mm => 12.7 mm
an inch and a half in mm => 38.1 mm
a foot and a half in inches => 18 in
six and three quarter inches => 6.75 in = 171.45 mm
twelve foot six and a half in meters => 3.8227 m
two point five kips per foot times twenty feet => 50 kip
fifty five hundred psi in MPa => 37.9212 MPa
one hundred and fifty pcf in kg/m3 => 2,402.77 kg/m³
thirty-six ksi in MPa => 248.211 MPa
twenty-four feet plus three feet six inches => 27'-6"
add 5 ft and 6 in to 3 ft => 8'-6"
add ten percent to 500 => 550
subtract 3 ft from 10 ft => 7'-0"
multiply 12 ft 6 in by 3 => 37'-6"
divide 100 ft by 3 => 33'-4"
sqrt(3^2+4^2) => 5
square root of 144 => 12
√(16 ft²) => 4'-0"
7.5√5000 => 530.3300859
2(3+4) => 14
2^10 => 1,024
2**3 => 8
-3^2 => -9
(-3)^2 => 9
6-1/2 => 5.5
6-1/2 in => 6.5 in = 165.1 mm
1 1/2 + 2 1/4 => 3.75
0.1+0.2 => 0.3
1,234,567.89 * 1 => 1,234,567.89
sin(30) => 0.5
sin(pi/6) => 0.5
cos(60 deg) => 0.5
atan(1) => 45°
ln(exp(2)) => 2
log(1000) => 3
۵ + ۳ => 8
150 pcf * 20 ft * 30 ft * 6 in => 45,000 lb
2 klf * (30 ft)^2 / 8 => 225 kip·ft
5 * 2 klf * (30 ft)^4 / (384 * 29000 ksi * 510 in^4) => 2.4645 in
12 in * (24 in)^2 / 6 => 1,152 in³
12 in * (24 in)^3 / 12 => 13,824 in⁴
100 kip / (12 in * 12 in) => 0.694444 ksi
1000 lb/2 ft => 500 lb/ft
100 kips/4/12 in2 in ksi => 2.08333 ksi
36 k/4/12 in => 0.75 kip/in
2400 lb/2/16 in => 75 lb/in
120 kips / 6 / 2 in^2 in ksi => 10 ksi
2400 lb divided by 2 divided by 16 inches => 75 lb/in
10 kips * 3 / 8 in => 3.75 kip/in
2 * 3/8 in => 3/4"
12 ft / 1/2 in => 288
100 kips / 3/8 in => 266.667 kip/in
5 lb per 1/2 in => 10 lb/in
$500/20 ft => $25.00/ft
2 klf x 20 ft x 1.6 => 64 kip
1.6 x 2 klf x 20 ft => 64 kip
4 ksi x 12 in x 12 in x 0.85 => 489.6 kip
50 plf x 10 ft x 4 => 2,000 lb
100 kips / 12x12 in => 0.694444 ksi
100 kips divided by 12 by 12 inches => 0.694444 ksi
20 ft / 2 x 30 ft => 300 ft²
4,800 sqft * $12.50/sqft => $60,000.00
100 kN / (2 m * 3 m) => 16.6667 kPa
500 gal / 10 min => 50 gal/min
0.04 in * 2 * 60 ksi => 4.8 kip/in
1 in * 1 acre in gallons => 27,154.3 gal
60 ksi * 1.86 in^2 * 20 in in kip-ft => 186 kip·ft
how many square feet in a 12 by 14 foot room => 168 ft²
1000 sf / 160 sf/gal => 6.25 gal
1.5 in/hr * 10 acre * 0.8 in cfs => 12.1 ft³/s
62.4 pcf * 10 ft in psi => 4.33333 psi
sqrt(40 kips / 3 ksf) in ft => 3.65148 ft
2 in^3 => 0.00865801 gal = 32,774.1 mm³
0.02 ft/ft slope => 2% = 1.146°
6 in in 20 ft slope => 2.5% = 1.432°
2% grade over 150 ft => 3'-0"
100 psf over 20 by 30 feet => 60,000 lb
50 psi over 144 in^2 => 7,200 lb
100 kips over 12 by 12 in => 0.694444 ksi
1/4 in per ft x 40 ft => 10"
40 ft x 1/4 in/ft => 10"
0.02 ft/ft x 150 ft => 3'-0"
1/4" per ft over 40 ft => 10"
3:1 slope => 33.33% = 18.43°
three to one slope => 33.33% = 18.43°
2 to 1 slope => 50% = 26.57°
two to one slope in degrees => 26.5651°
1 1/2 to 1 slope => 66.67% = 33.69°
3 ft to 1 ft slope => 33.33% = 18.43°
1 on 3 slope => 33.33% = 18.43°
2% of 150 ft => 3'-0"
2% slope => 2% = 1.146°
4:12 pitch => 33.33% = 18.43°
2H:1V slope => 50% = 26.57°
1H:2V slope => 200% = 63.43°
slope of 3 ft in 150 ft => 2% = 1.146°
4:12 in degrees => 18.4349°
1/4 inch per foot in percent => 2.08333%
45 degrees in percent => 100%
area of 24 inch diameter => 452.389 in²
area of a 12 inch radius circle => 452.389 in²
area of 24 inch diameter in square feet => 3.14159 ft²
area of a 10 ft square => 100 ft²
perimeter of 12 in x 18 in => 5'-0"
circumference of 24 inch diameter => 6.28319 ft
volume of 4 ft diameter x 10 ft => 125.664 ft³
volume of 2 ft x 3 ft x 4 ft => 24 ft³
volume of a 10 ft tall 4 ft round tank in gallons => 940.03 gal
volume of a 10 ft deep 3 ft round shaft in yards => 2.61799 yd³
volume of a 10 ft tall 4 ft wide round tank => 125.664 ft³
20x30 by 6 inch slab in yards => 11.11 yd³
concrete 20ft x 30ft x 6in => 11.11 yd³
concrete 20ft x 30ft x 6in waste 10% => 12.22 yd³ with 10% waste
concrete 27 ft x 10 ft x 1 ft in cubic feet => 270 ft³
how much concrete for a 20x30x6in slab with 10% waste => 12.22 yd³ with 10% waste
what volume of concrete is in a 10 by 10 by 1 slab => 3.704 yd³
how many yards of concrete for a 24 inch diameter pier 10 ft deep => 1.164 yd³
concrete for a 4 inch slab 20 by 30 feet => 7.407 yd³
6 inch slab 20 by 30 feet in yards => 11.11 yd³
concrete for a 4 inch thick slab 20 by 30 => 7.407 yd³
concrete 6" 20x30 => 11.11 yd³
concrete 20' x 30' x 6 => 11.11 yd³
concrete 20 x 30 ft x 6 in => 11.11 yd³
concrete slab length 20 width 30 thickness 6 in => 11.11 yd³
concrete wall 40 long 10 high 8 thick => 9.877 yd³
concrete wall 40 ft long 10 ft high 8 in thick => 9.877 yd³
concrete 12 x 12 in column 10 ft tall => 0.3704 yd³
concrete 12 ft deep 24 in round pier => 1.396 yd³
concrete 10 ft x 24 in round pier => 1.164 yd³
wrap 12 ft tall 24 in round column 2 plies => 150.8 ft² of fabric
wrap 12 in x 12 in x 10 ft tall 2 plies 6 in lap => 90 ft² of fabric
wrap column 11.5in x 11.5in h=24ft plies=2 => 184 ft² of fabric
wrap 12 in x 12 in column 10 ft tall 2 plies 6 in lap => 90 ft² of fabric
wrap 24" dia x 12' 2 plies => 150.8 ft² of fabric
wrap column 24in dia h=10ft plies=2 lap=6in => 135.7 ft² of fabric
bar 5 => #5: 0.625 in diameter, 0.31 in², 1.043 lb/ft
#5 bars => #5: 0.625 in diameter, 0.31 in², 1.043 lb/ft
number 9 bar => #9: 1.128 in diameter, 1.00 in², 3.4 lb/ft
6 #5 bars => 1.86 in²
#5 @ 12 => 0.31 in²/ft
#4 at 8 inches => 0.3 in²/ft
#5 x 20 ft => 20.86 lb
weight of #8 bar => 2.67 lb/ft
dewpoint 75F 60% => 60.2°F
dew point at 85 F and 70 percent humidity => 74.1°F
dewpoint 75F 60% surface 65F => 60.2°F
""".strip().splitlines()]

# right in form, but with no right answer: refused with a reason
REFUSED = """
5 ft + 3 psi | 12 ft + 6 | 10-15 ft | 5 ft in psi | 5000 in psi | 1/0 | 1 kip/0 ft | sqrt(-4) | sqrt(5000 psi) | tan(90) | 10^400 | 9**9**9**9 ft | sin(5 ft) | 2^(3 ft) | #12 | #2 | area of 12 x 18
20x30x6 in | concrete 12x12x10ft | concrete 1ft x 1ft x 1ft waste 500% | wrap column 12in x 12in h=10ft lap=100in | wrap column 12in x 12in h=10ft plies=1.5 | dewpoint 75F 0% | dewpoint 75F 140%
dewpoint 200F 50% | shape HSS6x6 | 30 ft is what percent of 20 psi | asin(2)
100 kips/3/8 in | 100 psf x 20 ft x 1.6 | 100 psf x 20 x 30 ft | 500 lb / 2 ft x 3 ft | 100 kips / 12 in x 12 in | 36 kips / 4 x 0.31 in2 | 10 ft/s + 5 s | 88 ft/s in seconds | 3 seconds in ft/s | 10 ft/s2 + 5
concrete 4 in x 20 x 30 ft | concrete 24 in x 12 in x 10 | concrete column 12 x 24 x 10 | concrete 24 round pier 10 ft deep | concrete beam 12 in wide 24 in deep 20 long | volume of a 6 in thick pad 20 by 30 ft
""".replace("\n", " | ").strip(" |").split(" | ")

# not sums: these go to Jarvis
UNCLEAR = """
open whatsapp | open the crm | open crm please | can you open whatsapp | open my email | jarvis open gmail | open google drive please | i shut down the project last week, summarise it
how do i log out of gmail | what is the reboot procedure for the pump | turn the sound off | no more sound | how loud is the volume | is the volume of concrete more than ten yards
increase the volume of the beam model | increase the volume of the beam model by ten percent | screen shot of the crack | is the display shelf more than 6 feet | make the screen lower
show me the english spec for this laminate | switch to the arabic translation of this quote | translate this language to urdu | type in english dear sam thank you
write to sam and say the sound barrier needs less fiber | sign out sheet for the site | close the gap in the drawing | what time is it in karachi | turn off the computer | battery | mute | unmute
volume 50 | set the volume to 30 | volume up | turn the volume up by 10 | open the riverside quote | take a screenshot | screenshot | lock | urdu | English | type in urdu | open freecad | open quote builder
open calculator | 12/25/2026 | 12/25/26 | 12-25-2026 | 2026-12-25 | 12.25.2026 | 3:30 | 3:30 pm | 3 pm | 555-1234 | 202-555-1234 | (202) 555-1234 | 202 555 1234 | 202.555.1234 | +1 202 555 1234
1-800-555-1234 | 2025551234 | 10.0.0.1 | 38.9, -77.03 | someone@example.com | https://example.com/3/4 | 100 main street | remind me in 10 minutes | ten minutes | 5 hours | december 25 | 50 | ten | 50 percent
$500 | 2x + 3 | 2x - 3 | x = 5 | 5 to 6 feet | 5 + | ((( | 3 + ) | 5,00 psi | 1.2.3 | 5 ft 14 | ft + psi | psi | in | the | how many bars are there | how many jobs in 5 | bar | wrap | dewpoint 75F | concrete
concrete 20 ft x 30 ft | area | area of the site | rm -rf / | __import__('os').system('ls') | lambda: 1 | کنکریٹ | پانچ فٹ | "'" | %%% | a | an | add a row to the quote
""".replace("\n", " | ").strip(" |").split(" | ")


def value(text, target):
    """The unrounded size of one unit in another."""
    given, unit, _ = split_target(tokens(f"1 {text} in {target}"))
    q = evaluate(given, [])
    return bridge(q.value, q.dim, unit.dim) / unit.size


class Units(unittest.TestCase):
    def test_every_unit_from_its_definition(self):
        for line in DEFINITIONS.strip().replace("\n", " | ").split(" | "):
            *names, size = line.split()
            half = {"sq in mm^2": ("sq in", "mm^2"), "foot pounds lb-in": ("foot pounds", "lb-in")}.get(" ".join(names)) or names
            with self.subTest(line):
                self.assertLess(abs(value(*half) / float(size) - 1), 1e-9)
                self.assertLess(abs(value(half[1], half[0]) * float(size) - 1), 1e-9)

    def test_temperature_fixed_points(self):
        for f, c in ((32, 0), (212, 100), (-40, -40), (98.6, 37), (-459.67, -273.15)):
            self.assertEqual(answer(f"{f} F in C").answer, f"{number(c, 5)}°C")
            self.assertEqual(answer(f"{c} C in F").answer, f"{number(f, 5)}°F")
        self.assertEqual(answer("0 C in kelvin").answer, "273.15 K")

    def test_feet_and_inches(self):
        for sixteenths in range(0, 16 * 12 * 3):
            meters = sixteenths / 16 * 0.0254
            text, exact = feet_inches(meters)
            self.assertTrue(exact)
            if sixteenths:
                self.assertEqual(round(evaluate(tokens(text), []).value / 0.0254 * 16, 6), sixteenths, text)
        self.assertEqual(feet_inches(0.1), ('3 15/16"', False))
        self.assertEqual(feet_inches(0.3047), ("1'-0\"", False))
        for text, said in (("12'-6 1/2\"", "12 feet 6 and one half inches"), ("1'-0\"", "1 foot"), ('5/8"', "five eighths inch"), ("1'-0 1/4\"", "1 foot one quarter inch"), ('1"', "1 inch")):
            self.assertEqual(speak_feet_inches(text), said)

    def test_numbers(self):
        for x, text in ((0, "0"), (1234.5, "1,234.5"), (1234567.891, "1,234,568"), (0.000123456789, "0.000123457"), (1e-9, "1e-9"), (5000, "5,000"), (100, "100"), (1.5e20, "1.5e20")):
            self.assertEqual(number(x), text)


class Reading(unittest.TestCase):
    def test_answers(self):
        for text, expected in CASES:
            with self.subTest(text):
                self.assertEqual(answer(text).answer, expected)

    def test_refused(self):
        for text in REFUSED:
            with self.subTest(text), self.assertRaises(Refused):
                answer(text)

    def test_not_sums(self):
        for text in UNCLEAR:
            with self.subTest(text), self.assertRaises(Unclear):
                answer(text)

    def test_says_how_it_read_an_unclear_one(self):
        for text, words in (("12x24 in", "Read 12 as 12 in"), ("12' - 6\"", "Read the - after feet"), ("5 ft - 3 in", "Read the - as minus"), ("6-1/2", "as 6 minus 1/2"), ("12' 6\" x 3", "as a count"),
                            ("75F + 5F", "as a change"), ("sin(30)", "as degrees"), ("5 K in kN", "as kips"), ("2 tons in lb", "short ton"), ("72,000 + 15%", "15% of 72,000"),
                            ("concrete 10x10x1", "If the 1 is inches"), ("20x30 by 6 inch slab", "20 and 30 as feet"), ("2:1 slope", "2 horizontal to 1 vertical"), ("-3^2", "−(3²)"),
                            ("twelve foot six", "as inches"), ("1/2(3+4)", "from left to right"), ("5 bar", "pressure"), ("area of a 24 inch circle", "as the diameter"), ("3/8 in mm", "as inches"),
                            ("log(5)", "base 10"), ("3 to 1 slope", "3 horizontal to 1 vertical"), ("concrete 20' x 30' x 6", "If the 6 is feet, it is 133.3 yd³"), ("4 inch slab 20 by 30", "20 and 30 as feet"),
                            ("2 klf x 20 ft x 1.6", "1.6 as a plain number"), ("100 kips / 3/8 in", "3/8 as one number"), ("100 kips / 12 in x 12", "from left to right"), ("wrap column 12in x 12in h=10ft", "No lap"), ("concrete 1ft x 1ft x 1ft", "No waste"), ("75 degrees", "as an angle")):
            with self.subTest(text):
                self.assertIn(words, " ".join(answer(text).notes))

    def test_two_ways_to_read_it_are_both_given_and_both_work(self):
        for text, a, b in (("500 lb / 2 ft x 3 ft", "83.3333 psf", "750 lb"), ("36 kips / 4 x 0.31 in2", "29.0323 ksi", "2.79 kip·in²")):
            with self.assertRaises(Refused) as caught:
                answer(text)
            offered = str(caught.exception).split("Type ")[1].rstrip(".").split(", or ")
            self.assertEqual([answer(way).answer for way in offered], [a, b])

    def test_a_load_never_turns_into_another_quantity(self):
        """With x a bare number may be left as a factor or asked about, but it never gets a unit beside a load."""
        random.seed(3)
        for _ in range(400):
            parts = [random.choice(("100 psf", "2 klf", "4 ksi", "10 kips", "150 pcf", "$12/sf", "1/4 in/ft"))] + random.choices(("20 ft", "12 in"), k=random.randint(1, 3)) + random.choices(("1.6", "30"), k=random.randint(1, 2))
            random.shuffle(parts)
            try:
                found = evaluate(tokens(" x ".join(parts)), [])
            except Refused:
                continue
            plain = evaluate(tokens(" * ".join(parts)), [])
            self.assertEqual(found.dim, plain.dim, parts)
            self.assertAlmostEqual(found.value / plain.value, 1, places=9, msg=parts)

    def test_slab_sizes_in_any_order(self):
        for text in ("4 in thick, 20 ft wide, 30 ft long", "30 ft long 20 ft wide 4 in thick", "20 ft x 30 ft x 4 in", "4 in x 20 ft x 30 ft", "20 x 30 ft x 4 in", "20 ft by 30 slab 4 inches deep", "4 inch slab 20 ft x 30",
                     "thickness 4 in 20 x 30", "20 ft length x 30 ft width x 4 in thickness", "20 by 30 thickness 4", "20 x 30 4 thick"):
            self.assertEqual(answer("concrete " + text).answer, "7.407 yd³", text)

    def test_asks_for_the_shape_of_a_column(self):
        with self.assertRaisesRegex(Unclear, "24 in column round or square"):
            answer("wrap 24 in column 12 ft high 2 layers")

    def test_plain_sums_agree_with_python(self):
        random.seed(5)
        for _ in range(400):
            text = str(random.randint(1, 99))
            for _ in range(random.randint(1, 5)):
                text += f" {random.choice('+-*/')} " + random.choice([str(random.randint(1, 99)), f"({random.randint(1, 9)} - {random.uniform(10, 99):.2f})", f"{random.randint(2, 9)}^2"])
            right = eval(text.replace("^", "**"))       # our own text, made above
            self.assertAlmostEqual(evaluate(tokens(text), []).value / (right or 1), 1 if right else 0, places=9, msg=text)

    def test_nothing_crashes(self):
        random.seed(7)
        pieces = "12 6 1/2 3.5 0 ' \" - + * / ^ ( ) x by of in to ft inches psi kips lb k F C % $ # @ : = , . and a half sqrt sin pi slope grade concrete slab wrap plies lap h bar dew point " \
                 "area diameter volume waste truck deep tall thick wide long round over W8x31 per square cubic degrees how many five hundred add from is what percent اردو surface".split()
        for _ in range(6000):
            text = " ".join(random.choice(pieces) for _ in range(random.randint(1, 8)))
            try:
                answer(text)
            except (Unclear, Refused, OverflowError):
                pass
            except Exception as error:
                self.fail(f"{text!r}: {error!r}")
        for deep in ("(" * 390, "-" * 390, "2^" * 190 + "2", "sqrt " * 70):
            with self.assertRaises((Unclear, Refused, OverflowError, RecursionError)):
                answer(deep)


class Lookups(unittest.TestCase):
    def test_bars_hang_together(self):
        for size, (diameter, area, weight) in lookups.BARS.items():
            self.assertLess(abs(math.pi / 4 * diameter ** 2 / area - 1), 0.02, size)       # nominal area comes from the diameter
            self.assertLess(abs(area_weight := math.pi / 4 * diameter ** 2 * 3.4 / weight - 1), 0.002, (size, area_weight))      # steel: 3.4 lb/ft for 1 in2
            if size <= 8:
                self.assertEqual(diameter, size / 8)
        self.assertEqual(sorted(lookups.BARS), [3, 4, 5, 6, 7, 8, 9, 10, 11, 14, 18])

    @unittest.skipUnless(FREECAD, "FreeCAD is not installed")
    def test_every_shape_weighs_what_its_name_says(self):
        shapes = lookups.shape_list(lookups.SHAPE_FILE)
        self.assertGreater(len(shapes), 100)
        for name, (width, depth, web, flange) in shapes.items():
            area = 2 * width * flange + (depth - 2 * flange) * web
            self.assertLess(abs(area * 490 / 144 / float(name.split("X")[1]) - 1), 0.03, name)

    def test_shape_by_hand(self):
        rows = os.path.join(os.path.dirname(__file__), "shape.csv")       # 10 in deep, 6 in flanges 1 in thick, 1/2 in web
        result = answer("W10x54", rows)
        self.assertEqual(result.answer, "W10x54: 54 lb/ft, 10 in deep, 16 in²")
        text = " ".join(result.lines)
        for part in ("Ix 265 in⁴", "Sx 53.1 in³", "Zx 62 in³", "Iy 36.1 in⁴", "Sy 12 in³", "Zy 18.5 in³"):
            self.assertIn(part, text)
        self.assertIn("without fillets", result.notes[0])
        self.assertEqual(answer("W10x54 20 ft", rows).answer, "1,080 lb")
        self.assertEqual(answer("Ix of W10x54", rows).answer, "265 in⁴")
        for text in ("W10x55", "W99x1"):
            with self.assertRaises(Refused):
                answer(text, rows)
        with self.assertRaisesRegex(Refused, "FreeCAD"):
            answer("W10x54", "/nowhere/profiles.csv")

    def test_dew_point(self):
        for celsius, humidity, dew in ((20, 0.5, 9.3), (25, 0.6, 16.7), (30, 0.8, 26.2), (10, 1.0, 10.0), (0, 1.0, 0.0)):       # psychrometric tables, to 0.1 °C
            self.assertAlmostEqual(lookups.dew_point_c(celsius, humidity), dew, delta=0.06)
        self.assertIn("4.8°F above", " ".join(answer("dewpoint 75F 60% surface 65F").lines))
        self.assertIn("water will form", " ".join(answer("dewpoint surface 50F air 75F 60%").lines))

    def test_trucks(self):
        for text, trucks in (("concrete 27ft x 10ft x 1ft", "1 truck "), ("concrete 27ft x 10ft x 1.01ft", "2 trucks "), ("concrete 27ft x 10ft x 1ft truck=8", "2 trucks "), ("concrete 27ft x 10ft x 1ft waste 1%", "2 trucks ")):
            self.assertIn(trucks, " ".join(answer(text).lines), text)


class Command(unittest.TestCase):
    def run_eng(self, *argv):
        return subprocess.run([ENG, *argv], capture_output=True, text=True, timeout=20)

    def test_output(self):
        result = self.run_eng("5000 psi", "in", "MPa")
        self.assertEqual((result.returncode, result.stdout.splitlines()[0]), (0, "34.4738 MPa"))
        result = self.run_eng("--json", " -5 + 2")
        self.assertEqual(json.loads(result.stdout)["answer"], "-3")
        reply = json.loads(self.run_eng("concrete 10x10x1", "--json").stdout)
        self.assertEqual(sorted(reply), ["answer", "lines", "note", "say"])
        self.assertEqual(reply["say"], "That is 3.7 cubic yards of concrete. I read 10, 10 and 1 as feet.")

    def test_exit_codes(self):
        for argv, code in ((["--help"], 0), ([], 2), (["open", "calculator"], 2), (["5 ft + 3 psi"], 1), (["10^400"], 1), (["(" * 300], 2), ([""], 2)):
            result = self.run_eng(*argv)
            self.assertEqual(result.returncode, code, argv)
            if code and argv:
                self.assertEqual((len(result.stderr.strip().splitlines()), result.stdout), (1, ""), argv)

    def test_speech_and_answer_agree(self):
        for text, _ in CASES:
            result = answer(text)
            first = next((w for w in result.answer.replace("$", "").replace("(", " ").split() if w[0].isdigit()), None)
            if first and first.replace(",", "").replace(".", "").isdigit() and ":" not in result.answer:
                spoken = number(float(first.replace(",", "")), 4)
                self.assertTrue(spoken in result.say or number(float(first.replace(",", "")), 3) in result.say, (text, result.answer, result.say))


if __name__ == "__main__":
    unittest.main()
