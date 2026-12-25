# Engineer tools: eng, job, site

Three commands on plain Python (standard library only). Each starts, answers and exits.
Results are a first look for an engineer to check, never a code check.

## eng: the calculator

Type or say it the way you would write it. It shows how it read you, in US and SI units.

    eng 12'-6 1/2" + 3'-9 3/4"
    eng 150 psf x 12 ft x 20 ft in kips
    eng "#5 bar"                               also: 6 #5 bars, W12x26
    eng concrete 20 x 30 x 6 in, 10% waste     cubic yards and trucks
    eng wrap 24 in round column 12 ft high 2 plies     FRP area, geometry only
    eng dew point 75 F 60% surface 65 F

It refuses units that do not fit together, and any word it does not know (exit 2), instead of
guessing. Shape properties are computed from the plate sizes in FreeCAD's list, without fillets.

## job: one folder per job

    job new "Elm Street bridge"      folders for Drawings, Photos, Quotes, Calcs, Letters, and Notes.md
    job open elm                     any part of the name will do
    job note measured the crack      a line with the date and time
    job add plan.pdf IMG_1.jpg       copies in: photos by the day they were taken, "... quote ..." to Quotes
    job list | current | path

It copies and never moves, deletes or writes over a file. Jobs live in `~/Jobs`.

## site: one page about a site

    site "200 E Colfax Ave, Denver, CO" --job elm
    site 39.7393,-104.9848 --open

Flood zone (FEMA), ASCE 7-22 earthquake values, elevation and stream flow (USGS), rainfall and
State Plane coordinates (NOAA), soil (USDA), and the hours next week that suit FRP work (National
Weather Service). Each value shows its source and date, and a service that is down says "Not
available". Wind and snow are a link to the ASCE Hazard Tool.

- It sends the address or position to those agencies. `site --help` says so, and so does the page.
- The weather limits, risk category and site class are settings, shown on the page. Defaults for
  temperature, humidity and dew point are from Iowa DOT DS-23013. The product data sheet governs.
- Replies are kept in `~/.cache/hydro/site`: 30 days, but 1 hour for weather and stream flow.
- LibreOffice makes the PDF (about 1 s, 195 MB); Chromium (about 400 MB) is used if that fails.

## Files

`lib/engineer/`: `units` and `reader` (reading a question), `lookups` (bars, shapes, concrete, wrap, dew
point, slopes), `calc` (the eng command), `jobs`, `site`, and `page` (the site check's HTML and PDF).

## Tests

    python3 -m unittest discover -s tests

About 10 seconds, no internet. Units are checked against their definitions, `job` runs in a temporary
home, and `site` reads replies saved from the real services for a state capitol (`tests/replies`).
