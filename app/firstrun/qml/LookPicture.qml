// One desktop style: a real picture of it, its name, a line that says how it
// differs, and the round mark of the one in use. Click, Space or Enter picks it.
import QtQuick
import org.raye.ui

AccentButton {
    id: control

    property string look
    property string line
    readonly property real wordsHeight: label.implicitHeight + 2 + lineText.implicitHeight
    property real pictureHeight: 220

    checkable: true
    padding: 0
    topPadding: 0
    bottomPadding: 0
    leftPadding: 0
    rightPadding: 0
    implicitHeight: pictureHeight + 8 + wordsHeight
    background: null

    Accessible.role: Accessible.RadioButton
    Accessible.checkable: true
    Accessible.description: line
    Accessible.checked: checked

    contentItem: Item {
        Rectangle {
            id: frame
            width: parent.width
            height: control.pictureHeight
            radius: Tokens.radiusControl
            color: Tokens.bgSecondary
            border.width: control.checked ? 2 : 1
            border.color: control.checked ? Tokens.accent
                        : control.hovered ? Tokens.strokeStrong : Tokens.strokeControl

            // the whole screen: Start and the taskbar are what differs
            Image {
                objectName: "picture"
                anchors.fill: parent
                anchors.margins: 2
                source: "pictures/" + control.look + (Tokens.night ? "-night" : "-day") + ".jpg"
                fillMode: Image.PreserveAspectCrop
                verticalAlignment: Image.AlignBottom
                sourceSize.width: 1280
                smooth: true
                mipmap: true
            }
        }

        Rectangle {
            id: mark
            anchors.verticalCenter: label.verticalCenter
            width: 16
            height: 16
            radius: 8
            color: control.checked ? Tokens.accent : "transparent"
            border.width: control.checked ? 0 : 1
            border.color: Tokens.strokeStrong
            Rectangle {
                anchors.centerIn: parent
                visible: control.checked
                width: 6
                height: 6
                radius: 3
                color: Tokens.textOnAccent
            }
        }

        Text {
            id: label
            anchors { left: mark.right; leftMargin: 8; right: parent.right; top: frame.bottom; topMargin: 8 }
            text: control.text
            font: control.font
            color: Tokens.textPrimary
            wrapMode: Text.WordWrap
        }
        Text {
            id: lineText
            objectName: "line"
            anchors { left: label.left; right: parent.right; top: label.bottom; topMargin: 2 }
            text: control.line
            font: Tokens.caption
            color: Tokens.textSecondary
            wrapMode: Text.WordWrap
        }

        FocusRing {
            anchors.fill: frame
            target: control
            radius: Tokens.radiusControl
        }
    }
}
