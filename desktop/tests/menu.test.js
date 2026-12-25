// Runs the shell's own menu code on the generated file. node menu.test.js
const fs = require("fs"), os = require("os"), path = require("path"), assert = require("assert")
const { execFileSync } = require("child_process")
const OMARCHY = process.env.OMARCHY_PATH || "/usr/share/omarchy"
const M = require(OMARCHY + "/shell/plugins/menu/MenuModel.js")
const stockText = fs.readFileSync(OMARCHY + "/default/omarchy/omarchy-menu.jsonc", "utf8")
const ours = Object.keys(JSON.parse(fs.readFileSync(path.join(__dirname, "../home.json"), "utf8")).rows)
const state = fs.mkdtempSync(path.join(process.env.TMPDIR || os.tmpdir(), "menu-"))
process.on("exit", () => fs.rmSync(state, { recursive: true }))

const build = env => execFileSync(path.join(__dirname, "../bin/hydro-menu-build"),
  { env: { ...process.env, XDG_STATE_HOME: state, ...env }, encoding: "utf8" })

function load(text) {
  const user = M.parseMenuJsonc(text)
  assert(user.length > 40, "the shell reads the file as empty")
  const merged = M.mergeMenuSources(M.parseMenuJsonc(stockText), user)
  const app = (id, label, words) => M.normalizeItem("apps." + id, { parent: "apps", label, aliases: words })
  const apps = [app("WhatsApp", "WhatsApp"), app("libreoffice-writer", "LibreOffice Writer", ["word", "docx"]),
    app("libreoffice-calc", "LibreOffice Calc", ["excel", "spreadsheet"]), app("org.freecad.FreeCAD", "FreeCAD")]
  return M.mergeAppRows(merged.items, merged.itemOrder, apps.map(a => ({ ...a, kind: "app" })))
}
const rows = m => m.itemOrder.map(id => m.items[id])
const visible = (m, when) => e => M.isVisible(m.items, m.itemOrder, when, e)
const list = (m, menu, when) => rows(m).filter(e => e.parent === menu && visible(m, when)(e))
function search(m, menu, query, when) {
  const score = e => (e.parent === menu ? 0 : 1e9) + M.searchScore(m.items, e, query)
  return rows(m).filter(e => e.id !== "root" && M.isDescendantOf(m.items, e.id, menu) && M.matchesQuery(e, query, visible(m, when)(e)))
    .sort((a, b) => score(a) - score(b))
}
// Before the shell has worked out any "when", and after.
const COLD = {}, SETTLED = { apps: false, system: false }

const m = load(build())
assert.equal(M.resolveRoute(m.items, m.itemOrder, "home"), "root")
assert.equal(M.resolveRoute(m.items, m.itemOrder, "system"), "system")
assert.deepEqual(list(m, "root", COLD).map(e => e.label), ["Ask Jarvis", "Jobs", "Find a file", "Calculator", "Drawings",
  "Quotes", "Messages and mail", "Tools", "Apps", "Settings and help", "Lock or shut down"])

// Nothing outside home.json can be seen, typed for, or run.
for (const when of [COLD, SETTLED]) {
  const leaks = rows(m).filter(e => e.id !== "root" && e.kind !== "app" && visible(m, when)(e) && !ours.includes(e.id))
  assert.deepEqual(leaks.map(e => e.id), [])
}
assert(rows(m).filter(e => e.action && !ours.includes(e.id)).length === 0)
for (const q of ["sudo", "reset", "factory", "channel", "dns", "docker", "remove", "uninstall", "install", "firmware",
  "theme", "wallpaper", "background", "hibernation", "passwordless", "gpu", "ssh", "plugin", "kernel", "learn"])
  assert.deepEqual(search(m, "root", q, SETTLED).map(e => e.id), [], q)

