// Raye Setup: "Create security questions". Three different questions from
// the shared catalog (raye-settings data/signin/questions.json) and their
// answers. They let the person set a new PIN or password on the sign-in or
// lock screen. The answers go to the root-only folder (answer-questions);
// the rayesetupchoices job keeps one argon2id check of all three.

import io.calamares.core 1.0
import io.calamares.ui 1.0

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import org.raye.setup

import "../strings.js" as S
import "../components"
import "../components/Requests.js" as Requests

RayeFrame {
    id: page
    step: "questions"
    illustration: "account"
    title: S.t(lang, "questionsTitle")
    text: S.t(lang, "questionsText")

    readonly property var catalog: ["pet", "city", "teacher", "street", "friend", "food", "car", "school"]
    readonly property var chosen: [row1.questionId, row2.questionId, row3.questionId]
    readonly property bool distinct: new Set(chosen).size === 3
    readonly property bool ready: complete()
    function complete() { return distinct && [row1, row2, row3].every(r => r.answer.trim() !== "") }

    // a Raye account signed in on the account page that already has its
    // questions: this PC takes them (the job writes the account's check),
    // and the page steps aside the way it was reached
    property bool fromAccount: false
    Component.onCompleted: Requests.read("account-status", text => {
        page.fromAccount = /^state=signed-in$/m.test(text) && /^questions=yes$/m.test(text)
        page.save()
        if (page.fromAccount)
            Qt.callLater(() => ViewManager.next())
    })
    onShown: (backward) => {
        save()
        if (fromAccount)
            Qt.callLater(() => backward ? ViewManager.back() : ViewManager.next())
    }

    // Called while a letter lands, before the bindings follow: it reads the
    // fields themselves, or the last letter typed would be missing.
    function save() {
        if (fromAccount) {
            Requests.answer("questions", "account")
            Requests.secret("answer-questions", "")
            Requests.write("questions-ready", "1")
            return
        }
        Requests.answer("questions", "")
        const done = complete()
        Requests.secret("answer-questions", done ? JSON.stringify({ ids: chosen, answers: [row1.answer, row2.answer, row3.answer] }) : "")
        Requests.write("questions-ready", done ? "1" : "0")
    }
    onReadyChanged: save()

    component QuestionRow: ColumnLayout {
        id: row
        property int number
        property int firstIndex
        readonly property string questionId: page.catalog[choice.currentIndex] || ""
        property alias answer: field.text
        Layout.fillWidth: true
        spacing: 4

        FieldLabel {
            Layout.fillWidth: true
            Layout.topMargin: row.number > 1 ? 10 : 0
            text: S.t(page.lang, "questionLabel", [row.number])
        }
        Controls.ComboBox {
            id: choice
            objectName: "question" + row.number
            Layout.fillWidth: true
            model: page.catalog.map(id => S.t(page.lang, "question_" + id))
            currentIndex: row.firstIndex
            Accessible.name: S.t(page.lang, "questionLabel", [row.number])
            onActivated: page.save()
        }
        TextField {
            id: field
            objectName: "answer" + row.number
            Layout.fillWidth: true
            maximumLength: 100
            inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhSensitiveData
            placeholderText: S.t(page.lang, "answerLabel")
            Accessible.name: S.t(page.lang, "answerLabel") + " " + row.number
            error: !page.distinct && page.chosen.indexOf(row.questionId) !== page.chosen.lastIndexOf(row.questionId)
            onTextChanged: page.save()
        }
    }

    ColumnLayout {
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: 2

        QuestionRow { id: row1; number: 1; firstIndex: 0 }
        QuestionRow { id: row2; number: 2; firstIndex: 1 }
        QuestionRow { id: row3; number: 3; firstIndex: 7 }

        Text {
            Layout.fillWidth: true
            Layout.topMargin: 8
            objectName: "questionsLine"
            text: page.distinct ? S.t(page.lang, "questionsNote") : S.t(page.lang, "questionsSame")
            font: Theme.caption
            color: page.distinct ? Theme.textTertiary : Theme.error
            wrapMode: Text.WordWrap
        }
    }
}
