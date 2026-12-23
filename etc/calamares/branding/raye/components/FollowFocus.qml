// Keeps what has the focus on show in a page that scrolls: Tab goes on
// below the edge, and a box that opens there would be typed in unseen.
//
//   Flickable { id: scroller; FollowFocus { view: scroller } }
import QtQuick
import QtQuick.Window

Item {
    id: follow

    required property Flickable view
    // what stands around a field is read with it: its name, the line below
    property int around: 40

    function show() {
        const item = view.Window.activeFocusItem
        for (let at = item; at !== view.contentItem; at = at.parent) {
            if (!at)
                return
        }
        const top = item.mapToItem(view.contentItem, 0, 0).y
        const highest = Math.max(0, top - around)
        const lowest = Math.min(top + item.height + around, view.contentHeight) - view.height
        if (view.contentY > highest || lowest > highest)
            view.contentY = highest
        else if (view.contentY < lowest)
            view.contentY = lowest
    }

    Connections {
        target: follow.Window.window
        function onActiveFocusItemChanged() { soon.restart() }
    }
    // a tick opens boxes: once they have their place
    Timer {
        id: soon
        interval: 50
        onTriggered: follow.show()
    }
}
