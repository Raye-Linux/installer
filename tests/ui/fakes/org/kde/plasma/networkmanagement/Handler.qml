import QtQuick

QtObject {
    signal connectionActivationFailed(string path, string message)
    function requestScan() {}
    function activateConnection(path, device, specific) {}
    property var joined: []
    function removeConnection(path) {}
    function addAndActivateConnection(device, specific, key) { joined = joined.concat([key]) }
}
