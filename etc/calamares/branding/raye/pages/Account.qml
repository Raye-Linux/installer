// Raye Setup: "Sign in with your Raye account", Windows style, with
// "Use a local account instead" and "Sign in later". The account service
// is not open yet: the page only exists when the preview switch is on
// (raye-setup-run writes account_preview=1 in /run/raye-setup/flags) AND
// the service answers. Otherwise it steps aside on its own, the way it was
// reached, and nothing is ever sent anywhere.
//
// Raye 3.0: "Sign in" happens here. raye-setup-run starts raye-accountd's
// browser sign-in in the live session (the password is typed on the account
// website only) and writes account-status (state=working|signed-in|failed|
// cancelled, name=, questions=yes|no). The device secrets stay in the live
// account's private runtime folder until the rayesetupchoices job hands them
// to the new person. answer-account says signin only once signed in.

import io.calamares.core 1.0
import io.calamares.ui 1.0

import QtQuick
import QtQuick.Layouts
import org.raye.setup

import "../strings.js" as S
import "../components"
import "../components/Requests.js" as Requests

RayeFrame {
    id: page
    step: "account"
    illustration: "account"
    title: S.t(lang, "accountTitle")
    text: S.t(lang, "accountText")

    property bool available: false
    property string chosen: ""
    // the check is over (answered, refused or too slow)
    property bool known: false
    // how the page was reached, to step aside the same way
    property bool cameBack: false

    function settle(ok) {
        if (known)
            return
        known = true
        available = ok
        if (!ok) {
            Requests.answer("account", "")
            Qt.callLater(() => cameBack ? ViewManager.back() : ViewManager.next())
        }
    }

    // Made when the step comes on screen. Nothing is asked of anyone
    // without the preview switch.
    Component.onCompleted: Requests.flags(flags => {
        if (flags.account_preview !== "1" || !flags.account_server) {
            settle(false)
            return
        }
        const request = new XMLHttpRequest()
        request.onreadystatechange = function() {
            if (request.readyState === XMLHttpRequest.DONE)
                page.settle(request.status === 200 && String(request.responseText).trim() === "ok")
        }
        request.open("GET", flags.account_server.replace(/\/+$/, "") + "/healthz")
        request.send()
        tooSlow.start()
    })
    Timer {
        id: tooSlow
        interval: 3000
        onTriggered: page.settle(false)
    }

    onShown: (backward) => {
        cameBack = backward
        if (known && !available)
            Qt.callLater(() => backward ? ViewManager.back() : ViewManager.next())
    }

    // account-status, read while signing in
    property string state: ""
    property string accountName: ""
    function readStatus() {
        Requests.read("account-status", text => {
            const lines = {}
            String(text).split("\n").forEach(l => { const i = l.indexOf("="); if (i > 0) lines[l.slice(0, i)] = l.slice(i + 1) })
            page.state = lines.state || ""
            page.accountName = (lines.name || "").slice(0, 64)
            if (page.state === "signed-in")
                Requests.answer("account", "signin")
        })
    }
    Timer {
        running: page.chosen === "signin" && (page.state === "" || page.state === "working")
        interval: 500
        repeat: true
        onTriggered: page.readStatus()
    }

    function choose(what) {
        chosen = what
        if (what === "signin") {
            state = "working"
            Requests.answer("account", "later")
            Requests.send("account-signin")
            return
        }
        if (state === "working")
            Requests.send("account-cancel")
        Requests.answer("account", what)
        ViewManager.next()
    }

    ColumnLayout {
        visible: page.available
        anchors.left: parent.left
        anchors.right: parent.right
        spacing: 10

        ChoiceCard {
            Layout.fillWidth: true
            accent: true
            illustration: "account"
            illustrationSize: 40
            title: S.t(page.lang, "accountSignIn")
            onClicked: page.choose("signin")
        }
        Text {
            Layout.fillWidth: true
            objectName: "accountState"
            visible: page.chosen === "signin"
            text: page.state === "signed-in" ? S.t(page.lang, "accountSignedIn", [page.accountName])
                : page.state === "failed" || page.state === "cancelled" ? S.t(page.lang, "accountFailed")
                : S.t(page.lang, "accountWaiting")
            font: Theme.body
            color: page.state === "signed-in" ? Theme.success
                 : page.state === "failed" || page.state === "cancelled" ? Theme.error : Theme.textSecondary
            wrapMode: Text.WordWrap
        }
        RowLayout {
            Layout.topMargin: 8
            spacing: 24
            LinkButton {
                text: S.t(page.lang, "accountLocal")
                onClicked: page.choose("local")
            }
            LinkButton {
                text: S.t(page.lang, "accountLater")
                onClicked: page.choose("later")
            }
        }
    }
}
