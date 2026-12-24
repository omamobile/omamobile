// SPDX-License-Identifier: MIT
// An on/off switch in the Settings style: a track that fills with the accent when on, and a knob. Text, if any,
// sits to its left; pages usually put their own label beside it and leave text empty.
import QtQuick
import QtQuick.Templates as T
import "."
T.Switch {
    id: control
    implicitWidth: Math.max(implicitContentWidth + leftPadding + rightPadding + (text ? spacing : 0) + implicitIndicatorWidth,
                            implicitIndicatorWidth + leftPadding + rightPadding)
    implicitHeight: Math.max(48, implicitContentHeight + topPadding + bottomPadding, implicitIndicatorHeight + topPadding + bottomPadding)
    padding: 6
    spacing: 12
    hoverEnabled: true
    font.family: SettingsStyle.fontFamily
    font.pixelSize: SettingsStyle.fontPx(15)
    indicator: Rectangle {
        implicitWidth: 52; implicitHeight: 30
        x: control.width - width - control.rightPadding
        y: control.topPadding + (control.availableHeight - height) / 2
        radius: SettingsStyle.radius(width, height)
        color: control.checked ? SettingsStyle.accent : SettingsStyle.fill(control.down ? "pressed" : control.hovered ? "hover-cursor" : "normal")
        border.color: SettingsStyle.border(control.activeFocus ? "focus" : "normal")
        border.width: control.checked && !control.activeFocus ? 0 : 1
        opacity: control.enabled ? 1 : .5
        Rectangle {
            width: 22; height: 22
            x: control.checked ? parent.width - width - 4 : 4
            anchors.verticalCenter: parent.verticalCenter
            radius: SettingsStyle.radius(width, height)
            color: control.checked ? SettingsStyle.background : SettingsStyle.foreground
        }
    }
    contentItem: Text {
        rightPadding: control.text ? control.indicator.width + control.spacing : 0
        text: control.text; font: control.font
        color: control.enabled ? SettingsStyle.foreground : SettingsStyle.disabledForeground
        verticalAlignment: Text.AlignVCenter; wrapMode: Text.Wrap; textFormat: Text.PlainText
    }
}
