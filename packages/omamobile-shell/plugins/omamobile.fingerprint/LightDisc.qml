// SPDX-License-Identifier: MIT
import QtQuick
import QtQuick.Shapes

// The light over an optical sensor whose panel cannot light it itself (no
// LHBM): a disc of one colour whose edge fades out over FEATHER px, as the
// OnePlus 7T Pro's stock pressed disc (SensorModel.light()). Centred on
// (cx, cy) of its parent.
Shape {
  id: disc

  property real cx: 0
  property real cy: 0
  property real radius: 0
  property real feather: 0
  property color color: "white"

  x: cx - radius
  y: cy - radius
  width: Math.max(1, radius * 2)
  height: width
  antialiasing: true

  ShapePath {
    strokeWidth: -1
    strokeColor: "transparent"
    fillGradient: RadialGradient {
      centerX: disc.radius
      centerY: disc.radius
      centerRadius: disc.radius
      focalX: disc.radius
      focalY: disc.radius
      GradientStop { position: 0; color: disc.color }
      GradientStop {
        position: disc.radius > 0 ? Math.max(0, 1 - disc.feather / disc.radius) : 0
        color: disc.color
      }
      GradientStop { position: 1; color: disc.feather > 0 ? Qt.rgba(disc.color.r, disc.color.g, disc.color.b, 0) : disc.color }
    }
    PathAngleArc {
      centerX: disc.radius
      centerY: disc.radius
      radiusX: disc.radius
      radiusY: disc.radius
      startAngle: 0
      sweepAngle: 360
    }
  }
}
