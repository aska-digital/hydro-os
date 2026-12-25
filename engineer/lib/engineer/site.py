"""site: one page of public data about a building site, from free US government services."""
import datetime
import gzip
import hashlib
import http.client
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from . import jobs
from .jobs import Problem

HELP = """site: one page of public data about a site in the United States

  site "200 E Colfax Ave, Denver, CO"          an address, or
  site 39.7393,-104.9848                       latitude, then longitude
  site ADDRESS --job NAME                      put the page in that job's Calcs folder
  site ADDRESS --open                          show it when it is ready

The page has the flood zone, earthquake values, rainfall, soil, elevation, State Plane
coordinates, a nearby stream gauge, and the hours next week that suit installing FRP.
It prints where the PDF and the web page are. --json gives every value.

It sends the address or the coordinates to these agencies, and nothing else: US Census
Bureau, FEMA, USGS, NOAA (with the National Weather Service) and USDA.

  --risk II           risk category for the earthquake values: I, II, III or IV
  --soil Default      site class: A B BC C CD D DE E or Default (not known)
  --air 45-95         air temperature for FRP work, in °F
  --humidity 90       humidity must be below this, in percent
  --dew 5             the surface must be more than this above the dew point, in °F
  --rain 30           highest chance of rain, in percent
  --hours 7-18        working hours
  --fresh             ask again instead of using replies saved earlier
Your own usual settings can go in ~/.config/hydro/site.json, such as {"soil": "D", "dew": 5}.
Without --job, pages go to ~/Documents/Site checks. Replies are kept in ~/.cache/hydro/site.
Exit: 0 done, 1 could not (it says why), 2 address or setting not understood."""

SETTINGS = {"risk": "II", "soil": "Default", "air": "45-95", "humidity": "90", "dew": "5", "rain": "30", "hours": "7-18"}
AGENT = "hydro-site/1.0 (site data page for engineers)"
DAY = 86400
UNREADABLE = (OSError, ValueError, LookupError, TypeError, AttributeError)
WAIT = 40           # seconds for all the services together. Most need 5, elevation has taken 14.
LONGER = {"FRP weather": 55}            # two requests, one after the other. On a slow connection they took 45 s. Jarvis waits 120 for the whole run.
AGAIN = ". Run the site check again in a minute: the rest is saved, so it is quick"


class NoData(Exception):
    """The service answered, but has nothing for this place."""


class Site:
    """One place, its settings, and the replies kept for it."""

    def __init__(self, lat, lon, settings, fresh=False):
        self.lat, self.lon, self.settings, self.fresh = lat, lon, settings, fresh
        self.folder = os.path.join(cache_folder(), f"{lat:.5f},{lon:.5f}")

    def ask(self, name, url, read, data=None, keep=30 * DAY, decode=json.loads):
        """(what read finds in the reply, day it was read).

        A reply is kept only if read could use it. An older one is used if the service is down, unless it is weather."""
        path = os.path.join(self.folder, f"{name}-{hashlib.sha1((url + str(data)).encode()).hexdigest()[:8]}")
        kept = day = None
        try:
            written = os.stat(path).st_mtime
            with open(path, encoding="utf-8") as f:
                kept, day = read(decode(f.read())), time.strftime("%Y-%m-%d", time.localtime(written))
            if time.time() - written <= keep and not self.fresh:
                return kept, day
        except UNREADABLE:
            pass
        try:
            reply = fetch(url, data)
            found = read(decode(reply))
        except UNREADABLE:
            if kept is None or keep < DAY:
                raise
            return kept, day
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        with open(f"{path}.{threading.get_ident()}", "w", encoding="utf-8") as f:
            f.write(reply)
        os.replace(f.name, path)
        return found, today()


def cache_folder():
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"), "hydro", "site")


def today():
    return time.strftime("%Y-%m-%d")


