// What the disk page says and sends, worked out from what raye-disks found.
// The rules of what may be offered are in rayedisk_core.py: this only turns
// one offer into words, a picture and the answer the install reads.
.pragma library
.import "../strings.js" as S

var GIB = 1024 * 1024 * 1024
var MIB = 1024 * 1024
var PASSPHRASE_MINIMUM = 8

// Windows says GB for what it counts in GiB, and so does Raye
function size(bytes, lang) {
    var gib = Number(bytes) / GIB
    var shown = gib >= 100 ? Math.round(gib) : Math.round(gib * 10) / 10
    var text = String(shown)
    return S.t(lang, "diskSize", [S.decimalComma(lang) ? text.replace(".", ",") : text])
}

function diskLabel(disk) {
    var model = disk.model || ""
    return model ? model + " (" + disk.node + ")" : disk.node
}

function diskLine(disk, lang) {
    return diskLabel(disk) + " · " + size(disk.size, lang)
}

// Where the disk is, as a heading, or inside a sentence ("inside this PC").
// Only raye-disks' "inside" is ever called inside.
function whereTitle(disk, lang) {
    switch (disk.where) {
    case "inside": return S.t(lang, "diskWhereInside")
    case "usb-stick": return S.t(lang, "diskWhereStick")
    case "usb-disk": return S.t(lang, "diskWhereExternal")
    case "card": return S.t(lang, "diskWhereCard")
    }
    return S.t(lang, "diskWhereUnknown")
}

function whereWords(disk, lang) {
    switch (disk.where) {
    case "inside": return S.t(lang, "diskInInside")
    case "usb-stick": return S.t(lang, "diskInStick")
    case "usb-disk": return S.t(lang, "diskInExternal")
    case "card": return S.t(lang, "diskInCard")
    }
    return S.t(lang, "diskInUnknown")
}

function pluggedIn(disk) {
    return ["usb-stick", "usb-disk", "card"].indexOf(disk.where) >= 0
}

// The order of the page: inside the PC, what can't be told, what is plugged in
function sorted(disks) {
    function rank(d) { return d.where === "inside" ? 0 : pluggedIn(d) ? 2 : 1 }
    return disks.map(function(d, i) { return [d, i] })
        .sort(function(a, b) { return rank(a[0]) - rank(b[0]) || a[1] - b[1] })
        .map(function(pair) { return pair[0] })
}

// The disk picked without asking: the only one there is, inside the PC
function onlyChoice(usable) {
    return usable.length === 1 && usable[0].where === "inside" ? 0 : -1
}

// "Samsung SSD 980, 931 GB", and for twins what tells them apart
function named(disk, disks, lang) {
    var words = [disk.name || disk.model || disk.node, size(disk.size, lang)]
    var twins = (disks || []).filter(function(d) {
        return d.node !== disk.node && (d.name || d.model) === (disk.name || disk.model) })
    if (twins.length > 0) {
        var end = String(disk.serial || "").slice(-4)
        var alone = end !== "" && twins.every(function(d) { return String(d.serial || "").slice(-4) !== end })
        words.push(alone ? S.t(lang, "diskSerialEnds", [end]) : String(disk.node).replace("/dev/", ""))
    }
    return words.join(", ")
}

// "Windows 11 · 212 GB used", "your files: 40 GB used", "empty"
function contents(disk, lang) {
    if (disk.empty)
        return S.t(lang, "diskOnEmpty")
    var systems = []
    var used = 0
    var parts = disk.parts || []
    for (var i = 0; i < parts.length; ++i) {
        var system = parts[i].os_name || parts[i].os || ""
        if (system && systems.indexOf(system) < 0)
            systems.push(system)
        used += Number(parts[i].used) || 0
    }
    // less than what an empty volume writes about itself is nobody's files
    var counted = used >= GIB / 10
    if (systems.length === 0)
        return counted ? S.t(lang, "diskOnFiles", [size(used, lang)]) : S.t(lang, "diskOnSomething")
    return systems.join(", ") + (counted ? " · " + S.t(lang, "diskOnUsed", [size(used, lang)]) : "")
}