// The words a person would type find the row, first in the list.
const expect = {
  "jarvis": "apps.hydro-jarvis", "ask": "apps.hydro-jarvis", "question": "apps.hydro-jarvis", "job": "home.jobs", "new job": "home.jobs.new",
  "open job": "home.jobs.open", "project": "home.jobs", "note": "home.jobs.note", "photo": "home.jobs.photos",
  "pictures": "home.jobs.photos", "phone": "home.jobs.photos", "find": "home.find", "search": "home.find", "pdf": "home.find",
  "calc": "apps.hydro-calculator", "calculator": "apps.hydro-calculator", "convert": "apps.hydro-calculator", "feet": "apps.hydro-calculator", "mpa": "apps.hydro-calculator", "rebar": "apps.hydro-calculator",
  "drawing": "home.drawings", "blueprint": "home.drawings", "sheet": "home.drawings", "find sheet": "home.drawings.find",
  "quote": "apps.hydro-quotes", "estimate": "apps.hydro-quotes", "price": "apps.hydro-quotes", "takeoff": "apps.hydro-quotes",
  "whatsapp": "apps.WhatsApp", "message": "home.messages", "mail": "home.messages", "email": "apps.Gmail", "gmail": "apps.Gmail",
  "meet": "apps.Google Meet", "teams": "apps.Microsoft Teams", "drive": "apps.Google Drive", "crm": "apps.rhino-crm",
  "customer": "apps.rhino-crm", "cad": "apps.org.freecad.FreeCAD", "freecad": "apps.org.freecad.FreeCAD", "3d": "apps.org.freecad.FreeCAD",
  "site check": "apps.hydro-site", "flood": "apps.hydro-site", "address": "apps.hydro-site", "copy text": "home.tools.text",
  "ocr": "home.tools.text", "screenshot": "home.tools.markup", "mark up": "home.tools.markup", "snip": "home.tools.markup",
  "dictate": "home.tools.dictate", "voice": "home.tools.dictate", "remind": "home.tools.reminder", "alarm": "home.tools.reminder",
  "wifi": "home.settings.wifi", "wi-fi": "home.settings.wifi", "internet": "home.apps.browser", "network": "home.settings.wifi", "bluetooth": "home.settings.bluetooth",
  "sound": "home.settings.sound", "volume": "home.settings.sound", "night": "home.settings.night", "language": "home.settings.language",
  "urdu language": "home.settings.language", "copy urdu": "home.tools.arabic", "keys": "home.settings.keys", "shortcuts": "home.settings.keys", "slow": "home.settings.health",
  "help": "home.settings", "battery": "home.settings.battery", "browser": "home.apps.browser", "usb": "home.apps.files",
  "all apps": "home.apps.all", "lock": "home.lock", "shut down": "home.lock", "restart": "home.lock", "turn off": "home.lock",
  "word": "apps.libreoffice-writer", "excel": "apps.libreoffice-calc",
  "calculate": "apps.hydro-calculator", "calculater": "apps.hydro-calculator", "feet to meters": "apps.hydro-calculator", "epoxy": "apps.hydro-calculator",
  "beam": "apps.hydro-calculator", "quotation": "apps.hydro-quotes", "invoice": "apps.hydro-quotes", "proposal": "apps.hydro-quotes", "carbon fiber": "apps.hydro-quotes",
  "open a quote": "apps.hydro-quotes", "autocad": "apps.org.freecad.FreeCAD", "dwg": "apps.org.freecad.FreeCAD",
  "start a new job": "home.jobs.new", "daily log": "home.jobs.note", "take a photo": "home.jobs.photos", "photo from phone": "home.jobs.photos",
  "letter": "home.jobs.letter", "rfi": "home.jobs.letter", "submittal": "home.jobs.letter", "site report": "home.jobs.letter",
  "watsapp": "apps.WhatsApp", "send a message": "apps.WhatsApp", "outlook": "apps.Gmail", "calendar": "home.messages.calendar",
  "chatgpt": "apps.hydro-jarvis", "translate": "apps.hydro-jarvis", "snipping tool": "home.tools.markup", "scanner": "home.tools.text",
  "my documents": "home.apps.files", "recycle bin": "home.apps.files", "brightness": "home.settings.screen.brighter",
  "bigger text": "home.settings.screen.bigger", "font size": "home.settings.screen.bigger", "projector": "home.settings.screen.mirror",
  "second screen": "home.settings.screen.mirror", "screen": "home.settings.screen", "keyboard language": "home.settings.language",
  "اردو": "home.settings.language", "backup": "home.settings.health", "printer": "home.settings.health", "update": "home.settings.update",
  "control panel": "home.settings", "open settings": "home.settings", "open jobs": "home.jobs.open", "wifi password": "home.settings.wifi", "log off": "home.lock"
}
const missed = []
for (const [q, id] of Object.entries(expect)) {
  const got = search(m, "root", q, SETTLED).map(e => e.id)
  if (got[0] !== id) missed.push(`${q}: wanted ${id}, got ${got.slice(0, 4)}`)
}
assert.deepEqual(missed, [])
// An app that has a row of ours is listed once.
assert.equal(search(m, "root", "whatsapp", SETTLED).length, 1)
// Every row does something, and has a picture.
for (const e of rows(m).filter(e => ours.includes(e.id))) assert(e.icon && (e.action || e.target || e.provider || M.childCount(m.items, m.itemOrder, e.id)), e.id)
assert.equal(new Set(ours).size, ours.length)

// Advanced mode: Home stays small and closed; Omarchy's own menu is whole again.
fs.mkdirSync(state + "/hydro"); fs.writeFileSync(state + "/hydro/advanced", "")
const a = load(build())
assert.equal(M.resolveRoute(a.items, a.itemOrder, "home"), "home")
assert.deepEqual(list(a, "home", COLD).map(e => e.label).slice(-11), list(m, "root", COLD).map(e => e.label))
assert.equal(search(a, "home", "reset", SETTLED).length, 0)
assert.equal(search(a, "home", "excel", SETTLED).length, 1)
assert(search(a, "root", "reset", SETTLED).length > 0)
for (const id of ["learn", "setup", "install", "update"]) assert(list(a, "root", COLD).some(e => e.id === id), id)
fs.rmSync(state + "/hydro/advanced")

// A row that a later Omarchy adds is blanked, and one it drops does not break the build.
const later = path.join(state, "omarchy"); fs.mkdirSync(later + "/default/omarchy", { recursive: true })
fs.writeFileSync(later + "/default/omarchy/omarchy-menu.jsonc", stockText.replace(/^\s*"about":.*$/m, "")
  .replace('"apps":', '"setup.brandnew": {"label":"Wipe","action":"true"},\n"apps":'))
assert.match(build({ OMARCHY_PATH: later }), /"setup.brandnew": \{\}/)
assert.throws(() => build({ OMARCHY_PATH: "/nowhere" }), "a missing menu must fail, not print an empty one")
console.log(`menu: ${Object.keys(expect).length} searches, ${rows(m).length} rows, no leaks`)
