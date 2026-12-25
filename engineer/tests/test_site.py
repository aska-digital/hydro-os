"""site, against replies saved from the real services for a state capitol. No test uses the internet."""
import contextlib
import datetime
import gzip
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import zoneinfo
from unittest import mock

PART = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PART, "lib"))
from engineer import jobs, page, site  # noqa: E402

FETCH = site.fetch
SAVED = datetime.datetime(2026, 12, 25, 10, tzinfo=datetime.UTC).timestamp()       # when the replies were saved
SERVICES = {"geocoder": "address.json", "MapServer/28": "flood.json", "MapServer/3/": "floodmap.json", "building-codes": "seismic.json", "hdsc": "rain.csv", "sdmdataaccess": "soil.json", "epqs": "elevation.json",
            "ncat": "plane.json", "latest-continuous": "stream.json", "monitoring-locations": "gauge.json", "/points/": "place.json", "gridpoints": "forecast.json"}


def saved(name):
    with open(os.path.join(PART, "tests", "replies", name), encoding="utf-8") as f:
        return f.read()


class Offline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home, self.asked, self.change = temp.name, [], {}
        for patch in (mock.patch.dict(os.environ, {"HOME": self.home, "XDG_CACHE_HOME": "", "XDG_CONFIG_HOME": ""}), mock.patch.object(site, "fetch", self.fetch)):
            patch.start()
            self.addCleanup(patch.stop)

    def fetch(self, url, data=None):
        """The saved reply, or what self.change says for that service: other text, or an error to raise."""
        name = next(name for part, name in SERVICES.items() if part in url)
        self.asked.append(name)
        reply = self.change.get(name, self.change.get("all"))
        if isinstance(reply, Exception):
            raise reply
        return saved(name) if reply is None else reply

    def gather(self, fresh=False, now=SAVED, **settings):
        with mock.patch.object(site.time, "time", return_value=now), mock.patch.object(site.datetime, "datetime", Clock):
            return {s["title"]: s for s in site.gather(site.Site(39.7393, -104.9848, {**site.SETTINGS, **settings}, fresh))}

    def run_site(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(site.os, "_exit") as leave:
            site.main(list(argv))
        self.assertEqual(leave.call_args.args[0], code, err.getvalue())
        return out.getvalue(), err.getvalue()


class Clock(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(SAVED, tz)


class Values(Offline):
    def test_every_value_is_the_one_in_the_reply(self):
        found = self.gather()
        self.assertEqual({t for t, s in found.items() if s["problem"]}, set())
        rows = {t: dict(s["rows"]) for t, s in found.items() if t != "FRP weather"}
        self.assertEqual(rows["Flood"], {"Flood zone": "X: Area of minimal flood hazard", "Map panel": "08005C0175K"})
        self.assertIn("map in force from 2010-12-17", found["Flood"]["date"])
        self.assertEqual(rows["Earthquake"]["SDS and SD1, to check"], "SDS 0.16, SD1 0.066")
        self.assertEqual(rows["Earthquake"]["Mapped"], "SS 0.19, S1 0.044, TL (s) 4")
        self.assertEqual(rows["Earthquake"]["Adjusted for site class"], "SMS 0.24, SM1 0.099, PGAM 0.11")
        self.assertEqual(rows["Earthquake"]["Seismic Design Category"], "A")
        self.assertEqual(rows["Rain"]["Rain depth, once in"], ("2 years", "10 years", "25 years", "50 years", "100 years"))
        table = [line.split(",") for line in saved("rain.csv").splitlines()]
        for label, key in (("1 hour", "60-min:"), ("6 hours", "6-hr:"), ("24 hours", "24-hr:")):
            line = next(line for line in table if line[0].strip() == key)
            self.assertEqual(rows["Rain"][label], tuple(f"{line[n].strip()} in ({float(line[n]) * 25.4:.0f} mm)" for n in (2, 4, 5, 6, 7)))       # the columns are 1, 2, 5, 10, 25, 50, 100 years
        self.assertEqual(rows["Soil"]["Drainage"], "Well drained; runoff group not recorded")
        self.assertEqual(rows["Elevation"]["Ground elevation"], "5,275.9 ft (1,608.1 m)")
        self.assertEqual(rows["Coordinates"]["State Plane"], "CO C-0502: N 1,694,580.611, E 3,144,886.315 US survey ft")
        self.assertIn("USGS-06713500", rows["Stream"]["Nearest stream gauge"])
        for title, section in found.items():
            self.assertRegex(section["date"], r"\d{4}-\d\d-\d\d", title)

    def test_flood_zones_in_words(self):
        def zone(name, kind=None, level=-9999, unit="Feet", datum="NAVD88", depth=-9999):
            self.change["flood.json"] = json.dumps({"features": [{"attributes": {"FLD_ZONE": name, "ZONE_SUBTY": kind, "STATIC_BFE": level, "LEN_UNIT": unit, "V_DATUM": datum, "DEPTH": depth}}]})
            return self.gather(fresh=True)["Flood"]
        self.assertEqual(zone("AE", "FLOODWAY", 251.4)["rows"][:2], [("Flood zone", "AE: high risk: at least a 1% chance of a flood each year (Floodway)"), ("Base flood elevation", "251.4 ft (76.6 m), NAVD 88")])
        # the units and datums FEMA really uses, spelled as it spells them
        level = lambda *args: dict(zone("AE", None, *args)["rows"])["Base flood elevation"]
        apart = ". Do not subtract the ground elevation below: it may be measured from another zero level"
        self.assertEqual(level(1.2, "Meters", "MSL"), "3.9 ft (1.2 m), MSL" + apart)            # San Juan
        self.assertEqual(level(11, "Feet", "NGVD29"), "11.0 ft (3.4 m), NGVD 29" + apart)       # lower Manhattan
        self.assertEqual(level(11, "Feet", "NAVD 88"), "11.0 ft (3.4 m), NAVD 88")
        for missing in ("", "<Null>", "NP", "-9999", "None", None):
            self.assertEqual(level(11, "Feet", missing), "11.0 ft (3.4 m), datum not given" + apart)
        self.assertEqual(level(11, "", "NAVD88"), "11, but FEMA does not say in what unit, NAVD 88")
        self.assertEqual(zone("AO", datum="", depth=2)["rows"][1], ("Flood depth", "2.0 ft (0.6 m) above the ground, on average"))
        self.assertEqual([label for label, _ in zone("AO", datum="")["rows"]], ["Flood zone", "Map panel"])
        self.assertIn("with waves", zone("VE")["rows"][0][1])
        self.assertEqual(zone("X", "0.2 PCT ANNUAL CHANCE FLOOD HAZARD")["rows"][0][1], "X: 0.2% annual chance flood hazard")
        self.assertEqual(zone("D")["rows"][0][1], "D: risk not studied")
        self.assertEqual(zone("AREA NOT INCLUDED")["rows"][0][1], "AREA NOT INCLUDED")
        self.change["flood.json"] = '{"features": []}'
        self.assertIn("no digital flood map", self.gather(fresh=True)["Flood"]["problem"])

    def test_nothing_for_this_place(self):
        self.change = {"seismic.json": saved("seismic-out.json"), "rain.csv": saved("rain-out.csv"), "soil.json": "{}", "stream.json": '{"features": []}', "elevation.json": '{"value": -1000000}'}
        found = self.gather()
        for title, words in {"Earthquake": "no ASCE 7-22 values", "Rain": "does not cover", "Soil": "no soil survey", "Stream": "within 10 miles", "Elevation": "no elevation"}.items():
            self.assertIn(words, found[title]["problem"])

    def test_old_and_empty_gauges_are_left_out(self):
        def gauge(number, lat, time, value):
            return {"geometry": {"coordinates": [-104.9848, lat]}, "properties": {"monitoring_location_id": number, "time": time, "value": value}}
        self.change["stream.json"] = json.dumps({"features": [gauge("old", 39.74, "2019-01-01T00:00:00+00:00", "5"), gauge("empty", 39.74, "2026-12-25T09:00:00+00:00", None),
                                                             gauge("far", 39.80, "2026-12-25T09:00:00+00:00", "7"), gauge("near", 39.75, "2026-12-25T09:00:00+00:00", "1234.5")]})
        self.change["gauge.json"] = OSError()
        rows = dict(self.gather()["Stream"]["rows"])
        self.assertEqual(rows, {"Nearest stream gauge": "near (near), 0.7 miles (1.2 km) away", "Flow now": "1,234 ft³/s (35 m³/s)"})

    def test_dates_of_the_ground_survey(self):
        self.assertEqual([site.survey_day(d) for d in ("2/6/2021", "4/0/2017", "2019")], ["2021-02-06", "2017-04", "2019"])

    def test_distance(self):
        self.assertAlmostEqual(site.miles(39, -105, 40, -105), 69.09, 1)        # one degree of a 3958.8 mile sphere


class Failures(Offline):
    def test_one_service_down_is_shown_and_the_rest_stay(self):
        self.change = {"rain.csv": urllib.error.HTTPError("u", 503, "busy", {}, io.BytesIO()), "soil.json": TimeoutError(), "elevation.json": "<html>sorry</html>", "flood.json": '{"error": {"code": 500}}'}
        found = self.gather()
        self.assertEqual({t: s["problem"] for t, s in found.items() if s["problem"]}, {
            "Rain": "the service answered with error 503" + site.AGAIN, "Soil": "the service did not answer" + site.AGAIN, "Elevation": "the service sent something I cannot read", "Flood": "the service sent something I cannot read"})
        text = page.build({"address": None, "typed": "", "lat": 1, "lon": 2, "settings": site.SETTINGS, "job": None, "sections": list(found.values())})
        self.assertEqual(text.count("Not available: "), 4)

    def test_a_bad_reply_is_not_kept_and_a_good_one_is(self):
        self.change["flood.json"] = '{"error": {"code": 500}}'
        self.gather()
        self.change, self.asked[:] = {}, []
        self.assertEqual(self.gather()["Flood"]["problem"], "")
        self.assertEqual(sorted(self.asked), ["flood.json", "floodmap.json"])

    def test_old_reply_with_its_date_if_the_service_is_down_but_never_old_weather(self):
        self.gather()
        for folder, _, files in os.walk(self.home):
            for name in files:
                os.utime(os.path.join(folder, name), (SAVED - 90 * 86400,) * 2)
        self.change["all"] = OSError()
        found = self.gather()
        self.assertIn("read 2026-09-2", found["Soil"]["date"])
        self.assertEqual({t for t, s in found.items() if s["problem"]}, {"Stream", "FRP weather"})

    def test_a_silent_service_does_not_hold_up_the_page(self):
        slow = lambda url, data=None: time.sleep(5) if "epqs" in url else self.fetch(url, data)
        with mock.patch.object(site, "WAIT", 0.5), mock.patch.object(site, "fetch", slow):
            start = time.monotonic()
            self.assertEqual(self.gather()["Elevation"]["problem"], "no answer in time" + site.AGAIN)
        self.assertLess(time.monotonic() - start, 3)

    def test_the_forecast_may_take_longer_than_the_others(self):
        def slow(url, data=None):
            if "epqs" in url or "gridpoints" in url:
                time.sleep(1)
            return self.fetch(url, data)
        with mock.patch.object(site, "WAIT", 0.3), mock.patch.object(site, "LONGER", {"FRP weather": 10}), mock.patch.object(site, "fetch", slow):
            found = self.gather()
        self.assertEqual((found["FRP weather"]["problem"], len(found["FRP weather"]["rows"])), ("", 7))
        self.assertGreater(site.LONGER["FRP weather"], site.WAIT)

    def test_replies_come_small_and_a_busy_service_is_asked_twice(self):
        asked = []

        class Service(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.headers["Accept-Encoding"])
                self.send_response(503 if self.path == "/busy" and len(asked) == 1 else 200)
                small = "gzip" in (asked[-1] or "") and self.path != "/plain"
                if small:
                    self.send_header("Content-Encoding", "gzip")
                self.end_headers()
                self.wfile.write((gzip.compress if small else bytes)("پل 5 °F".encode()))

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Service)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        with mock.patch.object(site.time, "sleep"):
            for path in ("/busy", "/", "/plain"):
                self.assertEqual(FETCH(f"http://127.0.0.1:{server.server_address[1]}{path}"), "پل 5 °F")
            with mock.patch.object(gzip, "compress", lambda data: b"\x1f\x8b\x08" + bytes(7) + b"\xff" * 9), self.assertRaises(OSError):
                FETCH(f"http://127.0.0.1:{server.server_address[1]}/")
        self.assertEqual(asked, ["gzip"] * 6)


class Weather(Offline):
    ZONE = zoneinfo.ZoneInfo("America/Denver")
    DAY = datetime.datetime(2026, 7, 1, tzinfo=ZONE)

    def days(self, steps, **settings):
        """steps: (first hour, hours, air °C, dew point °C, humidity, rain) counted from midnight of 1 July in Denver."""
        def series(n):
            return {"values": [{"validTime": f"{(self.DAY + datetime.timedelta(hours=s[0])).astimezone(datetime.UTC).isoformat()}/PT{s[1]}H", "value": s[n]} for s in steps]}
        grid = {"temperature": series(2), "dewpoint": series(3), "relativeHumidity": series(4), "probabilityOfPrecipitation": series(5)}
        return site.work_days(grid, self.ZONE, site.limits({**site.SETTINGS, **settings}), self.DAY.timestamp())

    def test_hours(self):
        day = self.days([(0, 9, 5, 0, 70, 0), (9, 5, 20, 10, 50, 10), (14, 2, 20, 10, 50, 80), (16, 8, 20, 10, 50, None)])[0]
        self.assertEqual((day["good"], day["hours"]), ("9 AM to 2 PM, 4 PM to 6 PM", 7))       # 5 °C is 41 °F, too cold; then rain from 2 to 4
        self.assertEqual((day["day"], day["air"], day["humidity"], day["gap"], day["rain"], day["night"]), ("Wed Jul 1", "41 to 68", "50 to 70", "9", "80", "68"))

    def test_each_limit_is_the_one_stated(self):
        def good(warm, dew, damp, rain=0, **settings):
            return bool(self.days([(0, 24, warm, dew, damp, rain)], **settings)[0]["hours"])
        self.assertTrue(good(7.23, 0, 50) and good(34.99, 0, 50))               # 45 and 95 °F
        self.assertFalse(good(7.2, 0, 50) or good(35.01, 0, 50))
        self.assertTrue(good(20, 0, 89.9) and not good(20, 0, 90))              # less than 90%
        self.assertTrue(good(20, 17.2, 80) and not good(20, 17.23, 80))         # more than 5 °F: 2.8 °C is 5.04 °F, 2.77 °C is 4.99 °F
        self.assertTrue(good(20, 0, 50, 30) and not good(20, 0, 50, 31))
        self.assertTrue(good(4, -9, 50, air="35-90") and not good(20, 0, 50, humidity="50"))
        self.assertEqual(self.days([(0, 24, -17.9, -17.8, 100, 0)])[0]["gap"], "0")         # never "-0"
        self.assertEqual(self.days([(0, 24, 2, 1, 95, 0)])[0]["good"], "none: too cold, too humid")

    def test_steps_of_days_and_hours_from_the_real_forecast(self):
        self.assertEqual(site.hourly({"values": [{"validTime": "1970-01-01T01:00:00+00:00/P1DT2H", "value": 3}]}), {h: 3 for h in range(1, 27)})
        days = self.gather()["FRP weather"]["rows"]
        self.assertEqual(len(days), 7)
        self.assertEqual(days[0]["day"], "Fri Dec 25")
        self.assertEqual([site.clock(h) for h in (0, 7, 12, 18, 24)], ["12 AM", "7 AM", "12 PM", "6 PM", "12 AM"])


class Place(Offline):
    def test_coordinates(self):
        for text in ("39.7393,-104.9848", " 39.7393, -104.9848", "39.7393 -104.9848", "39.7393 N, 104.9848 W", "39.7393°N 104.9848°W", "39.7393,−104.9848"):
            self.assertEqual(site.coordinates(text), (39.7393, -104.9848), text)
        self.assertIsNone(site.coordinates("200 E Colfax Ave, Denver, CO"))
        for text in ("-104.9848,39.7393", "39.7393,104.9848", "0,0", "95,-100"):
            with self.assertRaises(jobs.Problem) as caught:
                site.coordinates(text)
            self.assertEqual(caught.exception.code, 2)

    def test_address(self):
        lat, lon, address = site.locate("200 E Colfax Ave, Denver, CO")
        self.assertEqual((round(lat, 4), round(lon, 4), address), (39.74, -104.9844, "200 E Colfax Ave, Denver, CO 80203"))
        cases = {saved("address-none.json"): (1, "does not know that address"), "<html>": (1, "cannot read"), OSError(): (1, "internet"), urllib.error.HTTPError("u", 500, "", {}, io.BytesIO()): (1, "not answering"),
                 json.dumps({"result": {"addressMatches": [{"matchedAddress": f"1 {side} MAIN ST, TOWN, TN, 38101", "coordinates": {"x": -90, "y": 35}} for side in "NS"]}}): (2, "1 N Main St, Town, TN 38101; 1 S Main St")}
        for number, (reply, (code, words)) in enumerate(cases.items()):
            self.change["address.json"] = reply
            with self.assertRaises(jobs.Problem) as caught:
                site.locate(f"{number} Main St, Town")
            self.assertEqual(caught.exception.code, code)
            self.assertIn(words, str(caught.exception))


class Command(Offline):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(page, "to_pdf", return_value=None)
        patch.start()
        self.addCleanup(patch.stop)

    def test_page_and_json(self):
        out, err = self.run_site("200", "E", "Colfax", "Ave,", "Denver,", "CO", "--soil", "d", "--json")
        reply = json.loads(out)
        self.assertEqual((reply["pdf"], reply["settings"]["soil"], len(reply["sections"])), (None, "D", 8))
        self.assertIn("The PDF could not be made", err)
        with open(reply["html"], encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(os.path.dirname(reply["html"]), os.path.join(self.home, "Documents", "Site checks"))
        for words in ("Site Class D", "FEMA National Flood Hazard Layer", "Check the product data sheet", "45 to 95 °F", "Iowa DOT DS-23013", "sent to the Census Bureau, FEMA", "ascehazardtool.org", "not a code check"):
            self.assertIn(words, " ".join(text.split()))
        self.assertLess(text.index("for an engineer to check"), text.index("FEMA National Flood"))         # seen before any value
        self.assertNotIn("Design values", text)
        self.assertNotRegex(text, r"<script|<img|<link|src=|@import|url\(")       # it stands alone

    def test_into_a_job_and_never_over_another_page(self):
        with contextlib.redirect_stdout(io.StringIO()):
            jobs.main(["new", "پل Café"])
        pages = [self.run_site("39.7393,-104.9848", "--job", "cafe")[0].strip() for _ in range(2)]
        self.assertEqual([os.path.dirname(p) for p in pages], [os.path.join(self.home, "Jobs", "پل Café", "Calcs")] * 2)
        self.assertNotEqual(*pages)
        self.run_site("39.7393,-104.9848", "--job", "nobody", code=1)

    def test_wrong_use(self):
        for argv in ([], ["  "], ["here"], ["12345678"], ["39.7,-104.9", "--risk", "V"], ["39.7,-104.9", "--soil", "F"], ["39.7,-104.9", "--air", "95-45"], ["39.7,-104.9", "--hours", "7-30"],
                     ["39.7,-104.9", "--opne"], ["39.7,-104.9", "--dew"], ["-104.9,39.7"]):
            out, err = self.run_site(*argv, code=2)
            self.assertEqual((out, err.count("\n")), ("", 1), argv)
        self.assertEqual(self.asked, [])

    def test_own_settings(self):
        os.makedirs(os.path.join(self.home, ".config", "hydro"))
        path = os.path.join(self.home, ".config", "hydro", "site.json")
        with open(path, "w") as f:
            f.write('{"dew": 10, "soil": "C"}')
        self.assertEqual({k: site.settings_from({"soil": "B"})[k] for k in ("dew", "soil", "risk")}, {"dew": "10", "soil": "B", "risk": "II"})
        for wrong in ("{", '{"dwe": 10}', "[]"):
            with open(path, "w") as f:
                f.write(wrong)
            self.assertIn("site.json", self.run_site("39.7,-104.9", code=2)[1])

    def test_no_internet(self):
        self.change["all"] = OSError()
        self.assertIn("internet", self.run_site("39.7393,-104.9848", code=1)[1])
        self.assertFalse(os.path.exists(os.path.join(self.home, "Documents")))

    def test_the_real_command(self):
        def run(*argv):
            return subprocess.run([os.path.join(PART, "bin", "site"), *argv], capture_output=True, text=True, timeout=30, env={"HOME": self.home, "PATH": "/usr/bin", "https_proxy": "http://127.0.0.1:9"})
        self.assertIn("sends the address", run("--help").stdout)
        result = run("200 E Colfax Ave, Denver, CO")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertEqual(result.stderr, "I could not reach the address finder. Please check the internet connection.\n")


class Pdf(Offline):
    def fullest(self):
        """The longest page we expect: two flood zones, long names, and a reason on every day."""
        sections = list(self.gather(soil="Default").values())
        by = {s["title"]: s for s in sections}
        long = "AE: high risk: at least a 1% chance of a flood each year, with waves (Riverine floodway shown in coastal zone)"
        level = "1,251.4 ft (381.4 m), NGVD 29. Do not subtract the ground elevation below: it may be measured from another zero level"
        by["Flood"]["rows"] = [("Flood zone", long), ("Base flood elevation", level), ("Flood zone", long), ("Base flood elevation", level), ("Map panel", "08005C0175K")]
        by["Soil"]["rows"][0] = ("Soil", "Urban land-Elyria-Ascalon complex, 3 to 5 percent slopes, " * 3)
        by["FRP weather"]["rows"] = [{**d, "good": "none: too near the dew point, too humid", "hours": 0} for d in by["FRP weather"]["rows"]]
        return {"address": "12345 North Martin Luther King Junior Boulevard Southwest, Winston-Salem, NC 27101", "typed": "", "lat": 39.7393, "lon": -104.9848, "settings": site.SETTINGS,
                "job": "A job with <b>odd</b> & long name", "sections": sections}

    @unittest.skipUnless(shutil.which("soffice") and shutil.which("pdfinfo"), "needs LibreOffice and pdfinfo")
    def test_one_letter_page_and_nothing_left_behind(self):
        html = page.write(os.path.join(self.home, "it's a \"site\" پل"), "Site check", self.fullest())
        with open(html, encoding="utf-8") as f:
            self.assertIn("A job with &lt;b&gt;odd&lt;/b&gt; &amp; long name", f.read())
        pdf = page.to_pdf(html)
        about = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
        self.assertRegex(about, r"Pages: +1\n")
        self.assertIn("letter", about)
        self.assertEqual(os.listdir(os.path.join(self.home, ".cache", "hydro")), ["site"])

    def test_chromium_if_libreoffice_fails(self):
        for name, script in (("soffice", "exit 1"), ("chromium", 'for a; do case "$a" in --print-to-pdf=*) echo made > "${a#*=}";; esac; done')):
            with open(os.path.join(self.home, name), "w") as f:
                f.write(f"#!/bin/sh\n{script}\n")
            os.chmod(f.name, 0o755)
        html = page.write(self.home, "x", self.fullest())
        with mock.patch.dict(os.environ, {"PATH": self.home}), open(page.to_pdf(html)) as f:
            self.assertEqual(f.read(), "made\n")

    def test_no_tool_for_pdf(self):
        html = page.write(self.home, "x", self.fullest())
        with mock.patch.dict(os.environ, {"PATH": self.home}):
            self.assertIsNone(page.to_pdf(html))
        self.assertTrue(re.search(r"x\.html$", html) and os.path.exists(html))


if __name__ == "__main__":
    unittest.main()