def fetch(url, data=None):
    """One request. A busy service gets a second try."""
    request = urllib.request.Request(url, data.encode() if data else None, {"User-Agent": AGENT, "Accept": "application/geo+json, application/json, text/csv, */*", "Accept-Encoding": "gzip"})
    began = time.monotonic()
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(request, timeout=35) as reply:
                body = reply.read(8 << 20)
                return (gzip.decompress(body) if reply.headers["Content-Encoding"] == "gzip" else body).decode("utf-8", "replace")
        except (OSError, EOFError, zlib.error, http.client.HTTPException) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code < 500:
                raise
            if attempt == 2 or time.monotonic() - began > 20:
                raise error if isinstance(error, OSError) else OSError("the reply was cut short") from None
            time.sleep(1.5)


def feet_text(feet):
    return f"{feet:,.1f} ft ({feet * 0.3048:,.1f} m)"


def query(url, **values):
    return url + "?" + urllib.parse.urlencode(values)


# ---- Where is it

def coordinates(text):
    """(lat, lon) if that is what was typed: 39.7393,-104.9848 or 39.7393 N, 104.9848 W"""
    found = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*°?\s*([NS]?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*°?\s*([EW]?)\s*", text.replace("−", "-"), re.I)
    if not found:
        return None
    lat, lon = float(found[1]) * (-1 if found[2].upper() == "S" else 1), float(found[3]) * (-1 if found[4].upper() == "W" else 1)
    in_states = 13 <= lat <= 72 and (-180 <= lon <= -64 or 144 <= lon <= 146)
    if not in_states:
        raise Problem("That point does not look like it is in the United States. Type latitude, then longitude with its minus sign, such as 39.7393,-104.9848.", 2)
    return lat, lon


def tidy(address):
    """200 E COLFAX AVE, DENVER, CO, 80203 -> 200 E Colfax Ave, Denver, CO 80203"""
    *place, state, code = address.split(", ")
    words = [w if w in ("NE", "NW", "SE", "SW") else w.capitalize() for w in ", ".join(place).split(" ")]
    return f"{' '.join(words)}, {state} {code}"


def locate(text, fresh=False):
    """(lat, lon, address as the Census Bureau writes it)"""
    point = coordinates(text)
    if point:
        return *point, None
    if len(text) < 6 or not re.search(r"[A-Za-z]", text) or len(text) > 200:
        raise Problem("Please type a US address with its city and state, or latitude,longitude.", 2)
    url = query("https://geocoding.geo.census.gov/geocoder/locations/onelineaddress", address=text, benchmark="Public_AR_Current", format="json")
    finder = Site(0, 0, {}, fresh)
    finder.folder = os.path.join(cache_folder(), "addresses")
    try:
        places, _ = finder.ask("address", url, lambda r: {tidy(m["matchedAddress"]): (m["coordinates"]["y"], m["coordinates"]["x"]) for m in r["result"]["addressMatches"]})
    except urllib.error.HTTPError:
        raise Problem("The Census Bureau's address finder is not answering. Try latitude,longitude instead, such as 39.7393,-104.9848.") from None
    except OSError:
        raise Problem("I could not reach the address finder. Please check the internet connection.") from None
    except UNREADABLE:
        raise Problem("The address finder sent something I cannot read. Try latitude,longitude instead, such as 39.7393,-104.9848.") from None
    if not places:
        raise Problem("The Census Bureau does not know that address. Check the street, city and state, or use latitude,longitude from a map.")
    if len(places) > 1:
        raise Problem(f"That could be any of these, so please type one in full: {'; '.join(list(places)[:6])}.", 2)
    address, (lat, lon) = places.popitem()
    return lat, lon, address


# ---- What each agency says. Each returns rows of (label, value), the date of the data, and an optional note.

def flood_level(zone, field):
    """A height or depth from FEMA in feet, or None. Most maps are in feet, but Puerto Rico's are in meters."""
    value, unit = zone.get(field), {"Feet": 1, "Meters": 1 / 0.3048, "Centimeters": 1 / 30.48}.get(zone.get("LEN_UNIT"))
    if value is None or value < -9000:
        return None
    return feet_text(value * unit) if unit else f"{value:g}, but FEMA does not say in what unit"


def flood(site):
    base = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/{}/query"
    point = {"geometry": f"{site.lon},{site.lat}", "geometryType": "esriGeometryPoint", "inSR": 4326, "returnGeometry": "false", "f": "json"}
    attributes = lambda reply: [f["attributes"] for f in reply["features"]]
    zones, day = site.ask("flood", query(base.format(28), outFields="FLD_ZONE,ZONE_SUBTY,STATIC_BFE,V_DATUM,DEPTH,LEN_UNIT", **point), attributes)
    if not zones:
        raise NoData("FEMA has no digital flood map for this point")
    rows = []
    for zone in zones:
        name, kind = zone["FLD_ZONE"], (zone.get("ZONE_SUBTY") or "").replace(" PCT", "%").capitalize()
        if re.fullmatch(r"(A|V)(E|H|O|R|99|\d+)?", name):
            meaning = "high risk: at least a 1% chance of a flood each year" + (", with waves" if name[0] == "V" else "")
        else:
            meaning = "risk not studied" if name == "D" else ""
        rows.append(("Flood zone", f"{name}" + "".join(f": {t}" if i == 0 else f" ({t})" for i, t in enumerate(filter(None, (meaning, kind))))))
        if zone.get("STATIC_BFE") and (level := flood_level(zone, "STATIC_BFE")):
            datum = re.sub(r"(?<=VD)(?=\d)", " ", zone.get("V_DATUM") or "")
            datum = datum if re.search(r"[A-Z]{3}", datum) else "datum not given"
            rows.append(("Base flood elevation", f"{level}, {datum}" + ("" if datum == "NAVD 88" else ". Do not subtract the ground elevation below: it may be measured from another zero level")))
        if name == "AO" and zone.get("DEPTH") and (depth := flood_level(zone, "DEPTH")):
            rows.append(("Flood depth", f"{depth} above the ground, on average"))
    dated = f"read {day}"
    try:
        panel = site.ask("floodmap", query(base.format(3), outFields="FIRM_PAN,EFF_DATE", **point), attributes)[0][0]
        rows.append(("Map panel", panel["FIRM_PAN"]))
        dated = f"map in force from {datetime.datetime.fromtimestamp(panel['EFF_DATE'] / 1000, datetime.UTC).date()}, {dated}"
    except UNREADABLE:
        pass
    return rows, dated, "Letters of map change are not checked. The official map is at msc.fema.gov."


def seismic(site):
    url = query("https://earthquake.usgs.gov/ws/building-codes/asce7-22/calculate", latitude=site.lat, longitude=site.lon, riskCategory=site.settings["risk"], siteClass=site.settings["soil"], title="site")
    d, day = site.ask("seismic", url, lambda r: r["response"]["data"] if r["request"]["status"] == "success" else {})
    if not d:
        raise NoData("USGS has no ASCE 7-22 values for this place")
    pick = lambda *names: ", ".join(f"{label} {d[key]}" for label, key in names if d.get(key) is not None)
    soil = "Default (soil not known)" if site.settings["soil"] == "Default" else site.settings["soil"]
    return [("Assumed", f"Risk Category {site.settings['risk']}, Site Class {soil}"), ("Seismic Design Category", str(d["sdc"])), ("SDS and SD1, to check", pick(("SDS", "sds"), ("SD1", "sd1"))),
            ("Mapped", pick(("SS", "ss"), ("S1", "s1"), ("TL (s)", "tl"))), ("Adjusted for site class", pick(("SMS", "sms"), ("SM1", "sm1"), ("PGAM", "pgam")))], \
        f"ASCE 7-22, read {day}", "Accelerations in g. USGS calls this service provisional. Your code may use another edition, such as ASCE 7-16."


def rain(site):
    def read(reply):
        if "by duration" not in reply and "Error" not in reply:
            raise ValueError
        return reply
    reply, day = site.ask("rain", query("https://hdsc.nws.noaa.gov/cgi-bin/new/fe_text_mean.csv", lat=site.lat, lon=site.lon, data="depth", units="english", series="pds"), read, decode=str)
    if "not within a project area" in reply:
        raise NoData("NOAA Atlas 14 does not cover this place")
    lines = [[cell.strip() for cell in line.split(",")] for line in reply.splitlines()]
    years = next(line for line in lines if line[0].startswith("by duration"))[1:]
    depths = {line[0].rstrip(":"): dict(zip(years, line[1:])) for line in lines if len(line) == len(years) + 1}
    shown = ("2", "10", "25", "50", "100")
    rows = [(label, tuple(f"{depths[key][y]} in ({float(depths[key][y]) * 25.4:.0f} mm)" for y in shown)) for label, key in (("1 hour", "60-min"), ("6 hours", "6-hr"), ("24 hours", "24-hr"))]
    volume = re.search(r"NOAA Atlas 14 Volume.*", reply)
    return [("Rain depth, once in", tuple(f"{y} years" for y in shown)), *rows], f"{volume[0].strip() if volume else 'NOAA Atlas 14'}, read {day}", ""


def soil(site):
    sql = ("SELECT TOP 1 a.muname, a.hydgrpdcd, a.drclassdcd, a.brockdepmin, a.wtdepannmin, l.areaname, CONVERT(varchar(10), c.saverest, 120) AS survey "
           f"FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('point({site.lon:.6f} {site.lat:.6f})') AS m JOIN muaggatt a ON a.mukey = m.mukey "
           "JOIN mapunit u ON u.mukey = m.mukey JOIN legend l ON l.lkey = u.lkey JOIN sacatalog c ON c.areasymbol = l.areasymbol")
    soils, day = site.ask("soil", "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest", lambda r: r.get("Table", []), urllib.parse.urlencode({"format": "JSON", "query": sql}))
    if not soils:
        raise NoData("USDA has no soil survey for this point")
    name, group, drainage, rock, water, area, survey = soils[0]
    depth = lambda cm: feet_text(float(cm) / 30.48) if cm not in (None, "") else "not recorded"
    return [("Soil", name), ("Drainage", f"{drainage or 'not recorded'}; runoff group {group or 'not recorded'}"), ("Depth to rock / to water", f"{depth(rock)} / {depth(water)}")], \
        f"{area}, survey of {survey}, read {day}", "Covers about the top 6 ft. Not a geotechnical report."


def survey_day(text):
    """2/6/2021 -> 2021-02-06, and 4/0/2017, when only the month is known -> 2017-04"""
    try:
        month, day, year = map(int, text.split("/"))
        return f"{year}-{month:02}" + (f"-{day:02}" if day else "")
    except ValueError:
        return text


def elevation(site):
    url = query("https://epqs.nationalmap.gov/v1/json", x=site.lon, y=site.lat, units="Feet", wkid=4326, includeDate="true")
    (feet, flown), day = site.ask("elevation", url, lambda r: (float(r["value"]), (r.get("attributes") or {}).get("AcquisitionDate")))
    if feet < -1000:
        raise NoData("USGS has no elevation for this point")
    return [("Ground elevation", feet_text(feet))], (f"ground measured {survey_day(flown)}, " if flown else "") + f"read {day}", "NAVD 88 in the lower 48 states. Not a survey."


def plane(site):
    url = query("https://geodesy.noaa.gov/api/ncat/llh", lat=site.lat, lon=site.lon, inDatum="nad83(2011)", outDatum="nad83(2011)", spcZone="auto")
    reply, day = site.ask("plane", url, lambda r: r if r["spcZone"] else {})
    if reply.get("spcZone", "N/A") == "N/A":
        raise NoData("NOAA gives no State Plane zone here")
    return [("State Plane", f"{reply['spcZone']}: N {reply['spcNorthing_usft']}, E {reply['spcEasting_usft']} US survey ft"), ("In international feet", f"N {reply['spcNorthing_ift']}, E {reply['spcEasting_ift']}"),
            ("UTM", f"{reply['utmZone'].replace('UTM ', '')}: N {reply['utmNorthing']}, E {reply['utmEasting']} m")], f"NAD 83 (2011), read {day}", "Only as good as the point typed. Not a survey."


def miles(lat1, lon1, lat2, lon2):
    a, b = math.radians(lat1), math.radians(lat2)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def stream(site):
    base, tall = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/", 10 / 69
    wide = tall / max(0.2, math.cos(math.radians(site.lat)))
    box = ",".join(f"{v:.4f}" for v in (site.lon - wide, site.lat - tall, site.lon + wide, site.lat + tall))
    gauges, _ = site.ask("stream", query(base + "latest-continuous/items", f="json", parameter_code="00060", bbox=box, limit=500), lambda r: r["features"], keep=3600)
    lately, near = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2), []
    for gauge in gauges:
        p, (lon, lat) = gauge["properties"], gauge["geometry"]["coordinates"][:2]
        when = datetime.datetime.fromisoformat(p["time"])
        if p["value"] is not None and when > lately and (away := miles(site.lat, site.lon, lat, lon)) <= 10:
            near.append((away, p["monitoring_location_id"], float(p["value"]), when))
    if not near:
        raise NoData("no working USGS stream gauge within 10 miles")
    away, number, flow, when = min(near)
    try:
        name, _ = site.ask("gauge", query(base + f"monitoring-locations/items/{number}", f="json"), lambda r: r["properties"]["monitoring_location_name"])
        name = name.title().replace(" At ", " at ").replace(" Near ", " near ").rstrip(".")
        name = re.sub(r", [A-Z][a-z]$", lambda m: m[0].upper(), name)
    except UNREADABLE:
        name = number
    return [("Nearest stream gauge", f"{name} ({number}), {away:.1f} miles ({away * 1.609344:.1f} km) away"), ("Flow now", f"{flow:,.4g} ft³/s ({flow * 0.028316847:,.3g} m³/s)")], f"measured {when.astimezone():%Y-%m-%d %H:%M %Z}, provisional", ""


