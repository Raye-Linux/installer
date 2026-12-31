// Every page of Setup with the keyboard alone: Tab reaches everything that
// can be chosen, and keys choose it. Until 2026-12-23 the lists (languages,
// countries, layouts, Wi-Fi) were no Tab stop at all.
// How Tab gets from the bars into a page is app/setup-bridge/tst_keyboard_path.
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

    property var written: ({})
    property var config: QtObject {
        property var summaryModel: rows
        property var languagesModel: languages
        property int localeIndex: 0
        property var unsatisfiedRequirements: []
        property var requirementsModel: rows
        property bool failed: false
        property string failureMessage: ""
        property string failureDetails: ""
        property var currentLocation: ({ region: "America", zone: "Toronto" })
        property string currentLanguageCode: "en_CA.UTF-8"
        property string currentLCCode: "en_CA.UTF-8"
        property var regionModel: areas
        property var regionalZonesModel: cities
        property var keyboardLayoutsModel: layouts
        property var keyboardVariantsModel: variants
        property string fullName: ""
        property string loginName: ""
        property string loginNameStatus: ""
        property int userPasswordValidity: 0
        property string userPasswordMessage: ""
        function setCurrentLocation(a, b) {
            const at = b === undefined ? a.split("/") : [a, b]
            currentLocation = { region: at[0], zone: at.slice(1).join("/") }
        }
        function setLCLocaleExplicitly(lc) {}
        function setFullName(name) {}
        function setLoginName(name) {}
        function setHostName(name) {}
        function setUserPassword(text) {}
        function setUserPasswordSecondary(text) {}
    }
    ListModel { id: rows; property bool satisfiedRequirements: true; property bool satisfiedMandatory: true }
    ListModel {
        id: languages
        ListElement { label: "American English"; englishLabel: "English" }
        ListElement { label: "Esperanto"; englishLabel: "Esperanto" } // not offered: its row is hidden
        ListElement { label: "français"; englishLabel: "French" }
    }
    ListModel { id: areas; ListElement { name: "America"; key: "America" } ListElement { name: "Europe"; key: "Europe" } }
    ListModel { id: cities; property string region: "America"; ListElement { name: "Lima"; key: "Lima" } }
    ListModel {
        id: layouts
        property int currentIndex: 0
        ListElement { label: "English (US)"; key: "us" }
        ListElement { label: "French"; key: "fr" }
    }
    ListModel {
        id: variants
        property int currentIndex: 0
        ListElement { label: "Default"; key: "" }
        ListElement { label: "Dvorak"; key: "dvorak" }
    }

    Loader {
        id: loader
        anchors.fill: parent
    }

    TestCase {
        name: "KeysOnly"
        when: windowShown

        SignalSpy { id: clicks; signalName: "clicked" }

        function initTestCase() {
            Requests.put = (base, name, text) => root.written[name] = String(text)
            Requests.send = line => {}
        }
        function load(file, step) {
            root.written = {}
            loader.source = ""
            ViewManager.currentStepIndex = S.steps.indexOf(step)
            loader.source = "../../etc/calamares/branding/raye/pages/" + file + ".qml"
            tryVerify(() => loader.status === Loader.Ready, 5000, file + " did not load")
            loader.item.lang = "en"
            wait(50)
            loader.item.forceActiveFocus()
            return loader.item
        }
        function focused() { return root.Window.window.activeFocusItem }
        // Tab until that one has the focus
        function reach(what, name) {
            const seen = []
            for (let i = 0; i < 25; ++i) {
                keyClick(Qt.Key_Tab)
                const now = focused()
                const said = now ? now.objectName + "/" + now.Accessible.name : "nothing"
                verify(!now || !now.activeFocusOnTab || spoken(now) !== "", "the screen reader has no name for " + now)
                // Qt 6.10 lets only the placeholder of a password through
                verify(!now || now.echoMode !== TextInput.Password || now.placeholderText !== "", "no name for " + now.objectName)
                for (let at = now; at && at !== loader; at = at.parent) {
                    if (at.objectName === name || at.Accessible.name === name)
                        return at
                }
                seen.push(said)
            }
            fail("Tab never reaches " + what + ", only " + seen.slice(0, 8).join(" | "))
        }
        // a list's row is said by its list
        function spoken(item) { return item.words ? item.words() : item.Accessible.name || (item.parent && item.parent.parent && item.parent.parent.words ? item.parent.parent.words() : "") }
        function t(key, args) { return S.t("en", key, args) }

        function test_the_bars_take_enter_and_space_data() {
            return [{ tag: "accessibility, Enter", bar: "navigation", name: "accessibility", key: Qt.Key_Return },
                    { tag: "accessibility, Space", bar: "navigation", name: "accessibility", key: Qt.Key_Space },
                    { tag: "close, Enter", bar: "sidebar", name: "quit", key: Qt.Key_Return },
                    { tag: "close, Space", bar: "sidebar", name: "quit", key: Qt.Key_Space }]
        }
        function test_the_bars_take_enter_and_space(data) {
            loader.source = ""
            const made = Qt.createComponent("../../etc/calamares/branding/raye/calamares-" + data.bar + ".qml")
            compare(made.status, Component.Ready, made.errorString())
            const bar = made.createObject(root, { width: 1280 })
            const find = item => item.clicked && item.Accessible.name === t(data.name)
                               ? item : Array.from(item.children).map(find).find(found => found) || null
            clicks.target = find(bar)
            verify(clicks.target !== null, "no such button")
            clicks.target.forceActiveFocus(Qt.TabFocusReason)
            clicks.clear()
            keyClick(data.key)
            const heard = clicks.count
            clicks.target = null
            bar.destroy()
            wait(50)
            compare(heard, 1)
        }

        // while the disk step waits for the stick's check nothing is written
        function test_setup_can_be_left_only_while_the_stick_is_checked() {
            const made = Qt.createComponent("../../etc/calamares/branding/raye/calamares-sidebar.qml")
            const before = ViewManager.currentStepIndex
            ViewManager.currentStepIndex = S.steps.indexOf("installing")
            const bar = made.createObject(root, { width: 1280 })
            const box = Array.from(bar.data).find(item => item.title === t("quitTitle"))
            verify(!bar.closable)
            Global.values = { rayeStickWait: true }
            tryVerify(() => bar.closable, 3000)
            box.ask()
            tryVerify(() => box.visible)
            Global.values = { rayeStickWait: false }
            tryVerify(() => !bar.closable, 3000)
            tryVerify(() => !box.visible, 3000)
            bar.destroy()
            ViewManager.currentStepIndex = before
        }
        // the page of the install says what it waits for, without a number
        function test_the_installing_page_says_that_the_stick_is_checked() {
            const made = Qt.createComponent("../../etc/calamares/branding/raye/show.qml")
            compare(made.status, Component.Ready, made.errorString())
            const show = made.createObject(root, { width: 1280, height: 700 })
            Global.values = { rayeStickWait: true }
            show.activatedInCalamares = true
            tryCompare(show, "shown", "installCheck", 3000)
            compare(show.position.step, 0)
            Global.values = {}
            tryVerify(() => show.shown !== "installCheck", 3000)
            show.destroy()
        }

        function test_a_stick_taken_out_opens_a_box_that_stays() {
            const made = Qt.createComponent("../../etc/calamares/branding/raye/calamares-sidebar.qml")
            compare(made.status, Component.Ready, made.errorString())
            const bar = made.createObject(root, { width: 1280 })
            const box = Array.from(bar.data).find(item => item.objectName === "stickBox")
            verify(box && !box.visible && box.stays)
            box.ask()
            tryVerify(() => box.visible)
            box.hide()
            bar.destroy()
        }
        function test_language() {
            const page = load("Language", "language")
            const list = reach("the languages", t("languageTitle"))
            compare(list.words(), t("rowChosen", ["English"]))
            keyClick(Qt.Key_Down)
            compare(list.words().split(",")[0], "Français", "a hidden row is passed by")
            compare(config.localeIndex, 0, "an arrow alone picks nothing")
            keyClick(Qt.Key_Return)
            compare(config.localeIndex, 2)
            keyClick(Qt.Key_Home)
            keyClick(Qt.Key_Space)
            compare(config.localeIndex, 0)
        }
        function test_region() {
            const page = load("Region", "region")
            const search = reach("the search", t("regionSearch"))
            for (const c of "franc")
                keyClick(c)
            const list = reach("the countries", t("regionTitle"))
            compare(list.words(), "France")
            keyClick(Qt.Key_Return)
            compare(page.country.code, "FR")
            reach("the other time zones", t("notListed"))
            keyClick(Qt.Key_Return)
            compare(page.view, "manual")
            reach("the areas", t("zoneArea"))
            reach("the cities", t("zoneCity"))
            keyClick(Qt.Key_Return)
            compare(config.currentLocation.zone, "Lima")
        }
        function test_time_zones_of_a_country() {
            config.setCurrentLocation("America/Toronto")
            const page = load("Region", "region")
            page.view = "zones"
            const list = reach("the time zones", t("timeZone"))
            verify(list.words().indexOf("selected") > 0, list.words())
            keyClick(Qt.Key_Down)
            keyClick(Qt.Key_Return)
            verify(config.currentLocation.zone !== "Toronto")
        }
        function test_keyboard() {
            layouts.currentIndex = 0
            const page = load("Keyboard", "keyboard")
            reach("the layouts", t("keyboardTitle"))
            keyClick(Qt.Key_Down)
            keyClick(Qt.Key_Return)
            compare(layouts.currentIndex, 1)
            reach("the type", t("variant") + ", " + t("change"))
            keyClick(Qt.Key_Return)
            reach("the types", t("variant"))
            keyClick(Qt.Key_End)
            keyClick(Qt.Key_Return)
            compare(variants.currentIndex, 1)
            reach("the second layout", t("addSecond"))
        }
        function test_wifi() {
            PlasmaNM.World.connectivity = 1
            PlasmaNM.World.wireless = true
            PlasmaNM.World.wired = false
            const row = (ssid) => ({ Ssid: ssid, ConnectionPath: "", DevicePath: "/d/2", SpecificPath: "/ap/" + ssid,
                                     ConnectionState: 0, SecurityType: 2, Signal: 80 })
            PlasmaNM.World.rows = [row("Home"), row(""), row("Cafe")]
            const page = load("Network", "network")
            const list = reach("the networks", "Wi-Fi")
            verify(list.words().indexOf("Home") === 0, list.words())
            keyClick(Qt.Key_Down)
            verify(list.words().indexOf("Cafe") === 0, list.words())
            keyClick(Qt.Key_Return)
            compare(page.asking, "Cafe")
            compare(focused().objectName, "keyField")
            reach("its button or the way on", t("noInternet"))
        }
        function test_disk() {
            const page = load("Disk", "disk")
            const gib = 1024 * 1024 * 1024
            page.report = { firmware: "efi", disks: [{ node: "/dev/sda", model: "Old", name: "Old", where: "inside",
                size: 64 * gib, sector: 512, first: 2048, last: 64 * gib / 512 - 34, id: "a", serial: "", empty: false,
                parts: [{ node: "/dev/sda1", start: 2048, sectors: 40 * gib / 512, os: "Windows" }], blocked: "",
                refused: [], options: [{ mode: "replace", node: "/dev/sda1", name: "Windows", bytes: 40 * gib },
                                       { mode: "erase" }] }] }
            page.scanning = false
            page.choose(0)
            wait(50)
            reach("the disk", "disk:/dev/sda")
            const erase = reach("the choice to erase", "Erase this disk")
            keyClick(Qt.Key_Return)
            compare(page.asking, 1, "erasing asks first")
            verify(page.question.text !== "")
            page.answerQuestion(true)
            verify(page.complete)
            tryVerify(() => root.Window.window.active, 5000, "the page has the keys again")
            const encrypt = reach("the encryption", "encrypt")
            keyClick(Qt.Key_Space)
            verify(encrypt.checked)
            compare(focused().objectName, "password")
            // and what has the focus is on show, down to the last box
            for (const name of ["password", "passwordAgain"]) {
                compare(focused().objectName, name)
                const field = focused()
                tryVerify(() => {
                    const top = field.mapToItem(page, 0, 0).y
                    return top > 200 && top + field.height < 680
                }, 1000, name + " is typed in unseen at " + field.mapToItem(page, 0, 0).y)
                keyClick(Qt.Key_Tab)
            }
        }
        function test_choices_of_the_other_pages_data() {
            return [
                { tag: "device name", file: "Device", step: "device", names: [t("deviceName")] },
                { tag: "user", file: "User", step: "user", names: ["fullName", "password", "passwordAgain", "hint"] },
                { tag: "sign-in", file: "SignIn", step: "signin", names: ["usePassword", "usePin"] },
                { tag: "questions", file: "Questions", step: "questions",
                  names: ["question1", "answer1", "question2", "answer2", "question3", "answer3"] },
                { tag: "desktop", file: "Desktop", step: "desktop", names: [t("desktopPlasma"), t("desktopHyprland"), t("desktopGnome"), t("desktopStandard")] },
                { tag: "last page", file: "Done", step: "done", names: [t("restartNow"), t("licences")] }]
        }
        function test_choices_of_the_other_pages(data) {
            load(data.file, data.step)
            for (const name of data.names)
                reach(name, name)
        }
        function test_the_summary_is_read_before_install() {
            const page = load("Ready", "ready")
            page.install = "erase"
            page.loses = "Everything on Old will be deleted."
            page.fullName = "Sam"
            verify(page.also.indexOf(page.loses) >= 0, "the warning is said with the title")
            reach("the disk card", t("readyDiskCard") + ". " + t("readyWhat") + ": " + t("readyWhatErase") + ". "
                  + t("readyEncryption") + ": " + t("readyNotEncrypted"))
            reach("the account card", t("readyAccountCard") + ". " + t("readyName") + ": Sam. " + t("readyDesktop") + ": Raye")
        }
        function test_the_network_page_says_when_the_pc_is_online() {
            PlasmaNM.World.wireless = false
            PlasmaNM.World.wired = true
            PlasmaNM.World.connectivity = 4
            const page = load("Network", "network")
            compare(page.also, t("wiredConnected") + ". " + t("online"))
            PlasmaNM.World.connectivity = 3
            compare(page.also, t("limited") )
        }
        function test_a_state_that_passes_by_is_not_said() {
            PlasmaNM.World.wireless = false
            PlasmaNM.World.wired = true
            PlasmaNM.World.connectivity = 4
            const page = load("Network", "network")
            const online = page.also
            tryCompare(page, "told", online, 2000)
            PlasmaNM.World.connectivity = 3
            const passing = page.also
            wait(200)
            verify(page.told !== passing, "said at once")
            PlasmaNM.World.connectivity = 1
            verify(page.also !== passing)
            tryCompare(page, "told", page.also, 3000)
        }
        function test_the_last_page_says_what_is_on_it() {
            const page = load("Done", "done")
            verify(page.also.indexOf(t("restartIn", [15])) === 0, page.also)
            page.kernelCode = "123456"
            verify(page.also.indexOf("1 2 3 4 5 6") > 0, page.also)
            verify(page.also.indexOf(t("restartIn", [15])) < 0, "it waits now")
        }
        function test_privacy() {
            load("Privacy", "privacy")
            const first = reach("the location switch", "Location")
            compare(first.Accessible.description, t("locationOn"))
            const was = first.checked
            keyClick(Qt.Key_Space)
            verify(first.checked !== was)
        }
    }
}
