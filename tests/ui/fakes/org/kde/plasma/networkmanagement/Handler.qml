import QtQuick

QtObject {
    signal connectionActivationFailed(string path, string message)
    function requestScan() {}
    function activateConnection(path, device, specific) {}
    property var joined: []
    property var removed: []
    function removeConnection(path) { removed = removed.concat([path]) }
    function addAndActivateConnection(device, specific, key) { joined = joined.concat([key]) }
}
