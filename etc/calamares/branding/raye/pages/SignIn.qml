// Raye Setup: "How do you want to sign in?". The password from the page
// before always works; a PIN is an extra, quicker way in on the sign-in and
// lock screens (raye-settings: raye-signind and its PAM profile). The PIN
// goes to the root-only folder (answer-pin) and the rayesetupchoices job
// keeps only its argon2id hash in the new system.

import io.calamares.core 1.0
import io.calamares.ui 1.0

import QtQuick
import QtQuick.Layouts
import org.raye.setup

import "../strings.js" as S
import "../components"
import "../components/PinRules.js" as PinRules
import "../components/Requests.js" as Requests

RayeFrame {
    id: page
    step: "signin"
    illustration: "account"
    title: S.t(lang, "signinTitle")
    text: S.t(lang, "signinText")

    property string method: "password"
    readonly property string problem: PinRules.problem(pin.text)
    readonly property bool mismatch: pinAgain.text !== "" && pinAgain.text !== pin.text
    readonly property bool ready: method === "password" || (problem === "" && pinAgain.text === pin.text)

    function save() {
        Requests.answer("signin-method", method)
        Requests.secret("answer-pin", method === "pin" && ready ? pin.text : "")
        Requests.write("signin-ready", ready ? "1" : "0")
    }
    Component.onCompleted: save()
    onShown: save()
    onReadyChanged: save()
    onMethodChanged: save()

    ColumnLayout {
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: 10

        ChoiceCard {
            objectName: "usePassword"
            Layout.fillWidth: true
            checkable: true
            showRadio: true
            checked: page.method === "password"
            title: S.t(page.lang, "signinPassword")
            description: S.t(page.lang, "signinPasswordLine")
            onClicked: {
                checked = Qt.binding(() => page.method === "password")
                page.method = "password"
            }
        }
        ChoiceCard {
            objectName: "usePin"
            Layout.fillWidth: true
            checkable: true
            showRadio: true
            checked: page.method === "pin"
            title: S.t(page.lang, "signinPin")
            description: S.t(page.lang, "signinPinLine")
            onClicked: {
                checked = Qt.binding(() => page.method === "pin")
                page.method = "pin"
                pin.forceActiveFocus()
            }
        }

        ColumnLayout {
            visible: page.method === "pin"
            Layout.fillWidth: true
            Layout.leftMargin: 8
            spacing: 4

            FieldLabel {
                Layout.fillWidth: true
                text: S.t(page.lang, "pin")
                field: pin
            }
            PasswordField {
                id: pin
                objectName: "pin"
                Layout.fillWidth: true
                maximumLength: 12
                inputMethodHints: Qt.ImhDigitsOnly | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhHiddenText
                validator: RegularExpressionValidator { regularExpression: /[0-9]{0,12}/ }
                Accessible.name: S.t(page.lang, "pin")
                error: pin.text.length >= 4 && page.problem !== ""
                onTextEdited: page.save()
            }
            FieldLabel {
                Layout.fillWidth: true
                Layout.topMargin: 8
                text: S.t(page.lang, "confirmPin")
                field: pinAgain
            }
            PasswordField {
                id: pinAgain
                objectName: "pinAgain"
                Layout.fillWidth: true
                maximumLength: 12
                inputMethodHints: Qt.ImhDigitsOnly | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhHiddenText
                validator: RegularExpressionValidator { regularExpression: /[0-9]{0,12}/ }
                Accessible.name: S.t(page.lang, "confirmPin")
                error: page.mismatch
                onTextEdited: page.save()
            }
            Text {
                Layout.fillWidth: true
                objectName: "pinLine"
                text: page.mismatch ? S.t(page.lang, "pinsDiffer")
                    : pin.text.length >= 4 && page.problem === "simple" ? S.t(page.lang, "pinSimple")
                    : pin.text !== "" && page.problem === "length" && !pin.activeFocus ? S.t(page.lang, "pinLength")
                    : S.t(page.lang, "pinWallet")
                font: Theme.caption
                color: page.mismatch || (pin.text.length >= 4 && page.problem !== "") ? Theme.error : Theme.textTertiary
                wrapMode: Text.WordWrap
            }
        }
    }
}
