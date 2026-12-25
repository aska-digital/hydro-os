import QtQuick
import qs.Commons
import qs.Ui

// The button at the top left. It opens the same menu as Super+Space.
BarWidget {
  id: root
  moduleName: "hydro.home"

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.vertical ? "󰋜" : "󰋜 Home"
    horizontalMargin: 6
    tooltipText: "Everything this computer can do (Super+Space)"
    onPressed: if (root.bar) root.bar.run("omarchy-menu toggle home")
  }
}