# ---- FRP weather

def hourly(series):
    """NWS steps such as 2026-12-25T01:00:00+00:00/PT3H, one value for each hour."""
    hours = {}
    for step in series["values"]:
        start, _, length = step["validTime"].partition("/")
        d, h, m = (int(x or 0) for x in re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", length).groups())
        first = int(datetime.datetime.fromisoformat(start).timestamp() // 3600)
        for n in range(d * 24 + h + (m > 0)):
            hours[first + n] = step["value"]
    return hours


def limits(settings):
    low, high = map(float, settings["air"].split("-"))
    begin, end = map(int, settings["hours"].split("-"))
    return {"low": low, "high": high, "humidity": float(settings["humidity"]), "dew": float(settings["dew"]), "rain": float(settings["rain"]), "begin": begin, "end": end}


def clock(hour):
    return f"{(hour - 1) % 12 + 1} {'AM' if hour % 24 < 12 else 'PM'}"


def work_days(grid, zone, limit, now):
    """For each day: the working hours that suit FRP, and what the weather does. Temperatures in °F."""
    air, dew, damp, wet = (hourly(grid[k]) for k in ("temperature", "dewpoint", "relativeHumidity", "probabilityOfPrecipitation"))
    days = {}
    for hour in sorted(air.keys() & dew.keys() & damp.keys()):
        if hour < int(now // 3600) or None in (air[hour], dew[hour], damp[hour]):
            continue
        local = datetime.datetime.fromtimestamp(hour * 3600, zone)
        t, gap = air[hour] * 1.8 + 32, (air[hour] - dew[hour]) * 1.8
        # the night after a day's work belongs to that day: the resin is still curing
        day = days.setdefault((local if local.hour >= limit["begin"] else local - datetime.timedelta(days=1)).date(), {"work": [], "night": []})
        if not limit["begin"] <= local.hour < limit["end"]:
            day["night"].append(t)
            continue
        chance = wet.get(hour)
        day["work"].append({"hour": local.hour, "air": t, "humidity": damp[hour], "gap": gap, "rain": chance,
                            "why": [w for w, bad in (("too cold", t < limit["low"]), ("too hot", t > limit["high"]), ("too humid", damp[hour] >= limit["humidity"]), ("too near the dew point", gap <= limit["dew"]),
                                                     ("rain likely", chance is not None and chance > limit["rain"])) if bad]})
    rows = []
    for date, day in sorted(days.items()):
        work = day["work"]
        if not work:
            continue
        runs = []
        for h in work:
            if not h["why"]:
                if runs and runs[-1][1] == h["hour"]:
                    runs[-1][1] += 1
                else:
                    runs.append([h["hour"], h["hour"] + 1])
        reasons = [w for h in work for w in h["why"]]
        good = ", ".join(f"{clock(a)} to {clock(b)}" for a, b in runs) or "none: " + ", ".join(sorted(dict.fromkeys(reasons), key=reasons.count, reverse=True)[:2])
        span = lambda key: f"{round(min(h[key] for h in work))} to {round(max(h[key] for h in work))}"
        chances = [h["rain"] for h in work if h["rain"] is not None]
        rows.append({"day": f"{date:%a %b} {date.day}", "good": good, "hours": sum(b - a for a, b in runs), "air": span("air"), "humidity": span("humidity"), "gap": str(round(min(h["gap"] for h in work))),
                     "rain": str(round(max(chances))) if chances else "–", "night": str(round(min(day["night"]))) if day["night"] else "–"})
    return rows[:7]


def weather(site):
    import zoneinfo
    place, _ = site.ask("place", f"https://api.weather.gov/points/{site.lat:.4f},{site.lon:.4f}", lambda r: r["properties"])
    if not place.get("forecastGridData"):
        raise NoData("the National Weather Service has no forecast for this point")
    grid, _ = site.ask("forecast", place["forecastGridData"], lambda r: r["properties"], keep=3600)
    zone = zoneinfo.ZoneInfo(place["timeZone"])
    days = work_days(grid, zone, limits(site.settings), time.time())
    if not days:
        raise NoData("the forecast has no hours to show")
    issued = datetime.datetime.fromisoformat(grid["updateTime"]).astimezone(zone)
    return days, f"forecast of {issued:%Y-%m-%d %H:%M} {issued.tzname()}", ""


# title, function, who says so, where a person can read it
SECTIONS = [
    ("Flood", flood, "FEMA National Flood Hazard Layer", "https://msc.fema.gov/portal/search"),
    ("Earthquake", seismic, "USGS seismic design web service", "https://earthquake.usgs.gov/ws/building-codes/"),
    ("Rain", rain, "NOAA Precipitation Frequency Data Server", "https://hdsc.nws.noaa.gov/pfds/"),
    ("Soil", soil, "USDA NRCS Soil Data Access", "https://websoilsurvey.nrcs.usda.gov/"),
    ("Elevation", elevation, "USGS 3D Elevation Program", "https://apps.nationalmap.gov/epqs/"),
    ("Coordinates", plane, "NOAA National Geodetic Survey, NCAT", "https://geodesy.noaa.gov/NCAT/"),
    ("Stream", stream, "USGS Water Data", "https://waterdata.usgs.gov/"),
    ("FRP weather", weather, "National Weather Service", "https://www.weather.gov/"),
]


def gather(site):
    """Ask every service at once. Returns a list of sections; one that fails says so."""
    found = [{"title": title, "source": source, "link": link, "rows": [], "date": "", "note": "", "problem": "no answer in time" + AGAIN} for title, _, source, link in SECTIONS]

    def ask(section, function):
        try:
            rows, date, note = function(site)
            section.update(rows=rows, date=date, note=note, problem="")
        except NoData as reason:
            section["problem"] = str(reason)
        except urllib.error.HTTPError as error:
            section["problem"] = f"the service answered with error {error.code}" + AGAIN * (error.code >= 500)
        except OSError:
            section["problem"] = "the service did not answer" + AGAIN
        except (*UNREADABLE, StopIteration):
            section["problem"] = "the service sent something I cannot read"

    threads = [threading.Thread(target=ask, args=(section, function), daemon=True) for section, (_, function, _, _) in zip(found, SECTIONS)]
    for thread in threads:
        thread.start()
    began = time.monotonic()
    for section, thread in zip(found, threads):
        thread.join(max(0, began + LONGER.get(section["title"], WAIT) - time.monotonic()))
    return [dict(section) for section in found]


# ---- The command

def settings_from(known):
    path = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "hydro", "site.json")
    own = {}
    try:
        with open(path, encoding="utf-8") as f:
            own = json.load(f)
        if not isinstance(own, dict) or own.keys() - SETTINGS.keys():
            raise ValueError
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        raise Problem(f"I cannot read the settings in {path}. It may hold only: {', '.join(SETTINGS)}.", 2) from None
    chosen = {k: str(known.get(k, own.get(k, v))).strip() for k, v in SETTINGS.items()}
    chosen["risk"] = chosen["risk"].upper()
    chosen["soil"] = "Default" if chosen["soil"].lower() == "default" else chosen["soil"].upper()
    rules = {"risk": r"I|II|III|IV", "soil": r"A|B|BC|C|CD|D|DE|E|Default", "air": r"\d+(\.\d+)?-\d+(\.\d+)?", "humidity": r"\d+(\.\d+)?", "dew": r"\d+(\.\d+)?", "rain": r"\d+(\.\d+)?", "hours": r"\d\d?-\d\d?"}
    for key, rule in rules.items():
        if not re.fullmatch(rule, chosen[key]):
            raise Problem(f"I do not understand --{key} {chosen[key]}. It should look like: --{key} {SETTINGS[key]}", 2)
    limit = limits(chosen)
    if limit["low"] >= limit["high"] or not 0 <= limit["begin"] < limit["end"] <= 24:
        raise Problem("In --air and --hours the smaller number comes first, such as --air 45-95 and --hours 7-18.", 2)
    return chosen


def run(argv):
    from . import page
    known, rest = jobs.options(argv, ("json", "help", "open", "fresh"), ("job", *SETTINGS))
    if "help" in known or rest[:1] == ["help"]:
        print(HELP)
        return
    text = " ".join(" ".join(rest).split())
    if not text or any(word.startswith("--") for word in rest):
        raise Problem("Which site? Type an address with its city and state, or latitude,longitude. See: site --help", 2)
    settings = settings_from(known)
    job = jobs.chosen(known["job"]) if "job" in known else None
    lat, lon, address = locate(text, "fresh" in known)
    print("Asking FEMA, USGS, NOAA and USDA about this point. This can take a minute.", file=sys.stderr)
    sections = gather(Site(lat, lon, settings, "fresh" in known))
    missing = [s for s in sections if s["problem"]]
    if len(missing) == len(sections):
        raise Problem("None of the services answered, so there is no page. Please check the internet connection.")
    folder = os.path.join(jobs.place(job), "Calcs") if job else os.path.join(os.path.expanduser("~"), "Documents", "Site checks")
    name = jobs.safe_name(f"Site check {today()} {address or f'{lat:.4f}, {lon:.4f}'}")
    html = page.write(folder, name, {"address": address, "typed": text, "lat": lat, "lon": lon, "settings": settings, "job": job, "sections": sections})
    pdf = page.to_pdf(html)
    for section in missing:
        print(f"{section['title']}: not available, {section['problem']}.", file=sys.stderr)
    if not pdf:
        print("The PDF could not be made, so here is the web page.", file=sys.stderr)
    if "json" in known:
        print(json.dumps({"pdf": pdf, "html": html, "address": address, "latitude": lat, "longitude": lon, "settings": settings, "sections": sections}, ensure_ascii=False))
    else:
        print(*filter(None, (pdf, html)), sep="\n")
    if "open" in known and not jobs.show(pdf or html):
        raise Problem("The page is ready, but I could not open it.")


def main(argv):
    try:
        run(argv)
        code = 0
    except Problem as problem:
        print(problem, file=sys.stderr)
        code = problem.code
    except OSError as error:
        print(f"That did not work: {jobs.trouble(error)}{f' ({error.filename})' if error.filename else ''}.", file=sys.stderr)
        code = 1
    except KeyboardInterrupt:
        code = 130
    sys.stdout.flush()
    os._exit(code)          # do not wait for a service that is still silent
