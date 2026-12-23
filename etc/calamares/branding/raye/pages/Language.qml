// Raye Setup, first page: the language, from every language Calamares is
// translated into, each written in its own name, with a search box like
// Windows. Picking one changes Setup's language at once, and it becomes the
// language of the new system (its language pack comes with the install,
// see modules/packages.conf).
// Under it, only when there is something to say: what keeps this PC from
// running Raye (disk, memory, power), an old processor (raye-cpu-check),
// and what to fix in Windows before installing next to it (raye-preflight).

import io.calamares.core 1.0
import io.calamares.ui 1.0

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.raye.setup

import "../strings.js" as S
import "../components"
import "../components/Countries.js" as Countries
import "../components/Requests.js" as Requests

RayeFrame {
    id: page
    step: "language"
    illustration: "language"
    title: S.t(lang, "languageTitle")
    text: S.t(lang, "languageText")

    property var findings: []
    property bool windowsStart: false
    property var cpu: ({})
    readonly property var cpuNotice: S.cpuNotice(cpu.verdict)
    readonly property alias daemonBridge: daemonBridge
    readonly property int probedTargetDiskCount: daemonBridge.probedDisks.filter(d => !d.isLiveMedia).length
    // Every language Calamares is translated into, with a search box. Off
    // (the owner's call): only the languages Raye is written in, whose
    // language packs come with the image.
    readonly property bool everyLanguage: false
    Component.onCompleted: {
        Requests.write("shown", "1")
        Requests.cpu(found => { if (found.verdict) cpu = found })
        if (daemonBridge.daemonAvailable)
            daemonBridge.probe()
    }

    // raye-preflight is still reading the disks when this page opens
    Timer {
        id: windowsPoll
        interval: 1000
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: Requests.preflight(found => {
            if (found.indexOf("checked") < 0)
                return
            page.findings = found
            Requests.flags(flags => page.windowsStart = flags.windows_start === "1")
            windowsPoll.stop()
        })
    }

    InstallerDaemonBridge {
        id: daemonBridge
        onProbeFinished: (ok) => {
            if (ok && !page.cpu.verdict && preflightVerdict !== "")
                page.cpu = { verdict: preflightVerdict, level: cpuLevel }
        }
    }
    // Raye's own words exist in English and French; Setup is in English
    // for the rest, apart from what Calamares translates itself
    readonly property bool rayeWords: lang !== "en" || code === "en"
    property string code: S.code(Qt.locale())

    function choose(index) {
        config.localeIndex = index
        code = S.code(Qt.locale())
        lang = S.current(Qt.locale())
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 10

        TextField {
            id: search
            Layout.fillWidth: true
            visible: page.everyLanguage
            placeholderText: S.t(page.lang, "languageSearch")
            Accessible.name: placeholderText
        }

        // every language Calamares is translated into, each in its own name
        PickList {
            id: languages
            Layout.fillWidth: true
            Layout.fillHeight: true
            focus: true
            lang: page.lang
            Accessible.name: page.title
            model: config.languagesModel
            chosenIndex: config.localeIndex
            Component.onCompleted: positionViewAtIndex(chosenIndex, ListView.Center)

            delegate: ListRow {
                required property int index
                required property string label
                required property string englishLabel
                readonly property bool offered: page.everyLanguage || S.offeredLanguage(englishLabel)
                readonly property bool matches: offered && (search.text === ""
                    || Countries.plain(label).indexOf(Countries.plain(search.text)) >= 0
                    || Countries.plain(englishLabel).indexOf(Countries.plain(search.text)) >= 0)
                width: ListView.view.width
                visible: matches
                height: matches ? implicitHeight : 0
                text: S.languageRow(label, englishLabel)
                detail: englishLabel !== text ? englishLabel : ""
                highlighted: index === config.localeIndex
                onClicked: page.choose(index)
            }
        }

        Text {
            Layout.fillWidth: true
            visible: !page.rayeWords
            text: "Some of Setup is shown in English."
            font: Theme.caption
            color: Theme.textTertiary
            wrapMode: Text.WordWrap
        }

        // Calamares answers "not satisfied" until its check has ended, and has
        // no rows until then
        Repeater {
            id: checkedRequirements
            model: config.requirementsModel
            Item { visible: false }
        }
        Text {
            visible: !config.requirementsModel.satisfiedRequirements && checkedRequirements.count === 0
            Layout.topMargin: 8
            Layout.fillWidth: true
            text: S.t(page.lang, "checkingPc")
            font: Theme.body
            color: Theme.textSecondary
            wrapMode: Text.WordWrap
        }

        // what keeps this PC from running Raye
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: 8
            visible: !config.requirementsModel.satisfiedRequirements && checkedRequirements.count > 0
            implicitHeight: needs.implicitHeight + 24
            radius: Theme.radiusControl
            color: Qt.alpha(needs.tone, 0.12)
            border.color: Qt.alpha(needs.tone, 0.4)
            ColumnLayout {
                id: needs
                readonly property color tone: config.requirementsModel.satisfiedMandatory ? Theme.caution : Theme.error
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 4
                Text {
                    visible: !config.requirementsModel.satisfiedMandatory
                    Layout.fillWidth: true
                    text: S.t(page.lang, "notReadyTitle")
                    font: Theme.bodyStrong
                    color: Theme.textPrimary
                    wrapMode: Text.WordWrap
                }
                Repeater {
                    model: config.unsatisfiedRequirements
                    Text {
                        required property string name
                        required property string negatedText
                        Layout.fillWidth: true
                        // memory: Raye's words, what really happens below 2 GB
                        text: "• " + (name === "ram" ? S.t(page.lang, "lowMemory") : negatedText)
                        font: Theme.body
                        color: Theme.textPrimary
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }

        // an old processor: said, never in the way
        Rectangle {
            readonly property color tone: page.cpuNotice && page.cpuNotice.severe ? Theme.error : Theme.caution
            Layout.fillWidth: true
            Layout.topMargin: 8
            visible: page.cpuNotice !== null
            implicitHeight: processor.implicitHeight + 24
            radius: Theme.radiusControl
            color: Qt.alpha(tone, 0.10)
            border.color: Qt.alpha(tone, 0.35)
            ColumnLayout {
                id: processor
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 4
                Text {
                    Layout.fillWidth: true
                    text: page.cpuNotice ? S.t(page.lang, page.cpuNotice.title) : ""
                    font: Theme.bodyStrong
                    color: Theme.textPrimary
                    wrapMode: Text.WordWrap
                }
                Text {
                    Layout.fillWidth: true
                    text: page.cpuNotice ? S.t(page.lang, page.cpuNotice.text) : ""
                    font: Theme.body
                    color: Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
            }
        }

        // what to fix in Windows first
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: 8
            visible: S.warnings(page.findings).length > 0
            implicitHeight: before.implicitHeight + 24
            radius: Theme.radiusControl
            color: Qt.alpha(Theme.caution, 0.10)
            border.color: Qt.alpha(Theme.caution, 0.35)
            ColumnLayout {
                id: before
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 6
                Text {
                    Layout.fillWidth: true
                    text: S.t(page.lang, S.beforeKey(page.findings))
                    font: Theme.bodyStrong
                    color: Theme.textPrimary
                    wrapMode: Text.WordWrap
                }
                Repeater {
                    model: S.warnings(page.findings)
                    Text {
                        required property string modelData
                        Layout.fillWidth: true
                        text: S.t(page.lang, S.findingKey(modelData))
                        font: Theme.body
                        color: Theme.textSecondary
                        wrapMode: Text.WordWrap
                    }
                }
                Text {
                    Layout.fillWidth: true
                    visible: S.eraseStillFine(page.findings)
                    text: S.t(page.lang, "eraseStillFine")
                    font: Theme.caption
                    color: Theme.textTertiary
                    wrapMode: Text.WordWrap
                }
                SubtleButton {
                    objectName: "windowsButton"
                    Layout.topMargin: 4
                    visible: page.windowsStart && S.forWindows(page.findings)
                    text: S.t(page.lang, "startWindows")
                    onClicked: Requests.send("power windows")
                }
            }
        }

        // hardware preflight summary from raye-installer-daemon when available
        Rectangle {
            objectName: "daemonHardwareSummary"
            Layout.fillWidth: true
            Layout.topMargin: 4
            visible: daemonBridge.daemonAvailable && daemonBridge.preflightVerdict !== ""
            implicitHeight: hwSummary.implicitHeight + 16
            radius: Theme.radiusControl
            color: Theme.controlFill
            border.color: Theme.controlStroke
            ColumnLayout {
                id: hwSummary
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                spacing: 2
                Text {
                    Layout.fillWidth: true
                    text: S.t(page.lang, "hardwareSummaryTitle")
                    font: Theme.caption
                    color: Theme.textTertiary
                    wrapMode: Text.WordWrap
                }
                Text {
                    Layout.fillWidth: true
                    text: S.t(page.lang, "hardwareSummaryLine", [
                        S.t(page.lang, daemonBridge.uefiMode ? "firmwareUefi" : "firmwareBios"),
                        daemonBridge.amd64v3Supported
                            ? S.t(page.lang, "cpuOptimizedReady")
                            : S.t(page.lang, "cpuLevelLabel", [Math.max(1, daemonBridge.cpuLevel)]),
                        page.probedTargetDiskCount === 1
                            ? S.t(page.lang, "diskCountOne")
                            : S.t(page.lang, "diskCountMany", [page.probedTargetDiskCount])
                    ])
                    font: Theme.caption
                    color: Theme.textSecondary
                    wrapMode: Text.WordWrap
                }
            }
        }

    }
}
