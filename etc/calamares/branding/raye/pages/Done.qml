// Raye Setup, the last page: "Raye is installed", and the PC restarts by
// itself after a short countdown (Restart now does it at once), like
// Windows setup. With Secure Boot on, the restart shows the firmware's
// blue screen to enroll the Raye key (raye-setup-kernel): the page then
// shows the code and the steps, and waits for Restart now. If the install failed: what
// happened, what became of the disk, what to do, and the one button that
// does it. What the step said and the log wait behind "Show details".

import io.calamares.core 1.0
import io.calamares.ui 1.0

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.raye.setup

import "../strings.js" as S
import "../components"
import "../components/Requests.js" as Requests
import "../components/DiskLogic.js" as Logic
import "../components/Summary.js" as Summary

RayeFrame {
    id: page
    step: "done"
    illustration: config.failed ? "error" : "done"
    title: S.t(lang, config.failed ? failure.title : "doneTitle")
    text: S.t(lang, !config.failed ? "doneText"
                  : S.failureUntouched(config.failureMessage, config.failureDetails) ? "failedUntouched" : "failedText")

    readonly property var failure: S.failureOf(config.failureMessage, config.failureDetails)
    readonly property string advice: S.failureText(lang, config.failureMessage, config.failureDetails)
    // starting over could erase the partition the files wait on
    readonly property bool canTryAgain: failure.again && !filesWait
    property bool detailsOpen: false

    readonly property int countdownSeconds: 15
    property int secondsLeft: countdownSeconds
    // what happened to the files kept from the system Raye replaced
    property string keepText: ""
    // the files to keep wait on their own partition and nowhere else
    property string keepStaged: ""
    readonly property bool filesWait: config.failed && keepStaged !== "" && keepText === ""
    // "plasma-fallback NAME" when the desktop picked could not be added (rayedesktop)
    property string desktopResult: ""
    readonly property string desktopLost: {
        const words = desktopResult.split(" ")
        return words[0] === "plasma-fallback" ? S.t(lang, "doneDesktopFallback", [Summary.desktopName(words[1], lang)]) : ""
    }
    // six digits when the Raye key waits for the blue screen (raye-setup-kernel)
    property string kernelCode: ""
    // "state=saved <stick>", "state=none"...: what raye-save-log answered
    property string logState: ""
    // time to read and note the code: no restart by itself
    onKernelCodeChanged: if (kernelCode !== "") countdown.running = false

    onShown: (backward) => {
        secondsLeft = countdownSeconds
        countdown.running = !config.failed
        Requests.readPrivate("keep-result", text => { if (text) page.keepText = text })
        Requests.readPrivate("keep-staged", text => { page.keepStaged = text.trim() })
        Requests.readPrivate("desktop-result", text => { if (text.trim()) page.desktopResult = text.trim() })
        Requests.readPrivate("kernel-code", text => {
            if (/^[0-9]{6}$/.test(text.trim())) page.kernelCode = text.trim()
        })
    }
    also: {
        const lines = []
        if (config.failed) {
            lines.push(advice)
            if (filesWait)
                lines.push(S.t(lang, "failedFilesWait"))
            lines.push(S.savedLogText(lang, logState))
        } else {
            if (kernelCode !== "")
                lines.push(S.t(lang, "doneKernelTitle") + ".", S.t(lang, "doneKernelSteps"), kernelCode.split("").join(" "))
            else
                lines.push(S.t(lang, "restartIn", [countdownSeconds]))
            lines.push(Logic.keepResult(keepText, lang))
            lines.push(desktopLost)
        }
        return lines.filter(line => line).join(" ")
    }

    function restart() {
        countdown.running = false
        config.doRestart(true)
    }

    function saveLog() {
        logState = "state=working"
        Requests.send("savelog")
        logTimer.restart()
    }
    // Calamares' own error box covers this page, and closing it quits Setup.
    // It opens a moment before or after the page does.
    ErrorBox { id: errorBox }
    Timer {
        property int looks: 0
        interval: 50
        repeat: true
        running: config.failed && looks < 100
        onTriggered: looks = errorBox.putAway() ? 100 : looks + 1
    }

    Timer {
        id: logTimer
        interval: 1000
        repeat: true
        onTriggered: Requests.read("savelog", text => {
            if (text === "" || text.indexOf("state=working") === 0)
                return
            logTimer.stop()
            page.logState = text.trim()
        })
    }

    Timer {
        id: countdown
        interval: 1000
        repeat: true
        onTriggered: {
            page.secondsLeft -= 1
            if (page.secondsLeft <= 0)
                page.restart()
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 16

        RowLayout {
            visible: !config.failed && page.kernelCode === ""
            spacing: 16
            ProgressRing {
                size: 48
                value: page.secondsLeft / page.countdownSeconds
                Behavior on value { NumberAnimation { duration: 900 } }
            }
            Text {
                text: S.t(page.lang, "restartIn", [page.secondsLeft])
                font: Theme.bodyLarge
                color: Theme.textPrimary
            }
        }

        ColumnLayout {
            objectName: "kernelSteps"
            Layout.fillWidth: true
            visible: !config.failed && page.kernelCode !== ""
            spacing: 8
            Text {
                text: S.t(page.lang, "doneKernelTitle")
                font: Theme.bodyStrong
                color: Theme.textPrimary
            }
            Text {
                Layout.fillWidth: true
                text: S.t(page.lang, "doneKernelSteps")
                font: Theme.body
                color: Theme.textSecondary
                wrapMode: Text.WordWrap
            }
            // big enough to read from across the room
            Text {
                objectName: "kernelCode"
                Layout.alignment: Qt.AlignHCenter
                text: page.kernelCode.split("").join(" ")
                font.family: "Cascadia Mono"
                font.pixelSize: 40
                color: Theme.textPrimary
            }
        }

        Text {
            objectName: "filesWaitLine"
            Layout.fillWidth: true
            visible: page.filesWait
            text: S.t(page.lang, "failedFilesWait")
            font: Theme.bodyStrong
            color: Theme.textPrimary
            wrapMode: Text.WordWrap
        }

        Text {
            objectName: "keepLine"
            Layout.fillWidth: true
            visible: !config.failed && text !== ""
            text: Logic.keepResult(page.keepText, page.lang)
            font: Theme.body
            color: Theme.textSecondary
            wrapMode: Text.WordWrap
        }

        Text {
            objectName: "desktopLine"
            Layout.fillWidth: true
            visible: !config.failed && text !== ""
            text: page.desktopLost
            font: Theme.body
            color: Theme.textSecondary
            wrapMode: Text.WordWrap
        }

        Text {
            objectName: "adviceLine"
            Layout.fillWidth: true
            visible: config.failed
            text: page.advice
            font: Theme.bodyLarge
            color: Theme.textPrimary
            wrapMode: Text.WordWrap
        }
        LinkButton {
            objectName: "detailsButton"
            Layout.topMargin: 8
            visible: config.failed
            text: S.t(page.lang, page.detailsOpen ? "hideDetails" : "showDetails")
            onClicked: page.detailsOpen = !page.detailsOpen
        }
        ColumnLayout {
            objectName: "failureDetails"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: config.failed && page.detailsOpen
            spacing: 8
            Text {
                objectName: "codeLine"
                Layout.fillWidth: true
                text: S.t(page.lang, "failedCode", [S.failureCode(config.failureMessage, config.failureDetails)])
                font: Theme.body
                color: Theme.textPrimary
                wrapMode: Text.WordWrap
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                TextArea {
                    readOnly: true
                    wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText
                    text: config.failureMessage + (config.failureDetails ? "\n\n" + config.failureDetails : "")
                    font: Theme.caption
                    color: Theme.textSecondary
                    background: null
                }
            }
            Text {
                objectName: "logLine"
                Layout.fillWidth: true
                visible: text !== ""
                text: S.savedLogText(page.lang, page.logState)
                font: Theme.body
                color: Theme.textSecondary
                wrapMode: Text.WordWrap
            }
            SubtleButton {
                objectName: "saveLogButton"
                enabled: page.logState !== "state=working"
                text: S.t(page.lang, "saveLog")
                onClicked: page.saveLog()
            }
        }
        Item { Layout.fillHeight: true; visible: !config.failed || !page.detailsOpen }

        // the installer's licence wants its notice reachable from the
        // interface: one click away here, never on the main screens
        Text {
            id: licence
            Layout.fillWidth: true
            visible: false
            text: S.t(page.lang, "licenceText")
            font: Theme.caption
            color: Theme.textTertiary
            wrapMode: Text.WordWrap
        }
        RowLayout {
            Layout.fillWidth: true
            LinkButton {
                text: S.t(page.lang, "licences")
                onClicked: licence.visible = !licence.visible
            }
            Item { Layout.fillWidth: true }
            SubtleButton {
                objectName: "restartInstead"
                visible: config.failed && page.canTryAgain
                text: S.t(page.lang, "restartNow")
                onClicked: page.restart()
            }
            // the one button: what helps with this failure
            PrimaryButton {
                objectName: "mainButton"
                // the label changes with the language after the page is laid out
                Layout.preferredWidth: implicitWidth
                readonly property bool again: config.failed && page.canTryAgain
                text: S.t(page.lang, again ? "tryAgain" : "restartNow")
                onClicked: again ? Requests.send("again") : page.restart()
            }
        }
    }
}
