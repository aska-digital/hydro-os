// What the bar shows and how it fits. No QML in here, so node can test it.

// The apps the file describes; anything malformed is left out.
function readApps(text) {
  var list
  try { list = JSON.parse(text).apps } catch (e) { return [] }
  if (!Array.isArray(list)) return []
  return list.filter(function(app) {
    return app && typeof app.id === "string" && typeof app.name === "string" && app.workspace > 0
  }).map(function(app) {
    return { id: app.id, name: app.name, icon: String(app.icon || app.name.charAt(0)), screen: Number(app.workspace),
             windows: pattern(app["class"]), always: app.bar === true, keys: Array.isArray(app.keys) ? app.keys : [] }
  })
}

// Which windows are the app's, as "hydro open" and the window rules tell them. A bad pattern fits none.
function pattern(text) {
  try { return new RegExp(text || "$^") } catch (e) { return /$^/ }
}

// "SUPER + SHIFT + Q" as a person reads it: "Super+Shift+Q".
function keyLabel(keys) {
  return keys.map(function(key) {
    return String(key).split("+").map(function(part) {
      part = part.trim()
      return part.length > 1 ? part.charAt(0).toUpperCase() + part.slice(1).toLowerCase() : part.toUpperCase()
    }).join("+")
  }).join(" or ")
}

// One place per app, then a number for every other screen in use. An app that
// has no place of its own (bar: false) gets one while its screen is in use.
// `windows` has the screen and the window class of each. An app is open when it
// has a window, wherever that is: another program's window on its screen is not it.
function list(apps, windows, current) {
  var places = [], taken = {}
  apps.forEach(function(app) {
    var open = windows.some(function(w) { return app.windows.test(w.app) }), here = app.screen === current
    if (!app.always && !open && !here) return
    taken[app.screen] = true
    var key = keyLabel(app.keys)
    places.push({ key: "app:" + app.id, app: app.id, screen: app.screen, icon: app.icon, name: app.name, open: open, current: here,
                  tip: app.name + (key ? " (" + key + ")" : "") + (open ? "" : "\nClick to open it") })
  })
  var used = windows.map(function(w) { return w.screen })
  used.concat(current)
    .filter(function(id, i, all) { return id > 0 && !taken[id] && all.indexOf(id) === i })
    .sort(function(a, b) { return a - b })
    .forEach(function(id) {
      places.push({ key: "screen:" + id, app: "", screen: id, icon: String(id), name: "", open: used.indexOf(id) >= 0, current: id === current,
                    tip: "Screen " + id + (id < 10 ? " (Super+" + id + ")" : "") })
    })
  return places
}

// Fit the places, plus `extra` more buttons, into `room` pixels. Icons get
// narrower first; then names go; then closed apps, the last ones first (the
// Home menu still has them). Never wider than the room, whatever it holds.
// `widths` maps a name to its width with its padding.
function fit(places, room, extra, widths, narrow, wide) {
  var shown = places.slice()
  while ((shown.length + extra) * narrow > room) {
    var drop = -1
    for (var i = 0; i < shown.length; i++) if (!shown[i].current && (drop < 0 || !shown[i].open || shown[drop].open)) drop = i
    if (drop < 0) break
    shown.splice(drop, 1)
  }
  var count = shown.length + extra
  var widest = places.reduce(function(most, place) { return Math.max(most, place.name ? widths[place.name] || 0 : 0) }, 0)
  // Room for the widest name is kept free, so icons stay put as he moves about.
  var slot = Math.floor(Math.max(narrow, Math.min(wide, (room - widest) / count)))
  var left = room - slot * count
  var named = {}
  var candidates = shown.filter(function(p) { return p.current }).concat(shown.filter(function(p) { return p.open && !p.current }))
  candidates.forEach(function(place) {
    var width = place.name ? widths[place.name] || 0 : 0
    if (!width || width > left) return
    named[place.key] = width
    left -= width
  })
  return { slot: slot, shown: shown, named: named }
}

function luminance(c) {
  function part(v) { return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4) }
  return 0.2126 * part(c.r) + 0.7152 * part(c.g) + 0.0722 * part(c.b)
}

function contrast(a, b) {
  var x = luminance(a), y = luminance(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

function mix(a, b, share) {
  return { r: a.r + (b.r - a.r) * share, g: a.g + (b.g - a.g) * share, b: a.b + (b.b - a.b) * share }
}

// The text colour, faded towards the background as far as stays easy to read.
function faded(text, background) {
  for (var share = 0.45; share > 0; share -= 0.05) {
    var c = mix(text, background, share)
    if (contrast(c, background) >= 4.6) return c
  }
  return { r: text.r, g: text.g, b: text.b }
}

if (typeof module !== "undefined") module.exports = { readApps, keyLabel, list, fit, contrast, mix, faded }
