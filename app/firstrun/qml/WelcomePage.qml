// The welcome of the first sign-in: one page. The desktop style is picked on
// its picture, everything else is a line with the button that opens it.
import QtQuick
import org.raye.setup
import org.raye.ui

import "words.js" as W

Rectangle {
    id: page
    objectName: "welcomePage"

    // rayeshellrc [Appearance] Look as saved: "windows11", "windows10" or "windows7"
    property string look: "windows11"
    property string error: ""

    signal appWanted(string app, var args)
    signal lookWanted(string look)
    signal linkWanted(url url)
    signal finished()

    readonly property int side: width >= 900 ? 48 : 24
    // the height that shows everything without scrolling
    readonly property real wantedHeight: column.implicitHeight + fullPicture - pictureHeight
                                         + column.y + footer.height + 16

    // the whole screen in the picture, or on a low window only its bottom
    // part, so the names under the pictures are seen without scrolling
    readonly property real fullPicture: Math.round(looks.cardWidth * 0.625)
    readonly property real pictureHeight: Math.min(fullPicture, Math.max(120, sheet.height - column.y - looks.y - 24 - wordsHeight))
    readonly property real wordsHeight: {
        let most = 0
        for (let i = 0; i < styles.count; ++i)
            most = Math.max(most, styles.itemAt(i)?.wordsHeight ?? 0)
        return most
    }

    // every button of the right column is as wide as the longest text needs
    readonly property real buttonWidth: {
        let widest = closeButton.implicitWidth
        for (let i = 0; i < places.count; ++i)
            widest = Math.max(widest, places.itemAt(i)?.wanted ?? 0)
        return Math.ceil(widest)
    }

    color: Tokens.bgBase

    Flickable {
        id: sheet
        objectName: "sheet"
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: footer.top }
        contentHeight: column.y + column.implicitHeight + 16
        clip: true
        boundsBehavior: Flickable.StopAtBounds

        // what the keyboard reaches is brought into view
        function show(item) {
            const top = item.mapToItem(contentItem, 0, 0).y
            contentY = Math.max(0, Math.min(Math.max(contentY, top + item.height + 16 - height), top - 16))
        }

        Column {
            id: column
            x: page.side
            y: 32
            width: sheet.width - 2 * page.side

            Text {
                objectName: "welcomeTitle"
                width: parent.width
                text: W.t(Theme.language, "sheetHeading")
                font: Theme.title
                color: Tokens.textPrimary
                wrapMode: Text.WordWrap
                Accessible.role: Accessible.Heading
            }
            Text {
                width: parent.width
                topPadding: 4
                text: W.t(Theme.language, "sheetBody")
                font: Tokens.body
                color: Tokens.textSecondary
                wrapMode: Text.WordWrap
            }
            Text {
                width: parent.width
                topPadding: 24
                bottomPadding: 12
                text: W.t(Theme.language, "lookHeading")
                font: Tokens.bodyStrong
                color: Tokens.textPrimary
                wrapMode: Text.WordWrap
            }

            Row {
                id: looks
                width: parent.width
                spacing: 24
                readonly property real cardWidth: Math.floor((width - (styles.count - 1) * spacing) / Math.max(1, styles.count))

                Repeater {
                    id: styles
                    // the names are the same in every language
                    model: [
                        { look: "windows11", name: "lookWindows11", title: "Raye", line: "lookEleven" },
                        { look: "windows10", name: "lookWindows10", title: "Tiles", line: "lookTen" },
                        { look: "windows7", name: "lookWindows7", title: "Glass", line: "lookSeven" }
                    ]
                    LookPicture {
                        objectName: modelData.name
                        look: modelData.look
                        text: modelData.title
                        line: W.t(Theme.language, modelData.line)
                        width: looks.cardWidth
                        pictureHeight: page.pictureHeight
                        checked: page.look === modelData.look
                        onClicked: {
                            page.lookWanted(modelData.look)
                            checked = Qt.binding(() => page.look === modelData.look)
                        }
                        onVisualFocusChanged: if (visualFocus) sheet.show(this)
                    }
                }
            }

            Item { width: 1; height: 20 }

            Repeater {
                id: places
                model: [
                    { name: "Drivers", heading: "driversHeading", line: "driversLine", button: "openSettings", app: "raye-settings", args: ["update/drivers"] },
                    { name: "Updates", heading: "updatesHeading", line: "updatesLine", button: "openSettings", app: "raye-settings", args: ["update"] },
                    { name: "Apps", heading: "appsHeading", line: "appsLine", button: "openStore", app: "raye-store", args: [] },
                    { name: "Account", heading: "accountHeading", line: "accountLine", button: "openSettings", app: "raye-settings", args: ["accounts/raye-account"] }
                ]

                Item {
                    readonly property real wanted: button.implicitWidth
                    width: column.width
                    height: Math.max(48, Math.max(heading.implicitHeight, line.implicitHeight) + 16)

                    Rectangle {
                        width: parent.width
                        height: 1
                        color: Tokens.strokeDivider
                    }
                    Text {
                        id: heading
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.round(parent.width * 0.22)
                        text: W.t(Theme.language, modelData.heading)
                        font: Tokens.bodyStrong
                        color: Tokens.textPrimary
                        wrapMode: Text.WordWrap
                    }
                    Text {
                        id: line
                        objectName: "line" + modelData.name
                        anchors { left: heading.right; leftMargin: 16; right: button.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
                        text: W.t(Theme.language, modelData.line)
                        font: Tokens.body
                        color: Tokens.textSecondary
                        wrapMode: Text.WordWrap
                    }
                    AccentButton {
                        id: button
                        objectName: "open" + modelData.name
                        width: page.buttonWidth
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        accent: false
                        text: W.t(Theme.language, modelData.button)
                        // three buttons say "Open Settings": a reader says which one this is
                        Accessible.name: text + ", " + heading.text
                        Accessible.description: line.text
                        onClicked: page.appWanted(modelData.app, modelData.args)
                        onVisualFocusChanged: if (visualFocus) sheet.show(this)
                    }
                }
            }
        }
    }

    // how far down the page is, only when it scrolls
    Rectangle {
        objectName: "scrollMark"
        anchors { right: parent.right; rightMargin: 8 }
        visible: sheet.contentHeight > sheet.height
        y: sheet.visibleArea.yPosition * sheet.height
        width: 4
        height: sheet.visibleArea.heightRatio * sheet.height
        radius: 2
        color: Tokens.strokeStrong
    }

    // where the page goes on below the window
    Rectangle {
        anchors { left: parent.left; right: parent.right; bottom: footer.top }
        visible: sheet.contentHeight > sheet.height
        height: 1
        color: Tokens.strokeDivider
    }

    Item {
        id: footer
        objectName: "footer"
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 72

        Text {
            objectName: "errorLine"
            anchors { left: parent.left; leftMargin: page.side; right: closeButton.left; rightMargin: 16; verticalCenter: parent.verticalCenter }
            visible: page.error !== ""
            text: page.error !== "" ? W.t(Theme.language, page.error) : ""
            font: Tokens.body
            color: Tokens.statusCritical
            wrapMode: Text.WordWrap
            Accessible.role: Accessible.AlertMessage
        }

        Row {
            // the text of a link starts 2 px inside it
            anchors { left: parent.left; leftMargin: page.side - 2; verticalCenter: parent.verticalCenter }
            visible: page.error === ""
            spacing: 24
            Repeater {
                model: [
                    { label: "helpHandbook", url: "https://github.com/Raye-Linux/handbook" },
                    { label: "helpDiscord", url: "https://discord.gg/rayelinux" }
                ]
                LinkButton {
                    text: W.t(Theme.language, modelData.label)
                    onClicked: page.linkWanted(modelData.url)
                }
            }
        }

        AccentButton {
            id: closeButton
            objectName: "closeButton"
            width: page.buttonWidth
            anchors { right: parent.right; rightMargin: page.side; verticalCenter: parent.verticalCenter }
            text: W.t(Theme.language, "closeWelcome")
            onClicked: page.finished()
        }
    }
}