// The two or three lines under the heading of a disk's card
function cardText(disk, disks, lang) {
    var lines = [named(disk, disks, lang)]
    if (disk.blocked === "live")
        return lines.concat(S.t(lang, disk.where === "inside" ? "diskStartDisk" : "diskStartStick")).join("\n")
    if (disk.blocked) {
        var why = blockedText(disk.blocked, lang)
        return lines.concat(why.charAt(0).toUpperCase() + why.slice(1)).join("\n")
    }
    var on = contents(disk, lang)
    lines.push(on.charAt(0).toUpperCase() + on.slice(1))
    if (disk.where !== "inside" && !pluggedIn(disk))
        lines.push(S.t(lang, "diskUnknownLine"))
    return lines.join("\n")
}

// "Samsung SSD 980, 931 GB, inside this PC"
function placed(disk, disks, lang) {
    return named(disk, disks, lang) + ", " + whereWords(disk, lang)
}

// What the last page says in red, "" when nothing is deleted
function loses(disk, option, disks, lang) {
    if (option.mode === "erase")
        return S.t(lang, "readyLose", [placed(disk, disks, lang) + " (" + contents(disk, lang) + ")"])
    if (option.mode === "replace") {
        var said = S.t(lang, "readyLosePart", [systemName(option, lang), placed(disk, disks, lang)])
        return said.charAt(0).toUpperCase() + said.slice(1)
    }
    return ""
}

// What the person calls the thing a card changes: the system os-prober
// named, else the partition itself ("partition sda3 (ext4)"), never a bare
// file system name
function systemName(option, lang) {
    if (option.name)
        return option.name
    if (option.node)
        return S.t(lang, "diskReplacePartition", [String(option.node).replace("/dev/", ""),
                                                  option.fstype || size(option.bytes || 0, lang)])
    return S.t(lang, "diskThisPartition")
}

function title(option, disk, lang) {
    switch (option.mode) {
    case "shrink": return S.t(lang, "diskShrinkTitle", [systemName(option, lang)])
    case "free": return S.t(lang, "diskFreeTitle")
    case "replace": return S.t(lang, "diskReplaceTitle", [systemName(option, lang)])
    case "keep": return S.t(lang, "diskKeepTitle", [systemName(option, lang)])
    case "erase": return S.t(lang, disk.empty ? "diskEmptyTitle" : "diskEraseTitle")
    }
    return ""
}

function line(option, disk, lang) {
    switch (option.mode) {
    case "shrink": return S.t(lang, "diskShrinkLine", [systemName(option, lang)])
    case "free": return S.t(lang, "diskFreeLine", [size(option.bytes, lang)])
    case "replace": return S.t(lang, "diskReplaceLine", [systemName(option, lang), size(option.bytes, lang)])
    case "keep": return S.t(lang, "diskKeepLine", [systemName(option, lang), size(option.size, lang)])
    case "erase": return S.t(lang, disk.empty ? "diskEmptyLine" : "diskEraseLine")
    }
    return ""
}

// a choice that deletes something says so in red. Keeping the files is not
// red: its box still asks, with the folders it keeps listed.
function deletes(option, disk) {
    return option.mode === "replace" || (option.mode === "erase" && !disk.empty)
}

// "1,204" in English, "1 204" in French, "1.204" in German, as Windows
// writes a count
function count(number, lang) {
    var text = String(Math.round(Number(number)))
    var group = S.groupSeparator(lang)
    return text.replace(/\B(?=(\d{3})+(?!\d))/g, group)
}

