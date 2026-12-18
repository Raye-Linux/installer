// The PIN rules of raye-signind (raye-settings data/signin/raye_signin.py):
// 4 to 12 digits 0-9, not all the same and not one long run up or down.
.pragma library

function problem(pin) {
    pin = String(pin)
    if (pin.length < 4 || pin.length > 12)
        return "length"
    if (!/^[0-9]+$/.test(pin))
        return "digits"
    var steps = {}
    for (var i = 1; i < pin.length; i++)
        steps[pin.charCodeAt(i) - pin.charCodeAt(i - 1)] = true
    var keys = Object.keys(steps)
    if (keys.length === 1 && (keys[0] === "0" || keys[0] === "1" || keys[0] === "-1"))
        return "simple"
    return ""
}
