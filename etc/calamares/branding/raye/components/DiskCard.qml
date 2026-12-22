// One disk of the disk page: its picture, where it is in plain words, its
// name and size, and what is on it. Greyed when it can't be picked.
import QtQuick
import QtQuick.Layouts
import org.raye.setup

import "DiskLogic.js" as Logic

RowLayout {
    id: row
    property var disk
    property var disks: []
    property string lang
    property bool chosen: false
    signal picked()

    Layout.fillWidth: true
    spacing: 10

    DiskPicture {
        Layout.alignment: Qt.AlignVCenter
        where: row.disk.where || ""
        color: row.chosen ? Theme.accent : Theme.textSecondary
        opacity: card.enabled ? 1 : 0.5
    }
    ChoiceCard {
        id: card
        objectName: "disk:" + row.disk.node
        Layout.fillWidth: true
        padding: 10
        enabled: !row.disk.blocked
        checkable: true
        autoExclusive: false
        showRadio: enabled
        explains: true
        checked: row.chosen
        title: Logic.whereTitle(row.disk, row.lang)
        description: Logic.cardText(row.disk, row.disks, row.lang)
        Accessible.name: title + ". " + description.replace(/\n/g, ". ")
        onClicked: {
            checked = Qt.binding(() => row.chosen)
            if (!row.chosen)
                row.picked()
        }
    }
}