// What "Replace and keep my files" keeps, one row per folder:
// [{ label: "Documents", detail: "3.2 GB · 1,204 files" }]. With several
// accounts each row says whose it is.
function kept(option, lang) {
    var rows = []
    var users = option.users || []
    for (var i = 0; i < users.length; ++i) {
        var folders = users[i].folders || []
        for (var j = 0; j < folders.length; ++j) {
            var kind = String(folders[j].kind)
            var name = S.t(lang, "folder" + kind.charAt(0).toUpperCase() + kind.slice(1))
            rows.push({ label: users.length > 1 ? S.t(lang, "confirmKeepFolder", [name, users[i].name]) : name,
                        detail: S.t(lang, "confirmKeepFiles", [size(folders[j].bytes, lang),
                                                              count(folders[j].files, lang)]) })
        }
    }
    // what comes along besides the folders
    var more = option.extras || {}
    if (more.wallpaper)
        rows.push({ label: S.t(lang, "keptWallpaper"), detail: "" })
    if (more.wifi > 0)
        rows.push({ label: S.t(lang, "keptWifi"), detail: S.t(lang, "keptWifiCount", [count(more.wifi, lang)]) })
    if (more.apps > 0)
        rows.push({ label: S.t(lang, "keptApps"), detail: S.t(lang, "keptAppsCount", [count(more.apps, lang)]) })
    return rows
}

// Next to Windows (made smaller, or free space beside it) Setup offers to
// bring its files over after the first sign-in: Settings opens on Files
// from Windows. Not when Windows goes: its files are kept another way.
function offersWindowsFiles(disk, option) {
    if (!disk || !option)
        return false
    var parts = disk.parts || []
    function windows(p) { return p.os === "Windows" && (!p.fstype || p.fstype === "ntfs") }
    if (option.mode === "shrink")
        return option.fstype === "ntfs" || parts.some(function(p) { return p.node === option.node && windows(p) })
    if (option.mode === "free")
        return parts.some(windows)
    return false
}

// What the rayesetupchoices job reads: "bring", "later", or "" when the
// question was not asked
function windowsFilesAnswer(disk, option, complete, checked) {
    if (!complete || !offersWindowsFiles(disk, option))
        return ""
    return checked ? "bring" : "later"
}

function refusedText(refusal, lang) {
    if (refusal.mode === "keep" && refusal.reason === "room")
        return S.t(lang, "diskKeepRoom", [refusal.name || S.t(lang, "diskThisPartition"),
                                          size(refusal.needed, lang), size(refusal.have, lang)])
    if (refusal.mode === "keep")
        return S.t(lang, "diskKeepUnreadable", [refusal.name || S.t(lang, "diskThisPartition")])
    if (refusal.reason === "old-table")
        return S.t(lang, "diskOldTable")
    if (refusal.reason === "full-table")
        return S.t(lang, "fullTable")
    if (refusal.reason === "shared-efi")
        return S.t(lang, "sharedEfi")
    // "%1 is encrypted": with no name, %1 is "this partition" and starts the
    // sentence. In French these sentences are masculine ("%1 est chiffré :
    // Raye ne peut pas le réduire"), so the word is "ce volume", never
    // "cette partition"
    var text = S.t(lang, S.findingKey(refusal.finding), [refusal.name || S.t(lang, "diskThisVolume")])
    return text.charAt(0).toUpperCase() + text.slice(1)
}

// The note under the size slider: Windows checks its disk afterwards,
// another Linux does not
function shrinkNote(option, lang) {
    return S.t(lang, option && option.fstype && option.fstype !== "ntfs" ? "diskShrinkNoteLinux" : "diskShrinkNote")
}

