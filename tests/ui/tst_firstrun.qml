// The recovery key page of the welcome shown after the first sign-in
// (raye-first-run). Run by the same runner as tst_setup.qml (tests/ui).
//
// Why this test exists. Until 2026-11-06 the first window a person saw
// after an encrypted install was a kdialog --msgbox, written into
// ~/.config/autostart by the installer's encryption job. It carried the
// 48 digits that open the disk, in plain text, with one OK button: no way
// to copy them, no way to keep them, and not a Raye window at all --
// kdialog is a QtWidgets program and the Raye look is the QML module
// org.raye.setup, which it cannot load. That box was the product's first
// impression AND the screen holding the machine's most important secret.
//
// So this file asks of the page what a message box can never give: the
// Raye night behind it, the key in readable groups, a way to copy it and
// a way to keep a copy, a sentence saying why it matters, and a Done that
// waits until the person says they wrote it down.
//
// The key below is a FAKE of the right shape. The real one is never read
// by a test, never printed and never copied anywhere.
import QtQuick
import QtQuick.Window
import QtTest
import org.raye.setup
import org.raye.ui

import "../../app/firstrun/qml" as FirstRun
import "../../app/firstrun/qml/words.js" as W

Item {
    id: root
    width: 1280
    height: 800

    // eight groups of six digits, like the installer writes them
    readonly property string fakeKey: "111111-222222-333333-444444-555555-666666-777777-888888"

    function findByName(item, name) {
        if (!item)
            return null
        if (item.objectName === name)
            return item
        for (let i = 0; i < item.children.length; ++i) {
            const found = findByName(item.children[i], name)
            if (found)
                return found
        }
        return null
    }

    Loader {
        id: loader
        anchors.fill: parent
        asynchronous: false
        source: Qt.resolvedUrl("../../app/firstrun/qml/RecoveryKeyPage.qml")
        onLoaded: item.key = root.fakeKey
    }

    TestCase {
        id: suite
        name: "FirstRun"
        when: windowShown

        property Item page: loader.item

        function initTestCase() {
            // A missing page is the red this file was written for: say so
            // in words rather than let every check die on "null".
            verify(loader.status === Loader.Ready,
                   "app/firstrun/qml/RecoveryKeyPage.qml did not load: " + loader.source)
        }

        // The heart of the defect: a Raye window, not a message box.
        function test_it_is_a_raye_window_and_not_a_message_box() {
            const background = findByName(page, "night")
            verify(background, "the page has no Raye background behind it")
            compare(String(background.color), String(Theme.background))
            // and the type is setup's, not whatever style the session hands out
            const title = findByName(page, "title")
            verify(title, "the page has no title")
            compare(title.font.family, Theme.displayFamily)
            compare(title.color, Theme.textPrimary)
        }

        // A message box gives one OK button. These two are the point.
        function test_the_key_is_shown_and_copied_as_enrolled() {
            const shown = findByName(page, "keyText")
            verify(shown, "the key is not shown")
            compare(shown.text, root.fakeKey)
            compare(shown.Accessible.description, "111111, 222222, 333333, 444444, 555555, 666666, 777777, 888888")
            const copy = findByName(page, "copyButton")
            const save = findByName(page, "saveButton")
            verify(copy, "no way to copy the recovery key")
            verify(save, "no way to keep a copy of the recovery key")
            verify(copy.enabled)
            verify(save.enabled)
            let copied = 0
            page.copyWanted.connect(function () { copied += 1 })
            mouseClick(copy)
            compare(copied, 1)
            compare(page.handedToClipboard, root.fakeKey)
        }

        function test_it_says_why_the_key_matters() {
            const why = findByName(page, "why")
            verify(why, "the page does not say what the key is for")
            verify(why.text.length > 40, "one line is not an explanation: " + why.text)
            verify(why.text.toLowerCase().indexOf("disk") >= 0
                   || why.text.toLowerCase().indexOf("disque") >= 0,
                   "the explanation never mentions the disk: " + why.text)
        }

        // A real click, never toggle(): AbstractButton::toggle() does
        // not emit toggled(), so a check driven by toggle() can pass on a
        // page whose box is not wired to anything.
        function test_done_waits_until_the_person_ticked_the_box() {
            const done = findByName(page, "doneButton")
            const box = findByName(page, "savedCheck")
            verify(done, "the page has no Done button")
            verify(box, "the page never asks whether the key was written down")
            verify(!box.checked)
            verify(!done.enabled, "Done is offered before the key is saved")
            mouseClick(box)
            verify(box.checked)
            verify(done.enabled, "Done stays off after the box was ticked")
            let finished = 0
            page.finished.connect(function () { finished += 1 })
            mouseClick(done)
            compare(finished, 1)
        }

        // Closes the loop the table checks cannot: a slot really reads
        // the table, so a French install gets French words on screen.
        function test_the_words_on_screen_follow_the_language() {
            const heading = findByName(page, "title")
            const why = findByName(page, "why")
            page.lang = "en"
            const englishHeading = heading.text
            const englishWhy = why.text
            page.lang = "fr"
            verify(heading.text !== englishHeading, "the heading did not change language")
            verify(why.text !== englishWhy, "the explanation did not change language")
            verify(heading.text.indexOf("récupération") >= 0, heading.text)
            page.lang = "en"
            compare(heading.text, englishHeading)
        }

        // real screens: 1920x1080 and 1366x768, at 100 % and at 150 %, and a
        // very small one, where the page scrolls
        function test_everything_has_its_place_data() {
            const rows = []
            for (const lang of W.languages())
                for (const size of [[1920, 1080], [1280, 720], [1366, 768], [911, 512], [640, 360]])
                    rows.push({ tag: lang + " " + size[0] + "x" + size[1], lang: lang, w: size[0], h: size[1] })
            return rows
        }
        function test_everything_has_its_place(data) {
            loader.anchors.fill = null
            loader.width = data.w
            loader.height = data.h
            page.lang = data.lang
            waitForRendering(page)
            const x = item => item.mapToItem(page, 0, 0).x
            const y = item => item.mapToItem(page, 0, 0).y
            const buttons = ["copyButton", "saveButton", "laterButton", "doneButton"].map(name => findByName(page, name))
            for (const button of buttons) {
                compare(button.width, buttons[0].width, button.objectName)
                compare(button.height, buttons[0].height, button.objectName)
                verify(button.width >= button.implicitWidth, button.objectName + " is cut")
                verify(x(button) >= 24 && x(button) + button.width <= data.w - 24, button.objectName + " sticks out")
            }
            const title = findByName(page, "title")
            verify(title.contentWidth <= title.width, "the title sticks out")
            const digits = findByName(page, "keyText")
            for (let i = 0; i < 4; ++i)
                compare(digits.positionToRectangle(7 * i).y, digits.positionToRectangle(7 * i + 5).y, "group " + i + " is broken")
            verify(digits.contentWidth <= digits.width)
            // nothing of the page under Later and Done
            const sheet = findByName(page, "keySheet")
            verify(y(sheet) + sheet.height <= y(buttons[3]))
            verify(y(buttons[3]) + buttons[3].height <= data.h)
            const box = findByName(page, "savedCheck")
            if (data.h > 400)
                verify(y(box) + box.height <= y(sheet) + sheet.height, "the check box is out of view")
            page.forceActiveFocus()
            findByName(page, "copyButton").forceActiveFocus(Qt.TabFocusReason)
            box.forceActiveFocus(Qt.TabFocusReason)
            verify(y(box) + box.height <= y(sheet) + sheet.height + 0.5, "the check box cannot be reached")
        }
        function cleanup() {
            loader.anchors.fill = root
            page.lang = "en"
        }

        function test_escape_leaves_it_for_the_next_sign_in() {
            let postponed = 0
            page.postponed.connect(function () { postponed += 1 })
            page.forceActiveFocus()
            keyClick(Qt.Key_Escape)
            compare(postponed, 1)
        }
    }

    QtObject {
        id: keeper
        property int doneWrites: 0
        property int recoveryWrites: 0
        property bool canWrite: true
        property var launched: []
        property string savedLook: "windows11"
        property var lookWrites: []

        function currentLook() { return savedLook }

        function setLook(look) {
            lookWrites = lookWrites.concat([look])
            if (canWrite)
                savedLook = look
            return canWrite
        }

        function markWelcomeDone() {
            ++doneWrites
            return canWrite
        }

        function markSaved() {
            ++recoveryWrites
            return true
        }

        function openApp(app, args) {
            launched = [app, args]
            return true
        }

        function documentsFolder() { return "file:///tmp" }
        function suggestedName() { return "test.txt" }
    }

    Component {
        id: welcomeWindow
        FirstRun.Main { visibility: Window.Windowed; width: 1280; height: 800 }
    }

    TestCase {
        name: "Welcome"
        when: windowShown

        property string language: ""
        function initTestCase() { language = Theme.language }
        function cleanup() { Theme.language = language }

        function click(window, name) {
            const button = findByName(window.contentItem, name)
            verify(button && button.visible, name)
            waitForRendering(window.contentItem)
            mouseClick(button)
        }

        function init() {
            keeper.doneWrites = 0
            keeper.recoveryWrites = 0
            keeper.canWrite = true
            keeper.launched = []
            keeper.savedLook = "windows11"
            keeper.lookWrites = []
        }

        function open(properties) {
            const window = createTemporaryObject(welcomeWindow, root, Object.assign({ keeper: keeper }, properties || {}))
            verify(window)
            tryCompare(window, "visible", true)
            return window
        }

        function test_the_style_is_chosen_on_its_picture() {
            const window = open()
            const eleven = findByName(window.contentItem, "lookWindows11")
            const ten = findByName(window.contentItem, "lookWindows10")
            const seven = findByName(window.contentItem, "lookWindows7")
            verify(eleven && eleven.visible && ten && ten.visible && seven && seven.visible)
            // the name first, then the line that helps to choose
            compare(eleven.text, "Raye")
            compare(ten.text, "Tiles")
            compare(seven.text, "Glass")
            for (const card of [eleven, ten, seven]) {
                const line = findByName(card, "line")
                verify(line && line.visible && line.text !== "")
            }
            // Raye is the default, as on a fresh install
            verify(eleven.checked && !ten.checked)
            // the picture is there, for the mode the desktop is in
            for (const card of [eleven, ten, seven]) {
                const picture = findByName(card, "picture")
                verify(picture, "no picture of the style")
                tryCompare(picture, "status", Image.Ready)
                verify(String(picture.source).indexOf(Tokens.night ? "night" : "day") > 0, picture.source)
            }
            click(window, "lookWindows10")
            compare(keeper.lookWrites, ["windows10"])
            compare(keeper.savedLook, "windows10")
            verify(ten.checked && !eleven.checked)
            compare(window.errorKey, "")
            click(window, "lookWindows11")
            compare(keeper.lookWrites, ["windows10", "windows11"])
            verify(eleven.checked && !ten.checked)
            click(window, "lookWindows7")
            compare(keeper.savedLook, "windows7")
            verify(seven.checked && !eleven.checked)
        }

        function test_the_recovery_key_is_dark_and_the_welcome_like_the_desktop() {
            const recovery = open({ recoveryKey: root.fakeKey })
            compare(Tokens.forceMode, "night")
            recovery.destroy()
            const window = open()
            tryCompare(Tokens, "forceMode", Tokens._scheme.night ? "night" : "day")
            compare(Tokens.night, Tokens._scheme.night)
        }

        function test_a_look_that_cannot_be_saved_says_so() {
            const window = open()
            keeper.canWrite = false
            click(window, "lookWindows10")
            compare(window.errorKey, "welcomeSaveError")
            // the page shows what is really saved
            verify(findByName(window.contentItem, "lookWindows11").checked)
            const line = findByName(window.contentItem, "errorLine")
            verify(line && line.visible)
            compare(line.text, W.t(Theme.language, "welcomeSaveError"))
        }

        function test_every_button_opens_its_place_and_the_page_stays() {
            const window = open()
            const places = [
                ["openDrivers", "raye-settings", ["update/drivers"]],
                ["openUpdates", "raye-settings", ["update"]],
                ["openApps", "raye-store", []],
                ["openAccount", "raye-settings", ["accounts/raye-account"]]
            ]
            for (const place of places) {
                // the last one is below the edge of this wide window
                findByName(window.contentItem, "sheet").show(findByName(window.contentItem, place[0]))
                click(window, place[0])
                compare(keeper.launched, [place[1], place[2]])
                verify(window.visible)
            }
            compare(keeper.doneWrites, 0)
        }

        function cutText(item) {
            return item.truncated === true || Array.from(item.children).some(cutText)
        }

        // the buttons are one column: one width, one right edge, no cut word
        function test_the_buttons_are_one_column_data() {
            return ["en", "fr", "de", "ru", "uk", "es", "pt", "it", "hu"].map(language => ({ tag: language }))
        }
        function test_the_buttons_are_one_column(data) {
            Theme.language = data.tag
            const window = open()
            waitForRendering(window.contentItem)
            const buttons = ["openDrivers", "openUpdates", "openApps", "openAccount", "closeButton"]
                .map(name => findByName(window.contentItem, name))
            const right = button => button.mapToItem(window.contentItem, button.width, 0).x
            const top = button => button.mapToItem(window.contentItem, 0, 0).y
            for (const button of buttons) {
                compare(button.width, buttons[0].width, button.objectName)
                compare(button.height, buttons[0].height, button.objectName)
                fuzzyCompare(right(button), right(buttons[0]), 0.5, button.objectName)
                verify(button.width >= button.implicitWidth, button.objectName)
                verify(!cutText(button), button.objectName)
            }
            for (let i = 2; i < 4; ++i)
                fuzzyCompare(top(buttons[i]) - top(buttons[i - 1]), top(buttons[1]) - top(buttons[0]), 0.5)
        }

        // three buttons say "Open Settings": a reader says which is which
        function test_every_button_has_its_own_spoken_name() {
            const window = open()
            const said = ["openDrivers", "openUpdates", "openApps", "openAccount"]
                .map(name => findByName(window.contentItem, name).Accessible.name)
            compare(said, ["Open Settings, Drivers", "Open Settings, Updates", "Open the Store, Apps", "Open Settings, Raye account"])
        }

        // the window's own X counts too: a page closed once does not come back
        function test_closing_keeps_it_closed_data() {
            return [{ tag: "button", x: false }, { tag: "window", x: true }]
        }
        function test_closing_keeps_it_closed(data) {
            const window = open()
            if (data.x)
                window.close()
            else
                click(window, "closeButton")
            compare(keeper.doneWrites, 1)
            tryCompare(window, "visible", false)
        }

        // it says so once, and never locks anybody in
        function test_a_close_that_cannot_be_saved_says_so_then_closes() {
            const window = open()
            keeper.canWrite = false
            click(window, "closeButton")
            verify(window.visible)
            compare(window.errorKey, "welcomeSaveError")
            click(window, "closeButton")
            tryCompare(window, "visible", false)
        }

        function test_everything_can_be_reached_with_the_keyboard() {
            const window = open()
            window.requestActivate()
            tryCompare(window, "active", true)
            const wanted = ["lookWindows11", "lookWindows10", "lookWindows7", "openDrivers", "openUpdates",
                            "openApps", "openAccount", "closeButton"]
            const met = []
            for (let i = 0; i < 14; ++i) {
                keyClick(Qt.Key_Tab)
                if (window.activeFocusItem && wanted.indexOf(window.activeFocusItem.objectName) >= 0)
                    met.push(window.activeFocusItem.objectName)
            }
            for (const name of wanted)
                verify(met.indexOf(name) >= 0, name + " is never reached: " + met)
        }

        // nothing is cut off or on top of something else, whatever the language and the screen
        function test_it_fits_data() {
            const rows = []
            for (const lang of W.languages())
                for (const size of [[1008, 700], [800, 520]])
                    rows.push({ tag: lang + " " + size[0], lang: lang, w: size[0], h: size[1] })
            return rows
        }
        function test_it_fits(data) {
            Theme.language = data.lang
            const window = open({ width: data.w, height: data.h })
            waitForRendering(window.contentItem)
            const sheet = findByName(window.contentItem, "sheet")
            verify(sheet)
            const footer = findByName(window.contentItem, "footer")
            verify(sheet.mapToItem(null, 0, 0).y + sheet.height <= footer.mapToItem(null, 0, 0).y + 0.5)
            for (const name of ["Drivers", "Updates", "Apps", "Account"]) {
                const button = findByName(window.contentItem, "open" + name)
                const line = findByName(window.contentItem, "line" + name)
                verify(line.mapToItem(null, 0, 0).x + line.width <= button.mapToItem(null, 0, 0).x, name)
                verify(button.mapToItem(null, 0, 0).x + button.width <= data.w - 24, name)
                verify(!line.truncated, name)
            }
        }

        // the height the window asks for shows every line without scrolling
        function test_the_wanted_height_shows_everything() {
            for (const lang of W.languages()) {
                Theme.language = lang
                const window = open({ width: 944, height: 400 })
                waitForRendering(window.contentItem)
                window.height = findByName(window.contentItem, "welcomePage").wantedHeight
                const mark = findByName(window.contentItem, "scrollMark")
                tryCompare(mark, "visible", false, 2000, lang)
                window.destroy()
            }
        }

        // the names of the two styles are seen without scrolling on 1366x768
        // at 150 %, and a mark says the page goes on
        function test_a_low_window_shows_both_styles_whole() {
            for (const lang of W.languages()) {
                Theme.language = lang
                const window = open({ width: 863, height: 400 })
                waitForRendering(window.contentItem)
                const footer = findByName(window.contentItem, "footer")
                const picture = findByName(window.contentItem, "lookWindows10")
                verify(picture.mapToItem(null, 0, picture.height).y <= footer.mapToItem(null, 0, 0).y, lang)
                verify(findByName(window.contentItem, "scrollMark").visible)
                window.destroy()
            }
        }

        function test_recovery_comes_first() {
            const window = open({ recoveryKey: root.fakeKey })
            const page = findByName(window.contentItem, "welcomePage")
            verify(!page.visible)
            click(window, "savedCheck")
            click(window, "doneButton")
            compare(keeper.recoveryWrites, 1)
            compare(keeper.doneWrites, 0)
            verify(page.visible)
        }

        function test_closing_the_recovery_page_is_not_the_welcome_done() {
            const window = open({ recoveryKey: root.fakeKey })
            window.close()
            compare(keeper.doneWrites, 0)
            tryCompare(window, "visible", false)
        }
    }

    // The words of the page, both languages. t() falls back to English on
    // a key the table does not carry, so a forgotten French line reads as
    // an English sentence and never as "heading" -- which means nothing
    // on screen would point at it. These checks are what does.
    TestCase {
        name: "FirstRunWords"

        function test_both_languages_carry_the_same_keys() {
            compare(W.languages(), ["de", "en", "es", "fr", "hu", "it", "pt_BR", "ru", "uk"])
            compare(W.keys("fr"), W.keys("en"))
            compare(W.keys("ru"), W.keys("en"))
            compare(W.keys("uk"), W.keys("en"))
            const recoveryKeys = W.keys("de")
            for (const lang of ["es", "pt_BR", "it"])
                compare(W.keys(lang), recoveryKeys, lang)
            verify(W.keys("en").length >= 9)
        }

        function test_nothing_is_left_untranslated() {
            const same = W.keys("en").filter(function (k) {
                return W.t("fr", k) === W.t("en", k)
            })
            compare(same, [], "these read the same in both languages: " + same)
        }

        function test_an_unknown_key_falls_back_to_english_text() {
            compare(W.t("ja", "done"), W.t("en", "done"))
            compare(W.t("de", "done"), "Fertig")
            compare(W.t("ja", "sheetBody"), W.t("en", "sheetBody"))
            compare(W.t("en", "nosuchkey"), "")
        }
    }
}
