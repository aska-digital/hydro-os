import QtQuick
import Quickshell
import Quickshell.Hyprland
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "plugins/hydro.home" as H
import "plugins/hydro.apps" as A

// The two widgets in a stand-in bar, drawn off screen. Prints what they show.
ShellRoot {
  id: shell
  property var ran: []

  // The very object the shell hands to a plugin, wired to notes instead of actions.
  PluginBarApi {
    id: fakeBar
    pluginId: "hydro.apps"
    moduleName: "hydro.apps"
    barForeground: Commons.Color.foreground
    foreground: Commons.Color.foreground
    background: Commons.Color.background
    fontFamily: Style.font.family
    vertical: Quickshell.env("BAR_VERTICAL") === "1"
    barSize: Style.bar.sizeHorizontal
    layoutConfig: ({ center: [{ id: "omarchy.clock", format: "dddd d MMMM   h:mm AP" }], centerBegin: [{ id: "omarchy.indicators" }] })
    _setCenterHoverRevealSuppressed: function(value) { _centerHoverRevealSuppressed = value }
    _run: function(command) { shell.ran = shell.ran.concat([command]) }
  }

  FloatingWindow {
    id: win
    implicitWidth: Number(Quickshell.env("BAR_WIDTH") || 1280)
    implicitHeight: Style.bar.sizeHorizontal
    color: Commons.Color.background

    Item {
      id: strip
      width: parent.width
      height: Style.bar.sizeHorizontal
      Rectangle { anchors.fill: parent; color: Commons.Color.background }
      Row {
        x: Style.space(8)
        H.Home { id: home; bar: fakeBar }
        A.Apps { id: apps; bar: fakeBar }
      }
      Text {
        id: clock
        anchors.centerIn: parent
        text: "Wednesday 30 September   12:00 PM"
        color: Commons.Color.foreground
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
    }
  }

  function buttons() {
    var out = []
    function walk(item) {
      if (!item) return
      if (item.tooltipText !== undefined && item.triggerPress) { out.push(item); return }
      for (var i = 0; i < item.children.length; i++) walk(item.children[i])
    }
    walk(home); walk(apps)
    return out
  }

  function report() {
    var all = buttons()
    all.forEach(function(b) { b.triggerPress(Qt.LeftButton) })
    console.log("REPORT " + JSON.stringify({
      end: apps.mapToItem(null, apps.width, 0).x, clock: clock.x, height: apps.height, lamp: Style.bar.statusSlot, room: apps.room, slot: apps.layout.slot,
      places: apps.layout.shown.map(function(p) { return { key: p.key, open: p.open, current: p.current, name: !!apps.layout.named[p.key] } }),
      ran: shell.ran, suppressed: fakeBar.centerHoverRevealSuppressed
    }))
    shell.ran = []
  }

  Timer {
    interval: 900; running: true
    onTriggered: {
      shell.report()
      var shot = Quickshell.env("BAR_SHOT")
      if (!shot || !strip.grabToImage(function(r) { r.saveToFile(shot); Qt.quit() }, Qt.size(strip.width * 2, strip.height * 2))) Qt.quit()
    }
  }
}
