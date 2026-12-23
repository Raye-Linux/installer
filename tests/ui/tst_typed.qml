// What a person types is what Setup writes down, on every page with a text
// field: key by key, with a backspace last, pasted, and changed after going
// back. The answers to the security questions lost their last letter until
// 2026-12-22 ("lincol"), and the sign-in screen then refused the right ones.
import QtQuick
import QtTest
import io.calamares.core 1.0
import org.kde.plasma.networkmanagement as PlasmaNM
import org.raye.setup

import "../../etc/calamares/branding/raye/strings.js" as S
import "../../etc/calamares/branding/raye/components/Requests.js" as Requests

Item {
    id: root
    width: 1280
    height: 800

    // the last text each file got, by name
    property var written: ({})
    property var config: QtObject {
        property string fullName: ""
        property string loginName: ""
        property string loginNameStatus: ""
        property int userPasswordValidity: 0
        property string userPasswordMessage: ""
        property string first: ""
        property string second: ""
        function setFullName(name) { fullName = name }
        function setLoginName(name) { loginName = name }
        function setHostName(name) {}
        function setUserPassword(text) { first = text }
        function setUserPasswordSecondary(text) { second = text }
    }

    Loader {
        id: loader
        anchors.fill: parent
    }
    TextInput { id: clipboard }

    TestCase {
        name: "TypedText"
        when: windowShown

        function initTestCase() {
            Requests.put = (base, name, text) => root.written[name] = String(text)
        }
        function load(file, step) {
            root.written = {}
            config.fullName = config.loginName = config.first = config.second = ""
            loader.source = ""
            ViewManager.currentStepIndex = S.steps.indexOf(step)
            loader.source = "../../etc/calamares/branding/raye/pages/" + file + ".qml"
            tryVerify(() => loader.status === Loader.Ready, 5000, file + " did not load")
            loader.item.lang = "en"
            loader.item.shown(false)
            wait(50)
            return loader.item
        }
        function find(item, wanted) {
            if (!item)
                return null
            if (item.objectName === wanted || (item.echoMode !== undefined && item.Accessible.name === wanted))
                return item
            for (const kid of item.children) {
                const hit = find(kid, wanted)
                if (hit)
                    return hit
            }
            return item.contentItem && item.contentItem !== item ? find(item.contentItem, wanted) : null
        }
        function field(name) {
            const hit = find(loader.item, name)
            verify(hit, "no field " + name)
            return hit
        }
        function keys(text) {
            for (const c of text)
                keyClick(c)
        }
        function put(name, how, text) {
            const box = field(name)
            box.forceActiveFocus()
            box.selectAll()
            if (how === "keys") {
                keys(text)
            } else if (how === "backspace") {
                keys(text + "7")
                keyClick(Qt.Key_Backspace)
            } else if (how === "paste") {
                clipboard.text = text
                clipboard.selectAll()
                clipboard.copy()
                keyClick(Qt.Key_V, Qt.ControlModifier)
            } else {
                keys(text.slice(0, -2) + "55")
                loader.item.shown(true)
                box.forceActiveFocus()
                keyClick(Qt.Key_End)
                keyClick(Qt.Key_Backspace)
                keyClick(Qt.Key_Backspace)
                keys(text.slice(-2))
            }
            compare(box.text, text, "the test's own typing")
        }
        function ways(names) {
            const rows = []
            for (const how of ["keys", "backspace", "paste", "after going back"])
                for (const name of names)
                    rows.push({ tag: name + ", " + how, name: name, how: how })
            return rows
        }

        function answers() { return JSON.parse(root.written["answer-questions"] || "{}").answers || [] }
        function test_security_answers_data() { return ways(["answer1", "answer2", "answer3"]) }
        function test_security_answers(data) {
            load("Questions", "questions")
            const said = { answer1: "lincoln", answer2: "montreal", answer3: "red civic" }
            for (const name in said)
                if (name !== data.name)
                    put(name, "keys", said[name])
            put(data.name, data.how, said[data.name])
            compare(answers().join("|"), "lincoln|montreal|red civic")
            compare(root.written["questions-ready"], "1")
            // Next, and Back again, write the same
            loader.item.shown(true)
            compare(answers().join("|"), "lincoln|montreal|red civic")
        }
        function test_an_answer_taken_back_holds_next() {
            load("Questions", "questions")
            for (const name of ["answer1", "answer2", "answer3"])
                put(name, "keys", "a")
            compare(answers().join("|"), "a|a|a")
            keyClick(Qt.Key_Backspace)
            compare(root.written["answer-questions"], "")
            compare(root.written["questions-ready"], "0")
        }
        function test_another_question_is_written_with_its_answers() {
            load("Questions", "questions")
            for (const name of ["answer1", "answer2", "answer3"])
                put(name, "keys", "abc")
            const choice = field("question2")
            choice.forceActiveFocus()
            keyClick(Qt.Key_Down)
            compare(JSON.parse(root.written["answer-questions"]).ids.join(" "), "pet teacher school")
        }

        function test_pin_data() { return ways(["pin", "pinAgain"]) }
        function test_pin(data) {
            load("SignIn", "signin")
            loader.item.method = "pin"
            put(data.name === "pin" ? "pinAgain" : "pin", "keys", "582916")
            put(data.name, data.how, "582916")
            compare(root.written["answer-pin"], "582916")
            compare(root.written["signin-ready"], "1")
            keyClick(Qt.Key_Backspace)
            compare(root.written["answer-pin"], "")
            compare(root.written["signin-ready"], "0")
        }

        function test_name_data() { return ways(["fullName"]) }
        function test_name(data) {
            load("User", "user")
            put("fullName", data.how, "mia lincoln")
            compare(config.fullName, "mia lincoln")
        }
        function test_account_name_data() { return ways(["account name"]) }
        function test_account_name(data) {
            load("User", "user").editLogin = true
            put(S.t("en", "userName"), data.how, "mialin")
            compare(config.loginName, "mialin")
        }
        function test_password_data() { return ways(["password", "passwordAgain"]) }
        function test_password(data) {
            load("User", "user")
            put(data.name === "password" ? "passwordAgain" : "password", "keys", "horse battery")
            put(data.name, data.how, "horse battery")
            compare(config.first, "horse battery")
            compare(config.second, "horse battery")
        }
        function test_hint_data() { return ways(["hint"]) }
        function test_hint(data) {
            load("User", "user")
            put("password", "keys", "horse battery")
            put("hint", data.how, "animal and power")
            compare(root.written["answer-password-hint"], "animal and power")
        }
        function test_device_name_data() { return ways(["device"]) }
        function test_device_name(data) {
            load("Device", "device")
            put(S.t("en", "deviceName"), data.how, "living-room")
            compare(root.written["answer-hostname"], "living-room")
        }

        function test_net_install_waits_for_the_internet() {
            PlasmaNM.World.wireless = false
            PlasmaNM.World.wired = true
            PlasmaNM.World.rows = []
            PlasmaNM.World.connectivity = 1
            const page = load("Network", "network")
            compare(root.written["network-ready"], "1")
            page.needed = true
            compare(root.written["network-ready"], "0")
            PlasmaNM.World.connectivity = 4
            compare(root.written["network-ready"], "1")
        }
        function test_wifi_password_data() { return ways(["keyField"]) }
        function test_wifi_password(data) {
            PlasmaNM.World.connectivity = 1
            PlasmaNM.World.wireless = true
            PlasmaNM.World.wired = false
            PlasmaNM.World.rows = [{ Ssid: "Home", ConnectionPath: "", DevicePath: "/d/2", SpecificPath: "/ap/1",
                                     ConnectionState: 0, SecurityType: 2, Signal: 80 }]
            load("Network", "network").asking = "Home"
            wait(50)
            put("keyField", data.how, "hunter22")
            keyClick(Qt.Key_Return)
            const handler = named(loader.item, "nmHandler")
            compare(handler.joined.join("|"), "hunter22")
        }
        function named(item, name) {
            if (!item || item.objectName === name)
                return item
            for (let i = 0; item.data !== undefined && i < item.data.length; ++i) {
                const hit = named(item.data[i], name)
                if (hit)
                    return hit
            }
            return null
        }

        function test_disk_password_data() { return ways(["password", "passwordAgain"]) }
        function test_disk_password(data) {
            const page = load("Disk", "disk")
            const gib = 1024 * 1024 * 1024
            page.report = { firmware: "efi", disks: [{ node: "/dev/sda", model: "Blank", size: 64 * gib, sector: 512,
                first: 2048, last: 64 * gib / 512 - 34, id: "a", empty: true, parts: [], blocked: "", refused: [],
                options: [{ mode: "erase" }] }] }
            page.scanning = false
            page.choose(0)
            const encrypt = field("encrypt")
            encrypt.toggle()
            encrypt.toggled()
            wait(50)
            put(data.name === "password" ? "passwordAgain" : "password", "keys", "horse battery")
            put(data.name, data.how, "horse battery")
            compare(root.written["answer-disk-passphrase"], "horse battery")
            compare(root.written["disk-ready"], "1")
            keyClick(Qt.Key_Backspace)
            compare(root.written["answer-disk-passphrase"], "")
            compare(root.written["disk-ready"], "0")
        }
    }
}
