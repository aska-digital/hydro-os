"""The site check as one Letter page: a web page that stands alone, and a PDF made from it."""
import html
import os
import shutil
import subprocess
import tempfile

from .site import limits, clock, today

# Tables and plain styles only: LibreOffice makes the PDF, and it reads little else.
# A paragraph margin of 0 would make it use its own wide one, so that is half a point.
STYLE = """
@page { size: 8.5in 11in; margin: 0.5in }
body { font-family: "Liberation Sans", Arial, sans-serif; font-size: 8.5pt; color: #1c2024; background: #ffffff; margin: 0 }
h1 { font-size: 15pt; margin: 0 0 2pt 0 }
p { margin: 0 0 0.5pt 0 }
table { width: 100%; border-collapse: collapse; margin: 0 0 4pt 0 }
table.bar { margin: 0 }
td { text-align: left; vertical-align: top; padding: 1.5pt 4pt; border-bottom: 0.5pt solid #d5dade }
a { color: #1f5a8a; text-decoration: none }
.small { font-size: 7pt; color: #56606a }
.good { color: #1d6b3a; font-weight: bold }
.gone { color: #8a4b12 }
@media screen { body { max-width: 7.5in; margin: 0.3in auto } }
"""


def esc(text):
    return html.escape(str(text))


def link(url, text):
    return f'<a href="{esc(url)}">{esc(text)}</a>'


def table(widths, rows):
    """Fixed columns, in percent of 720 px (7.5 in). LibreOffice needs the old attributes, sizes in px, and no joined cells."""
    columns = "".join(f'<col width="{w * 7.2:.0f}">' for w in widths)
    lines = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<table width="720" border="0" cellspacing="0" cellpadding="2"><colgroup>{columns}</colgroup>{lines}</table>'


def bar(section):
    """The line over a section: its name at the left, who says so, when, and what to know about it at the right."""
    about = "; ".join(filter(None, (link(section["link"], section["source"]), esc(section["date"]), esc(section["note"]))))
    return (f'<table class="bar" width="720" border="0" cellspacing="0" cellpadding="2" bgcolor="#e8edf1"><colgroup><col width="144"><col width="576"></colgroup>'
            f'<tr><td bgcolor="#e8edf1"><b>{esc(section["title"])}</b></td><td bgcolor="#e8edf1"><span class="small">{about}</span></td></tr></table>')


def part(section):
    if section["problem"]:
        return bar(section) + table((20, 80), [("", f'<span class="gone">Not available: {esc(section["problem"])}.</span>')])
    rows = [(esc(label), *map(esc, value if isinstance(value, (tuple, list)) else (value,))) for label, value in section["rows"]]
    return bar(section) + table((20, 80) if len(rows[0]) == 2 else (20, 16, 16, 16, 16, 16), rows)


def weather(section, settings):
    if section["problem"]:
        return part(section)
    limit = limits(settings)
    names = ("Day", f"Good hours, {clock(limit['begin'])} to {clock(limit['end'])}", "Air °F", "Humidity %", "Least °F over dew point", "Rain chance %", "Night low °F")
    rows = [[f"<b>{esc(n)}</b>" for n in names]]
    rows += [(esc(d["day"]), f'<span class="{"good" if d["hours"] else "gone"}">{esc(d["good"])}</span>', *(esc(d[k]) for k in ("air", "humidity", "gap", "rain", "night"))) for d in section["rows"]]
    celsius = [f"{(limit[k] - 32) / 1.8:.0f}" for k in ("low", "high")]
    used = (f"Limits used: air {limit['low']:g} to {limit['high']:g} °F ({' to '.join(celsius)} °C), humidity below {limit['humidity']:g}%, more than {limit['dew']:g} °F ({limit['dew'] / 1.8:.1f} °C) above the dew point, rain chance up to {limit['rain']:g}%. "
            "45 to 95 °F, 90% and 5 °F are typical state DOT values, from Iowa DOT DS-23013 (2023); the rain limit is ours. Check the product data sheet and the project specification: they govern. "
            "The forecast is for the air. Concrete can be colder, so measure its surface on site, and it must be dry.")
    return bar(section) + table((11, 38, 10, 10, 13, 9, 9), rows) + f'<p class="small">{esc(used)}</p>'


def build(site):
    where = site["address"] or f"{site['lat']:.5f}, {site['lon']:.5f}"
    point = f"{site['lat']:.5f}, {site['lon']:.5f}"
    found = "Position worked out by the Census Bureau from the street numbers, so it can be off by a building or more." if site["address"] else "Position as typed."
    sections = {s["title"]: s for s in site["sections"]}
    map_link = link(f"https://www.openstreetmap.org/?mlat={site['lat']:.5f}&mlon={site['lon']:.5f}#map=18/{site['lat']:.5f}/{site['lon']:.5f}", "See it on a map")
    wind = {"title": "Wind and snow", "source": "ASCE Hazard Tool", "link": "https://ascehazardtool.org/", "date": "", "problem": "", "note": "",
            "rows": [("Look up by hand", f"ascehazardtool.org gives the official wind and snow loads, free. Type {point} there.")]}
    body = "".join(part(sections[t]) for t in ("Flood", "Earthquake")) + part(wind) + "".join(part(sections[t]) for t in ("Rain", "Soil", "Elevation", "Coordinates", "Stream"))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Site check: {esc(where)}</title><meta name="viewport" content="width=device-width"><style>{STYLE}</style></head>
<body>
<h1>Site check: {esc(where)}</h1>
<p>{f"Job: {esc(site['job'])}. " if site["job"] else ""}Latitude, longitude {point}. {map_link}. Made {today()}. <span class="small">{esc(found)}</span></p>
<p><b>A first look from public data, for an engineer to check.</b> It is not a code check, a survey or a geotechnical report.</p>
{body}{weather(sections["FRP weather"], site["settings"])}
<p class="small">To make this page, the {"address and " if site["address"] else ""}position
{"were" if site["address"] else "was"} sent to {"the Census Bureau, " if site["address"] else ""}FEMA, USGS, NOAA (with the National Weather Service) and USDA.</p>
</body></html>
"""


def write(folder, name, site):
    """Save the web page under a name that is free, and return its path."""
    os.makedirs(folder, exist_ok=True)
    number, stem = 1, os.path.join(folder, name)
    while os.path.exists(stem + ".html") or os.path.exists(stem + ".pdf"):
        number += 1
        stem = os.path.join(folder, f"{name} ({number})")
    with open(stem + ".html", "x", encoding="utf-8") as f:
        f.write(build(site))
    return stem + ".html"


def to_pdf(page):
    """The PDF beside the web page, or None. LibreOffice first: half the memory of Chromium."""
    target = page[:-5] + ".pdf"
    work = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"), "hydro")
    os.makedirs(work, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work, prefix="pdf-") as private:
        shutil.copyfile(page, os.path.join(private, "page.html"))
        made = os.path.join(private, "page.pdf")
        for command in (["soffice", f"-env:UserInstallation=file://{private}/office", "--headless", "--convert-to", "pdf:writer_web_pdf_Export", "--outdir", private, f"{private}/page.html"],
                        ["chromium", "--headless=new", "--disable-gpu", f"--user-data-dir={private}/chromium", "--no-pdf-header-footer", f"--print-to-pdf={made}", f"file://{private}/page.html"]):
            try:
                subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, env={**os.environ, "TMPDIR": private})
            except (OSError, subprocess.TimeoutExpired):
                continue
            if os.path.isfile(made) and os.path.getsize(made):
                shutil.copyfile(made, target)
                return target
    return None
