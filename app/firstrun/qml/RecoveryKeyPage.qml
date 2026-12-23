// "Save your recovery key": the first page of the welcome after the first
// sign-in, and the first Raye window a person sees on an encrypted install.
//
// What this page replaces, and why it is not a dialog box. Until
// 2026-11-06 the installer's encryption job left a kdialog --msgbox in
// ~/.config/autostart whenever /usr/bin/raye-first-run was not there --
// which was always, because this app had never been written. So the first
// window after installing Raye was a QtWidgets message box carrying the 48
// digits that open the disk: nothing to copy with, nothing to keep it in,
// and no Raye look, because kdialog cannot load org.raye.setup at all.
//
// The page shows the key the way it is written down, offers a way to copy
// it and a way to keep a copy, says in one sentence what it is for, and
// only then lets Done through. Esc leaves it for the next sign-in.
//
// It takes its key as a property and reports what it wants done through
// signals: no file touched here, so tests drive it with a fake key.
import QtQuick
import org.raye.setup

import "words.js" as W

FocusScope {
    id: page

    // The recovery key as the installer writes it: eight groups of six
    // digits joined by "-". Empty until the app hands it over.
    property string key: ""

    // What was last handed to the clipboard, for the test.
    property string handedToClipboard: ""

    // Asked for by the buttons; the app does the file work.
    signal copyWanted()
    signal saveWanted()
    // the person says the key is written down, and is finished with the page
    signal finished()
    // "not now": the page comes back at the next sign-in
    signal postponed()

    // "en" or "fr". Theme follows the locale; the app can pin it.
    property string lang: Theme.language

    // a small screen, or large text: no picture and no card, the words need the room
    readonly property bool tight: width < 1000 || height < 640

    // the four buttons are as wide as the longest text needs
    readonly property real buttonWidth: Math.ceil(Math.max(copyButton.implicitWidth, saveButton.implicitWidth,
                                                           laterButton.implicitWidth, doneButton.implicitWidth))

    focus: true
    Keys.onEscapePressed: page.postponed()

    SetupFrame {
        id: frame
        anchors.fill: parent
        illustration: "key"
        card: !page.tight
        leftRatio: page.tight ? 0 : 0.45

        // scrolls when even that is too small; Later and Done stay in view
        Flickable {
            id: sheet
            objectName: "keySheet"
            anchors { left: parent.left; right: parent.right; top: parent.top; bottom: actions.top; bottomMargin: 16 }
            contentHeight: column.implicitHeight
            interactive: contentHeight > height
            clip: interactive
            boundsBehavior: Flickable.StopAtBounds

            // what the keyboard reaches is brought into view
            function show(item) {
                const top = item.mapToItem(contentItem, 0, 0).y
                contentY = Math.max(0, Math.min(Math.max(contentY, top + item.height - height), top))
            }

            Column {
                id: column
                width: sheet.width
                spacing: page.tight ? 12 : 20

                Text {
                    objectName: "title"
                    width: parent.width
                    // the large title only where its longest word has the room
                    font: largeTitle.contentWidth <= width ? largeTitle.font : Theme.title
                    color: Theme.textPrimary
                    wrapMode: Text.WordWrap
                    text: W.t(page.lang, "heading")

                    Text {
                        id: largeTitle
                        visible: false
                        width: parent.width
                        font: Theme.titleFor(page.width)
                        wrapMode: Text.WordWrap
                        text: parent.text
                    }
                }

                Text {
                    objectName: "why"
                    width: parent.width
                    font: Theme.body
                    color: Theme.textSecondary
                    wrapMode: Text.WordWrap
                    lineHeight: 1.35
                    text: W.t(page.lang, "why")
                }

                // Selectable, so the key can be read out, picked with the
                // mouse and copied by the Copy button below.
                Rectangle {
                    width: parent.width
                    height: digits.implicitHeight + 32
                    radius: Theme.radiusControl
                    color: Theme.controlFill
                    border.width: 1
                    border.color: Theme.controlStroke

                    // whole groups on a line, four when there is room: figures
                    // of one width, or a line ends in the middle of a group
                    TextMetrics {
                        id: group
                        font: digits.font
                        text: "000000-"
                    }
                    TextEdit {
                        id: digits
                        objectName: "keyText"
                        anchors.centerIn: parent
                        width: Math.ceil(group.advanceWidth * (parent.width - 32 >= group.advanceWidth * 4 ? 4 : 2)) + 1
                        readOnly: true
                        selectByMouse: true
                        wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
                        horizontalAlignment: TextEdit.AlignHCenter
                        font: Qt.font({ family: Theme.subtitle.family, pixelSize: Theme.subtitle.pixelSize,
                                        weight: Theme.subtitle.weight, features: { "tnum": 1 } })
                        color: Theme.textPrimary
                        selectionColor: Theme.accent
                        selectedTextColor: Theme.textOnAccent
                        text: page.key
                        Accessible.role: Accessible.StaticText
                        Accessible.name: W.t(page.lang, "heading")
                        // a pause after each group
                        Accessible.description: page.key.split("-").join(", ")
                    }
                }

                Row {
                    spacing: 8
                    SubtleButton {
                        id: copyButton
                        objectName: "copyButton"
                        width: page.buttonWidth
                        onVisualFocusChanged: if (visualFocus) sheet.show(this)
                        text: copied.running ? W.t(page.lang, "copied") : W.t(page.lang, "copy")
                        onClicked: {
                            digits.selectAll()
                            digits.copy()
                            digits.deselect()
                            page.handedToClipboard = digits.text
                            copied.restart()
                            page.copyWanted()
                        }
                        Timer { id: copied; interval: 1500 }
                    }
                    SubtleButton {
                        id: saveButton
                        objectName: "saveButton"
                        width: page.buttonWidth
                        onVisualFocusChanged: if (visualFocus) sheet.show(this)
                        text: W.t(page.lang, "save")
                        onClicked: page.saveWanted()
                    }
                }

                CheckBox {
                    id: box
                    objectName: "savedCheck"
                    width: Math.min(implicitWidth, parent.width)
                    onVisualFocusChanged: if (visualFocus) sheet.show(this)
                    text: W.t(page.lang, "savedBox")
                }
            }
        }

        // Done is a binding on the box, not a handler: AbstractButton's
        // toggle() does not emit toggled(), so anything driven by
        // onToggled can be switched on without the button noticing.
        Row {
            id: actions
            anchors { right: frame.pagePane.right; bottom: frame.pagePane.bottom }
            spacing: 8
            SubtleButton {
                id: laterButton
                objectName: "laterButton"
                width: page.buttonWidth
                text: W.t(page.lang, "later")
                onClicked: page.postponed()
            }
            PrimaryButton {
                id: doneButton
                objectName: "doneButton"
                width: page.buttonWidth
                text: W.t(page.lang, "done")
                enabled: box.checked
                onClicked: page.finished()
            }
        }
    }
}