// The question asked before a card that deletes or resizes something is
// picked, as Windows asks before it deletes a partition. null: nothing to ask.
// Keeping files adds the list of what is kept (kept) and a line under it.
function confirm(option, disk, lang, disks) {
    if (!option)
        return null
    if (option.mode === "erase" && !disk.empty)
        return { title: S.t(lang, "confirmEraseTitle"),
                 text: S.t(lang, "confirmEraseText", [placed(disk, disks, lang)])
                       + (disk.keptFiles ? " " + S.t(lang, "confirmEraseFiles") : ""),
                 button: S.t(lang, "confirmErase"), danger: true }
    if (option.mode === "replace")
        return { title: S.t(lang, "confirmReplaceTitle", [systemName(option, lang)]),
                 text: S.t(lang, "confirmReplaceText", [systemName(option, lang), size(option.bytes, lang)]),
                 button: S.t(lang, "confirmReplace"), danger: true }
    if (option.mode === "keep")
        return { title: S.t(lang, "confirmKeepTitle", [systemName(option, lang)]),
                 text: S.t(lang, option.way === "home" ? "confirmKeepHome" : "confirmKeepStage",
                           [systemName(option, lang)]),
                 kept: kept(option, lang),
                 note: option.way === "home" ? "" : S.t(lang, "confirmKeepSafe", [systemName(option, lang)]),
                 button: S.t(lang, "confirmKeep"), danger: true }
    if (option.mode === "shrink")
        return { title: S.t(lang, "confirmShrinkTitle", [systemName(option, lang)]),
                 text: S.t(lang, "confirmShrinkText", [systemName(option, lang)]),
                 button: S.t(lang, "confirmShrink"), danger: false }
    return null
}

function blockedText(blocked, lang) {
    switch (blocked) {
    case "live": return S.t(lang, "diskBlockedLive")
    case "small": return S.t(lang, "diskBlockedSmall")
    case "in-use": return S.t(lang, "diskBlockedInUse")
    case "unreadable": return S.t(lang, "diskBlockedUnreadable")
    case "read-only": return S.t(lang, "diskBlockedReadOnly")
    }
    return ""
}

// What the last page says about the files Raye kept, from keep-result
// (written by the rayekeep job). "" when nothing was kept.
function keepResult(text, lang) {
    var result = null
    try { result = text ? JSON.parse(text) : null } catch (e) { result = null }
    if (!result)
        return ""
    if (result.ok)
        return S.t(lang, "keepDone", [result.name || S.t(lang, "diskThisPartition")])
    return S.t(lang, result.way === "home" ? "keepNotMoved" : "keepLeft")
}

// The disk as it is, and as it will be: parts of a bar, in order.
//   kinds: other, system (the one this choice changes), free, raye
// after is empty until something is chosen.
function bars(disk, option, keep, lang) {
    var parts = (disk.parts || []).slice().sort(function(a, b) { return a.start - b.start })
    var sector = disk.sector || 512
    var freeWord = S.t(lang, "diskFreeWord")
    var before = []
    var after = []
    function push(list, kind, bytes, label) {
        if (bytes > 0)
            list.push({ kind: kind, bytes: bytes, label: label })
    }
    // what is at each place on the disk, gaps counted
    var at = disk.first || 2048
    var layout = []
    for (var i = 0; i < parts.length; ++i) {
        if ((parts[i].start - at) * sector >= MIB)
            layout.push({ free: true, start: at, bytes: (parts[i].start - at) * sector })
        layout.push({ part: parts[i], bytes: parts[i].sectors * sector })
        at = parts[i].start + parts[i].sectors
    }
    var tail = (Number(disk.last) + 1 - at) * sector
    if (tail >= MIB)
        layout.push({ free: true, start: at, bytes: tail })

    var chosen = option && option.node ? option.node : ""
    for (var j = 0; j < layout.length; ++j) {
        var place = layout[j]
        if (place.free)
            push(before, "free", place.bytes, freeWord)
        else
            push(before, place.part.node === chosen ? "system" : "other", place.bytes,
                 place.part.os || place.part.label || "")
    }
    if (!option)
        return { before: before, after: after, total: disk.size }
    if (option.mode === "erase") {
        push(after, "raye", disk.size, "Raye")
        return { before: before, after: after, total: disk.size }
    }
    for (var k = 0; k < layout.length; ++k) {
        var here = layout[k]
        if (here.free) {
            // the gap behind a shrunk volume goes to Raye with it
            var behindShrunk = (option.mode === "shrink" || (option.mode === "keep" && option.way === "stage"))
                && k > 0 && layout[k - 1].part && layout[k - 1].part.node === option.node
            if (behindShrunk)
                continue
            if (option.mode === "free" && Number(option.start) >= here.start
                    && Number(option.start) < here.start + here.bytes / sector) {
                push(after, "raye", option.bytes, "Raye")
                push(after, "free", here.bytes - option.bytes, freeWord)
            } else {
                push(after, "free", here.bytes, freeWord)
            }
        } else if (here.part.node !== chosen) {
            push(after, "other", here.bytes, here.part.os || here.part.label || "")
        } else if (option.mode === "shrink") {
            push(after, "system", keep, here.part.os || here.part.label || "")
            push(after, "raye", option.total - keep, "Raye")
        } else if (option.mode === "keep" && option.way === "stage") {
            push(after, "raye", option.bytes, "Raye")
        } else {
            push(after, "raye", here.bytes, "Raye")
        }
    }
    return { before: before, after: after, total: disk.size }
}

