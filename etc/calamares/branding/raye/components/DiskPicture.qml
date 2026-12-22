// The kind of disk, drawn in lines on a 28 px grid: a PC with its disk, a USB
// stick, an outside disk on its cable, a memory card, or a disk with a "?".
import QtQuick
import org.raye.setup

Item {
    id: pic
    property string where: ""
    property color color: "white"
    readonly property bool stick: where === "usb-stick"
    readonly property bool outside: where === "usb-disk"
    readonly property bool card: where === "card"
    readonly property bool inside: where === "inside"
    implicitWidth: 28
    implicitHeight: 28
    Accessible.ignored: true

    component Line: Rectangle {
        color: "transparent"
        border.color: pic.color
        border.width: 1.5
        antialiasing: true
    }

    // the PC, and the disk in it
    Line { visible: pic.inside; x: 5; y: 1; width: 18; height: 26; radius: 3 }
    Line { visible: pic.inside; x: 9; y: 15; width: 10; height: 7; radius: 1.5; color: Qt.alpha(pic.color, 0.35) }
    Rectangle { visible: pic.inside; x: 9; y: 6; width: 10; height: 1.5; color: pic.color }

    // the stick: its plug, then its body
    Line { visible: pic.stick; x: 10; y: 1; width: 8; height: 8 }
    Line { visible: pic.stick; x: 7; y: 8; width: 14; height: 19; radius: 3; color: Qt.alpha(pic.color, 0.2) }

    // the outside disk and its cable
    Line { visible: pic.outside; x: 3; y: 11; width: 22; height: 15; radius: 3; color: Qt.alpha(pic.color, 0.2) }
    Rectangle { visible: pic.outside; x: 13; y: 1; width: 2; height: 10; color: pic.color }
    Rectangle { visible: pic.outside; x: 19; y: 20; width: 3; height: 3; radius: 1.5; color: pic.color }

    // the card and its contacts
    Line { visible: pic.card; x: 6; y: 3; width: 16; height: 22; radius: 2.5; color: Qt.alpha(pic.color, 0.2) }
    Repeater {
        model: pic.card ? 3 : 0
        Rectangle { required property int index; x: 10 + index * 3.5; y: 6; width: 1.5; height: 5; color: pic.color }
    }

    // nobody knows
    Line { visible: !pic.inside && !pic.stick && !pic.outside && !pic.card; x: 3; y: 4; width: 22; height: 20; radius: 3 }
    Text {
        visible: !pic.inside && !pic.stick && !pic.outside && !pic.card
        anchors.centerIn: parent
        text: "?"
        font: Theme.bodyStrong
        color: pic.color
    }
}
