import QtQml

QtObject {
    required property var keeper
    required property string recoveryKey

    Component.onCompleted: Qt.callLater(function () {
        const args = Qt.application.arguments
        if (recoveryKey !== "111111-222222-333333-444444-555555-666666-777777-888888") {
            Qt.exit(2)
        } else if (args.length > 1) {
            Qt.exit(keeper.saveCopy(args[1], recoveryKey, "Keep this copy safe.") ? 0 : 3)
        } else {
            Qt.exit(42)
        }
    })
}
