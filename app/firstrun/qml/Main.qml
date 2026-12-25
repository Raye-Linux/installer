// The first sign-in window. Keeper handles the files and starts other apps.
import QtQuick
import QtQuick.Window
import QtQuick.Dialogs
import org.raye.setup
import org.raye.ui

import "words.js" as W

Window {
    id: window

    required property var keeper
    property string recoveryKey: ""
    property bool recoveryPending: recoveryKey !== ""
    property string errorKey: ""

    // The recovery key is drawn at night like Setup; the welcome is light or
    // dark like the desktop behind it.
    readonly property bool dark: recoveryPending || Tokens._scheme.night
    Binding {
        target: Tokens
        property: "forceMode"
        value: window.dark ? "night" : "day"
    }

    // The recovery key takes the screen. The welcome is a window like any
    // other, so the desktop behind it shows the style that was picked.
    visibility: recoveryPending ? Window.FullScreen : Window.Windowed
    width: Math.min(944, Screen.desktopAvailableWidth - 48)
    height: Math.min(welcome.wantedHeight, Screen.desktopAvailableHeight - 64)
    minimumWidth: 640
    minimumHeight: 400
    color: Theme.backgroundTop
    title: W.t(Theme.language, recoveryPending ? "heading" : "welcomeHeading")

    // Closing is enough to be done with it, with the button or the window's
    // own X. When that cannot be written the page says so once; the second
    // time it closes anyway, and comes back at the next sign-in.
    property bool closeRefused: false
    onClosing: event => {
        if (recoveryPending || closeRefused || keeper.markWelcomeDone())
            return
        closeRefused = true
        errorKey = "welcomeSaveError"
        event.accepted = false
    }

    RecoveryKeyPage {
        id: page
        anchors.fill: parent
        visible: window.recoveryPending
        key: window.recoveryKey

        onSaveWanted: save.open()
        onFinished: {
            if (window.keeper.markSaved()) {
                window.recoveryPending = false
                window.recoveryKey = ""
                window.errorKey = ""
            } else {
                window.errorKey = "welcomeSaveError"
            }
        }
        onPostponed: window.close()
    }

    WelcomePage {
        id: welcome
        anchors.fill: parent
        error: window.errorKey
        visible: !window.recoveryPending
        look: window.keeper.currentLook()
        onLookWanted: (wanted) => {
            const saved = window.keeper.setLook(wanted)
            window.errorKey = saved ? "" : "welcomeSaveError"
            look = window.keeper.currentLook()
        }
        onFinished: window.close()
        onAppWanted: (app, args) => {
            window.errorKey = window.keeper.openApp(app, args) ? "" : "welcomeOpenError"
        }
        onLinkWanted: url => {
            window.errorKey = Qt.openUrlExternally(url) ? "" : "welcomeOpenError"
        }
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 22
        visible: window.recoveryPending && window.errorKey !== ""
        color: Theme.textPrimary
        font: Theme.body
        text: W.t(Theme.language, window.errorKey)
    }

    FileDialog {
        id: save
        title: W.t(page.lang, "save")
        fileMode: FileDialog.SaveFile
        currentFolder: window.keeper.documentsFolder()
        selectedFile: window.keeper.documentsFolder() + "/" + window.keeper.suggestedName()
        nameFilters: [W.t(page.lang, "fileKind")]
        defaultSuffix: "txt"
        onAccepted: {
            const saved = window.keeper.saveCopy(selectedFile, page.key, W.t(page.lang, "why"))
            window.errorKey = saved ? "" : "copySaveError"
        }
    }
}
