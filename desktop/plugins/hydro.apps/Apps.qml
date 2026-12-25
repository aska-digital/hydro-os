import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Places.js" as Places

// One place per app from apps.json, a number for any other screen in use, and
// a button to talk to Jarvis. Follows Hyprland's events; nothing is polled.
BarWidget {
  id: root
  moduleName: "hydro.apps"

  property var apps: []

  FileView {
    id: appsFile
    path: Quickshell.env("HOME") + "/.local/share/hydro/current/apps.json"
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: root.apps = Places.readApps(text())
    onLoadFailed: root.apps = []
  }

  // `current` is a link that moves when a new version is applied, which the
  // watch above cannot see. Applying also reloads Hyprland, so read it again then.
  Connections {
    target: Hyprland
    function onRawEvent(event) { if (event && event.name === "configreloaded") appsFile.reload() }
  }

  readonly property var window: root.QsWindow.window
  readonly property int currentScreen: {
    var monitor = root.window && root.window.screen ? Hyprland.monitorFor(root.window.screen) : null
    var workspace = (monitor && monitor.activeWorkspace) || Hyprland.focusedWorkspace
    return workspace ? workspace.id : -1
  }
  readonly property var windowCounts: {
    var counts = {}, list = Hyprland.workspaces ? Hyprland.workspaces.values : []
    for (var i = 0; i < list.length; i++) if (list[i] && list[i].toplevels) counts[list[i].id] = list[i].toplevels.values.length
    return counts
  }
  readonly property var places: Places.list(root.apps, root.windowCounts, root.currentScreen)

  // ---- Room. The clock sits in the middle of the bar, so the widget may run
  // from where it starts to the clock's left edge, less one lit indicator.
  FontMetrics { id: nameFont; font.family: root.bar ? root.bar.fontFamily : Style.font.family; font.pixelSize: Style.font.bodySmall }
  FontMetrics { id: clockFont; font.family: nameFont.font.family; font.pixelSize: Style.font.body }

  // Reading `height` makes these two follow the font; advanceWidth() alone does not.
  readonly property real centreWidth: {
    if (clockFont.height <= 0) return 0
    var layout = root.bar && root.bar.layoutConfig ? root.bar.layoutConfig : {}
    var centre = Array.isArray(layout.center) ? layout.center : []
    var width = 0
    for (var i = 0; i < centre.length; i++) {
      // The longest an English date gets: Wednesday 30 September, 12:00 PM.
      if (centre[i] && centre[i].id === "omarchy.clock")
        width += clockFont.advanceWidth(new Date(2026, 8, 30, 12, 0).toLocaleString(Qt.locale("en_US"), centre[i].format || "dddd HH:mm")) + Style.spaceReal(17)
      else width += Style.bar.iconSlot
    }
    return width
  }
  property real start: Style.space(80)
  function measureStart() { root.start = root.mapToItem(null, 0, 0).x }
  readonly property real room: (root.window ? root.window.width : 1280) / 2 - root.centreWidth / 2 - Style.bar.statusSlot - root.start

  // What moves the start (the theme's font, a widget before this one) also
  // changes this widget or comes at start-up; look again once it has settled.
  Component.onCompleted: { settle.start(); root.keepIndicatorsShut() }
  onImplicitWidthChanged: settle.restart()
  onWindowChanged: settle.restart()
  onBarChanged: { settle.restart(); root.keepIndicatorsShut() }
  Timer { id: settle; interval: 200; onTriggered: root.measureStart() }

  // Pointing at the left of the bar makes the indicators unfold over these
  // icons, so that is off. Home > Settings has the same switches.
  function keepIndicatorsShut() {
    if (root.bar && root.bar.setCenterHoverRevealSuppressed && !root.bar.centerHoverRevealSuppressed) root.bar.setCenterHoverRevealSuppressed(true)
  }
  Connections {
    target: root.bar
    ignoreUnknownSignals: true
    function onCenterHoverRevealSuppressedChanged() { Qt.callLater(root.keepIndicatorsShut) }
  }
  Component.onDestruction: if (root.bar && root.bar.setCenterHoverRevealSuppressed) root.bar.setCenterHoverRevealSuppressed(false)

  readonly property int nameGap: Style.space(5)
  readonly property var nameWidths: {
    var widths = {}
    if (nameFont.height <= 0) return widths
    for (var i = 0; i < root.apps.length; i++)
      widths[root.apps[i].name] = Math.ceil(nameFont.advanceWidth(root.apps[i].name)) + root.nameGap
    return widths
  }
  readonly property var layout: Places.fit(root.places, root.vertical ? 10000 : root.room, 1, root.vertical ? {} : root.nameWidths,
                                           Style.space(16.5), Style.bar.iconSlot)

  // ---- Colours, from the theme. Closed apps are fainter, never below 4.5:1.
  readonly property color text: root.bar ? root.bar.barForeground : Commons.Color.foreground
  readonly property color back: Commons.Color.background
  readonly property color faint: {
    // Behind a clear bar is the wallpaper, which could be anything: stay at full strength.
    if (root.bar && root.bar.transparent) return root.text
    var c = Places.faded(root.text, root.back)
    return Qt.rgba(c.r, c.g, c.b, 1)
  }
  readonly property color pill: Qt.tint(root.back, Util.alpha(Commons.Color.accent, 0.18))
  readonly property color accent: Places.contrast(Commons.Color.accent, root.pill) >= 4.5 ? Commons.Color.accent : root.text

  function go(place) {
    if (!root.bar || !place) return
    if (place.app) root.bar.run("hydro open " + Util.shellQuote(place.app))
    else root.bar.run("hyprctl dispatch " + Util.shellQuote("hl.dsp.focus({ workspace = \"" + place.screen + "\" })"))
  }

  implicitWidth: grid.implicitWidth
  implicitHeight: grid.implicitHeight

  Grid {
    id: grid
    columns: root.vertical ? 1 : root.layout.shown.length + 1

    Repeater {
      // Keys, not places: a button is kept, not rebuilt, when only its state changes.
      model: ScriptModel { values: root.layout.shown.map(function(place) { return place.key }) }

      WidgetButton {
        id: button
        required property string modelData
        readonly property var place: {
          var shown = root.layout.shown
          for (var i = 0; i < shown.length; i++) if (shown[i].key === modelData) return shown[i]
          return { key: "", app: "", screen: 0, icon: "", name: "", open: false, current: false, tip: "" }
        }
        readonly property real nameWidth: root.layout.named[place.key] || 0
        readonly property color ink: place.current ? root.accent : place.open ? root.text : root.faint

        bar: root.bar
        labelVisible: false
        hasVisualContent: true
        tooltipText: place.tip
        fixedWidth: root.vertical ? root.barSize : root.layout.slot + nameWidth
        fixedHeight: root.vertical ? Style.bar.iconSlot : root.barSize
        onPressed: root.go(place)

        Rectangle {
          visible: button.place.current
          anchors.fill: parent
          anchors.topMargin: Style.space(3)
          anchors.bottomMargin: Style.space(3)
          radius: Style.space(5)
          color: root.pill
        }
        OpticalGlyph {
          id: glyph
          width: root.vertical ? parent.width : root.layout.slot
          height: parent.height
          text: button.place.icon
          fontFamily: nameFont.font.family
          fontSize: Style.bar.iconFont
          paintedSize: button.place.app ? Style.bar.iconSize : Style.space(9)
          color: button.ink
        }
        Text {
          visible: button.nameWidth > 0
          x: root.layout.slot - Style.space(1)
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: button.place.name
          color: button.ink
          font: nameFont.font
          renderType: Text.NativeRendering
        }
        // Open: a line under the icon, so the state does not rest on colour alone.
        Rectangle {
          visible: button.place.open
          x: (glyph.width - width) / 2
          y: parent.height - Style.space(5)
          width: Style.space(8)
          height: Style.space(2)
          radius: height / 2
          color: button.ink
        }
      }
    }

    BarIconButton {
      bar: root.bar
      text: "󰍬"
      foreground: root.accent
      slotSize: root.vertical ? Style.bar.iconSlot : root.layout.slot
      tooltipText: "Talk to Jarvis: click, speak, click again\n(or hold Caps Lock while you speak)"
      onPressed: if (root.bar) root.bar.run("jarvis-ptt toggle")
    }
  }
}
