// SPDX-License-Identifier: MIT
// A horizontal slider in the Settings style: the part of the track up to the handle in the accent colour.
// The whole control is at least 48 px tall, so the track is easy to hit with a finger.
import QtQuick
import QtQuick.Templates as T
import "."
T.Slider {
    id: control
    implicitWidth: Math.max(implicitBackgroundWidth + leftInset + rightInset, implicitHandleWidth + leftPadding + rightPadding)
    implicitHeight: Math.max(48, implicitHandleHeight + topPadding + bottomPadding)
    padding: 10
    hoverEnabled: true
    background: Rectangle {
        x: control.leftPadding
        y: control.topPadding + (control.availableHeight - height) / 2
        implicitWidth: 200; implicitHeight: 6
        width: control.availableWidth; height: implicitHeight
        radius: SettingsStyle.radius(width, height)
        color: SettingsStyle.fill("selected")
        opacity: control.enabled ? 1 : .5
        Rectangle {
            width: control.visualPosition * parent.width; height: parent.height
            radius: parent.radius
            color: SettingsStyle.accent
        }
    }
    handle: Rectangle {
        x: control.leftPadding + control.visualPosition * (control.availableWidth - width)
        y: control.topPadding + (control.availableHeight - height) / 2
        implicitWidth: 28; implicitHeight: 28
        radius: SettingsStyle.radius(width, height)
        color: control.enabled ? SettingsStyle.foreground : SettingsStyle.disabledForeground
        border.color: SettingsStyle.border("focus")
        border.width: control.activeFocus || control.pressed ? 2 : 0
    }
}
