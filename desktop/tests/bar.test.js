// The bar's own logic, without a screen. node bar.test.js
const assert = require("assert"), fs = require("fs"), path = require("path")
const P = require("../plugins/hydro.apps/Places.js")
const root = path.join(__dirname, "../..")

const apps = P.readApps(fs.readFileSync(root + "/apps.json", "utf8"))
assert(apps.length >= 11, "apps.json is read")
for (const bad of ["", "{", "null", "[]", '{"apps":5}', '{"apps":[null,{},{"id":"x"},{"id":"x","name":"X","workspace":"no"}]}']) {
  let got = []
  try { got = P.readApps(bad) } catch (e) { assert.fail(`${bad}: ${e}`) }
  assert.deepEqual(got, [], bad)
}
assert.equal(P.keyLabel(["SUPER + 9", "SUPER + SHIFT + r"]), "Super+9 or Super+Shift+R")

// Screens 7 and 10 show as numbers when in use; Teams only while in use.
const CLASS = { whatsapp: "chrome-web.whatsapp.com__-Default", teams: "chrome-teams.microsoft.com__-Default", gmail: "chrome-mail.google.com__mail-Default",
  crm: "chrome-127.0.0.1__-Default" }
const at = (screen, app) => ({ screen, app: CLASS[app] || app || "foot" })
let places = P.list(apps, [at(1, "whatsapp"), at(7), at(7), at(10), at(14, "teams")], 1)
assert.deepEqual(places.filter(p => !p.app).map(p => p.icon), ["7", "10"])
assert(places.some(p => p.app === "teams" && p.open))
assert(!P.list(apps, [], 1).some(p => p.app === "teams"))
// Open is the app itself, wherever its window is, not whatever else is on its screen.
places = P.list(apps, [at(2, "soffice"), at(7, "crm"), at(14)], 1)
assert.deepEqual(places.filter(p => p.open).map(p => p.key), ["app:crm", "screen:7", "screen:14"])
assert.deepEqual(places.filter(p => p.current).map(p => p.app), ["whatsapp"])
assert(places.find(p => p.app === "gmail").tip.includes("Super+2"))
assert.deepEqual(P.list(P.readApps('{"apps":[{"id":"x","name":"X","workspace":1,"class":"(","bar":true}]}'), [at(1)], 2).map(p => p.open), [false, false])
// An empty screen he is standing on still shows; no apps.json means numbers only.
assert.deepEqual(P.list(apps, [], 8).filter(p => !p.app).map(p => [p.icon, p.current]), [["8", true]])
assert.deepEqual(P.list([], [at(1), at(3)], 2).map(p => p.icon), ["1", "2", "3"])
assert.deepEqual(P.list(apps, [at(-98)], -1).filter(p => !p.app), [])

// Whatever is open and however little room there is, it fits, and the current one stays.
const widths = Object.fromEntries(apps.map(a => [a.name, 9 * a.name.length + 6]))
for (let room = 40; room <= 700; room += 7) for (const current of [1, 7, 9, 14, 20]) for (const open of [[], [at(1, "whatsapp"), at(2, "gmail"), at(9, "crm")],
  [...Array(20)].map((_, i) => at(i + 1)).concat(Object.keys(CLASS).map(app => at(1, app)))]) {
  const all = P.list(apps, open, current), f = P.fit(all, room, 1, widths, 22, 36)
  const width = f.slot * (f.shown.length + 1) + Object.values(f.named).reduce((a, b) => a + b, 0)
  if (room >= 44) assert(width <= room, `room ${room}: ${width}`)
  assert(f.shown.some(p => p.current))
  if (f.shown.length < all.length) assert(!f.shown.some(p => !p.open && !p.current) || all.filter(p => !p.open).length > 0)
}
// On this screen, with the apps as shipped, every icon and the current name fit.
const f = P.fit(P.list(apps, [at(9, "crm")], 9), 357, 1, widths, 22, 36)
assert.equal(f.shown.length, apps.filter(a => a.always).length)
assert(f.named["app:crm"])

const hex = h => ({ r: parseInt(h.slice(1, 3), 16) / 255, g: parseInt(h.slice(3, 5), 16) / 255, b: parseInt(h.slice(5, 7), 16) / 255 })
for (const [text, bg] of [["#f1e3c8", "#0b1026"], ["#100f0f", "#fffcf0"], ["#cacccc", "#101315"], ["#5c6166", "#fafafa"]])
  assert(P.contrast(P.faded(hex(text), hex(bg)), hex(bg)) >= 4.5, text)
console.log("bar: places, fit and contrast ok")
