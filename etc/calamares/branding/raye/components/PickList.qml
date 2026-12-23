// A list a page picks one row from: languages, countries, networks.
//
// One Tab stop. The arrow keys, Home and End move in it and pass by rows a
// search hides; Enter or Space does what a click on the row does. The row
// the keys are on has the focus, so the screen reader says it.
//
//   PickList { model: zones; chosenIndex: 3; delegate: ListRow { ... } }
//
// A delegate that is more than its row names it: property Item keyRow.
import QtQuick
import QtQuick.Controls
import QtQuick.Window

import "../strings.js" as S

ListView {
    id: list

    // where the keys start: the row that is picked now
    property int chosenIndex: -1
    property string lang: S.current(Qt.locale())

    function place() {
        // focus can come before the rows are made; a new index makes its row
        currentIndex = -1
        currentIndex = chosenIndex
        if (chosenIndex < 0 || !row() || !row().visible)
            jump(0, 1)
        say(false)
    }
    function row() {
        return currentItem ? currentItem.keyRow || currentItem : null
    }
    function words() {
        const now = row()
        if (!now)
            return ""
        const said = now.Accessible.name + (now.detail ? ", " + now.detail : "")
        return now.highlighted ? S.t(lang, "rowChosen", [said]) : said
    }
    // to the first row on show from `index` on, in that direction
    function jump(index, direction) {
        const before = currentIndex
        for (let i = index; i >= 0 && i < count; i += direction) {
            // the reader says every row the keys touch: pass by hidden ones
            const known = itemAtIndex(i)
            if (known && !(known.keyRow || known).visible)
                continue
            currentIndex = i
            if (row() && row().visible)
                return
        }
        currentIndex = before
    }
    // the keys are on a row, not in a password box inside it
    function onRow() {
        const now = Window.activeFocusItem
        return now !== null && (now === list || now === currentItem)
    }
    function move(event, index, direction) {
        event.accepted = onRow()
        if (!event.accepted)
            return
        jump(index, direction)
        say(false)
    }
    function pick(event) {
        event.accepted = onRow()
        if (!event.accepted || !row() || !row().visible)
            return
        row().clicked()
        say(true)
    }
    // A picked row is said whole: picking may translate the page. On the
    // way in the reader says the row itself, only not that it is picked.
    function say(whole) {
        saying.whole = whole
        saying.restart()
    }

    clip: true
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar {}
    activeFocusOnTab: true
    keyNavigationEnabled: false
    highlightMoveDuration: 0
    currentIndex: -1
    Accessible.role: Accessible.List

    onChosenIndexChanged: currentIndex = chosenIndex
    Component.onCompleted: currentIndex = chosenIndex
    onActiveFocusChanged: {
        if (activeFocus && onRow())
            place()
    }

    Keys.onUpPressed: event => move(event, currentIndex - 1, -1)
    Keys.onDownPressed: event => move(event, currentIndex + 1, 1)
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Home)
            move(event, 0, 1)
        else if (event.key === Qt.Key_End)
            move(event, count - 1, -1)
        else
            event.accepted = false
    }
    Keys.onReturnPressed: event => pick(event)
    Keys.onEnterPressed: event => pick(event)
    Keys.onSpacePressed: event => pick(event)

    Timer {
        id: saying
        property bool whole: false
        interval: 200
        onTriggered: {
            if (!list.activeFocus || !list.onRow() || !list.row())
                return
            if (whole)
                list.Accessible.announce(list.words(), Accessible.Polite)
            else if (list.row().highlighted)
                list.Accessible.announce(S.t(list.lang, "rowChosen", [""]).replace(/^[,\s]+/, ""), Accessible.Polite)
        }
    }
}