function passphraseProblem(encrypt, first, second, lang) {
    if (!encrypt)
        return ""
    if (first.length < PASSPHRASE_MINIMUM)
        return S.t(lang, "diskPassShort", [PASSPHRASE_MINIMUM])
    if (first !== second)
        return S.t(lang, "diskPassMismatch")
    return ""
}

// What the line under the fields says. A field nobody typed in yet is not
// wrong yet: Next waits on passphraseProblem, the words wait on the typing.
function passphraseShown(encrypt, first, second, lang) {
    if (!encrypt || (first === "" && second === ""))
        return ""
    if (second === "" && first.length >= PASSPHRASE_MINIMUM)
        return ""
    return passphraseProblem(encrypt, first, second, lang)
}

// In words, for "Ready to install": what stays, what goes, what is made.
function details(disk, option, keep, encrypt, lang) {
    var lines = []
    if (option.mode === "erase") {
        lines.push(S.t(lang, "diskDetailErase", [diskLabel(disk)]))
    } else if (option.mode === "shrink") {
        lines.push(S.t(lang, "diskDetailShrink", [systemName(option, lang), size(keep, lang)]))
        lines.push(S.t(lang, "diskDetailRaye", [size(option.total - keep, lang)]))
    } else if (option.mode === "replace") {
        lines.push(S.t(lang, "diskDetailReplace", [systemName(option, lang), size(option.bytes, lang)]))
    } else if (option.mode === "keep") {
        lines.push(S.t(lang, "diskDetailKeep", [systemName(option, lang), size(option.size, lang)]))
    } else {
        lines.push(S.t(lang, "diskDetailRaye", [size(option.bytes, lang)]))
    }
    if (encrypt)
        lines.push(S.t(lang, "diskDetailEncrypted"))
    return lines.join("<br/>")
}

// What the rayedisk job reads. keep in whole MiB, as the page's slider moves.
function answer(disk, option, keep, encrypt, lang, disks) {
    var result = { mode: option.mode, disk: disk.node, id: disk.id, encrypt: !!encrypt,
                   install: option.mode === "erase" ? "erase"
                          : option.mode === "replace" || option.mode === "keep" ? "replace" : "alongside",
                   diskLabel: placed(disk, disks, lang),
                   loses: loses(disk, option, disks, lang),
                   plugged: pluggedIn(disk) ? named(disk, disks, lang) : "",
                   details: details(disk, option, keep, encrypt, lang) }
    if (option.mode === "shrink") {
        result.partition = option.node
        result.keep = keep
    } else if (option.mode === "replace" || option.mode === "keep") {
        result.partition = option.node
    } else if (option.mode === "free") {
        result.start = option.start
    }
    return result
}
