# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads the disks into the shape rayedisk_core works on. Read only.

Used twice: by raye-disks for the page, and by the job right before it
writes, so the plan is made against the disk as it is now.
"""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import time

import rayedisk_extras as extras
import rayedisk_keep as keep
import rayedisk_where as place
from rayedisk_core import (ESP_TYPE, HIDDEN_TYPES, LINUX_FS, Refused, btrfs_info, bytes_of_ntfsresize,
                           ext_info, ext_minimum)

# Root's own folder (see rayedisk_apply): where another system's volumes
# are looked at, read only, for the files Raye can keep.
LOOK_DIR = "/run/raye-setup-root/look"


def look_dir():
    # the tests point it at a folder of their own
    return os.environ.get("RAYE_LOOK_DIR") or LOOK_DIR

LIVE_MOUNTS = {"/cdrom", "/run/live/medium", "/isodevice", "/lib/live/mount/medium", "/usr/lib/live/mount/medium"}
# lsblk calls these "disk" too; zram is the live session's own memory
NOT_DISKS = ("/dev/zram", "/dev/ram", "/dev/loop")


def run_text(argv, timeout=60):
    """(exit code, stdout) of a command that only reads."""
    try:
        done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              stdin=subprocess.DEVNULL, timeout=timeout, text=True, errors="replace")
        return done.returncode, done.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def number_of(node):
    found = re.search(r"(\d+)$", node)
    return int(found.group(1)) if found else 0


def table_of(node, run=run_text):
    """sfdisk's view of a disk's table, None when sfdisk gave none.

    None is both "no table" and "could not read it": read_disk tells them apart.
    """
    code, text = run(["sfdisk", "--json", node])
    if code != 0 or not text.strip():
        return None
    try:
        return json.loads(text).get("partitiontable") or None
    except (ValueError, AttributeError):
        return None


def signatures_of(node, run=run_text):
    """What wipefs finds on the disk itself, [] for nothing, None when it could not look."""
    code, text = run(["wipefs", "--no-act", "--json", node])
    if code != 0:
        return None
    if not text.strip():
        return []
    try:
        return [str(s.get("type") or "") for s in json.loads(text).get("signatures", [])]
    except (ValueError, AttributeError):
        return None


# What says which disk this is. Nothing the install itself changes (the
# table's id, a filesystem's UUID): this is checked again between writes.
HARDWARE_KEYS = ("ID_SERIAL", "ID_SERIAL_SHORT", "ID_WWN_WITH_EXTENSION", "ID_WWN", "ID_PATH", "ID_MODEL")


def hardware_of(node, run=run_text):
    """Serial, WWN, where it is plugged in and its size, "" when that can't be read."""
    code, text = run(["udevadm", "info", "--query=property", "--name=" + node])
    if code != 0 or not text.strip():
        return ""
    props = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            props[key.strip()] = value.strip()
    code, size = run(["blockdev", "--getsize64", node])
    if code != 0 or not size.strip().isdigit():
        return ""
    return ";".join([f"{key}={props.get(key, '')}" for key in HARDWARE_KEYS] + ["size=" + size.strip()])


def fingerprint(node, size, signature, run=run_text, hardware="", uuid=""):
    """The disk as the page saw it: which hardware, and what is on it."""
    code, text = run(["sfdisk", "--dump", node])
    if code != 0:
        text = f"none {size} {signature or ''} {uuid or ''}"
    return hashlib.sha256((hardware + "\n" + text).encode()).hexdigest()


def preflight_findings(run=run_text):
    """raye-preflight's lines, {device: [findings]}, None when it did not run."""
    code, text = run(["/usr/libexec/raye-preflight"], timeout=120)
    if code != 0:
        return None
    found = {}
    for line in text.splitlines():
        words = line.split()
        if len(words) == 2:
            found.setdefault(words[1], []).append(words[0])
    return found


def os_names(run=run_text):
    """What os-prober recognises, {device: name}. Slow, the page only."""
    code, text = run(["os-prober"], timeout=120)
    names = {}
    for line in text.splitlines():
        fields = line.split(":")
        if len(fields) >= 3:
            names[fields[0].split("@")[0]] = fields[1]
    return names


def ntfs_minimum(node, run=run_text):
    """What ntfsresize says this volume could shrink to, None when it refuses."""
    code, text = run(["ntfsresize", "--info", "--no-progress-bar", node], timeout=300)
    return bytes_of_ntfsresize(text) if code == 0 else None


def linux_details(node, fstype, run=run_text):
    """(findings, minimum bytes, btrfs device id) of an unmounted Linux volume.

    Read only: dumpe2fs, resize2fs -P and btrfs dump-super only look.
    A minimum of None means it is not offered for shrinking.
    """
    if fstype == "btrfs":
        code, text = run(["btrfs", "inspect-internal", "dump-super", node])
        info = btrfs_info(text) if code == 0 else None
        if info is None:
            return [], None, None
        if info["devices"] > 1:
            return ["btrfs-multi"], None, None
        if info["log"]:
            # a log tree left behind: the system was not shut down cleanly
            return ["linux-check"], None, None
        return [], info["used"], info["devid"]
    code, text = run(["dumpe2fs", "-h", node])
    info = ext_info(text) if code == 0 else None
    if info is None:
        return [], None, None
    if not info["clean"]:
        return ["linux-check"], None, None
    code, text = run(["resize2fs", "-P", node])
    return [], ext_minimum(text, info["block"]) if code == 0 else None, None


def is_windows(node, run=run_text):
    code, _ = run(["ntfsls", "--force", "--path", "/Windows/System32", node])
    return code == 0


# raye-disk-guard's notes: the disks it closed for writing itself
GUARD = "/run/raye-disk-guard"


def guarded(node):
    """Read only because Raye runs from the stick: the install opens it."""
    return os.path.exists(os.path.join(GUARD, os.path.basename(os.path.realpath(node))))


def _mounts(device):
    return [m for m in device.get("mountpoints") or [] if m]


def _below(device):
    """Everything lsblk shows under a device, at any depth."""
    for child in device.get("children") or []:
        yield child
        yield from _below(child)


def _unknown_findings(entry, fstype):
    """What raye-preflight would have had to rule out, when it never ran."""
    if str(entry.get("type", "")).upper() == ESP_TYPE:
        return ["shared-efi"]
    if fstype == "ntfs":
        return ["ntfs-unknown"]
    if fstype in LINUX_FS:
        # a hibernated Linux is only seen by raye-preflight
        return ["linux-unknown"]
    return []


def read_disk(blk, findings, names, run=run_text, look=True):
    """One disk from lsblk's tree and sfdisk's table.

    What is mounted on the disk and what holds it come from lsblk's whole tree,
    never only from the partitions sfdisk listed: a table sfdisk cannot read
    must not hide the stick Raye started from, or a volume that is open.
    """
    node = blk["path"]
    children = blk.get("children") or []
    below = list(_below(blk))
    holders = sorted({c["type"] for c in below if c.get("type") != "part"})
    live = any(set(_mounts(d)) & LIVE_MOUNTS for d in [blk] + below)
    hardware = hardware_of(node, run)

    table = table_of(node, run)
    unreadable = not hardware
    if table is None:
        # No table, or one sfdisk can't read. Only what wipefs read without
        # error and found nothing but the disk's own filesystem is "none".
        found = signatures_of(node, run)
        own = {blk.get("fstype") or ""}
        if found is None or set(found) - own or any(c.get("type") == "part" for c in children):
            unreadable = True
        table = {}
    listed = {entry["node"] for entry in table.get("partitions", [])}
    if any(c.get("type") == "part" and c["path"] not in listed for c in children):
        # the kernel knows a partition the table doesn't: a mount on it
        # would go unseen
        unreadable = True

    parts_by_node = {c["path"]: c for c in children if c.get("type") == "part"}
    parts = []
    for entry in table.get("partitions", []):
        info = parts_by_node.get(entry["node"], {})
        mounts = _mounts(info)
        found = (findings.get(entry["node"], []) if findings is not None
                 else _unknown_findings(entry, info.get("fstype")))
        part = {"node": entry["node"], "number": number_of(entry["node"]),
                "start": int(entry["start"]), "sectors": int(entry["size"]),
                "type": str(entry.get("type", "")), "name": entry.get("name") or "",
                "fstype": info.get("fstype") or "", "label": info.get("label") or "",
                "uuid": info.get("uuid") or "", "partuuid": info.get("partuuid") or "",
                "mounted": bool(mounts), "open_at": mounts[0] if mounts else "", "findings": found}
        if look:
            if part["fstype"] == "ntfs" and not part["findings"]:
                part["shrink_minimum"] = ntfs_minimum(entry["node"], run)
                if part["shrink_minimum"] and is_windows(entry["node"], run):
                    part["os"] = "Windows"
            if entry["node"] in names and "os" not in part:
                part["os"] = names[entry["node"]]
        elif part["fstype"] == "ntfs" and not part["findings"]:
            part["shrink_minimum"] = ntfs_minimum(entry["node"], run)
        if part["fstype"] in LINUX_FS and not part["mounted"] and not part["findings"]:
            more, minimum, devid = linux_details(entry["node"], part["fstype"], run)
            part["findings"] = part["findings"] + more
            if minimum:
                part["shrink_minimum"] = minimum
            if devid:
                part["btrfs_devid"] = devid
        parts.append(part)
    sector = int(table.get("sectorsize") or blk.get("log-sec") or 512)
    size = int(blk.get("size") or 0)
    label = table.get("label", "") or "none"
    # an old-style table has no backup at the end: it may use the last sector
    last_default = size // sector - (1 if label == "dos" else 34)
    return {"node": node, "model": (blk.get("model") or "").strip(), "size": size, "sector": sector,
            "removable": bool(blk.get("rm")), "tran": blk.get("tran") or "",
            "table": label if label in ("gpt", "dos") else "none" if label == "none" else label,
            "first": int(table.get("firstlba") or 2048),
            "last": int(table.get("lastlba") or last_default),
            "parts": parts, "holders": holders, "live": live, "unreadable": unreadable,
            "read_only": bool(blk.get("ro")) and not guarded(node), "where": place.where_is(blk),
            "name": place.name_of(blk), "serial": place.serial_of(hardware),
            "signature": blk.get("fstype") or "", "hardware": hardware,
            "id": fingerprint(node, size, blk.get("fstype"), run, hardware, blk.get("uuid") or "")}


UMOUNT_TRIES = 10
UMOUNT_PAUSE = 0.5


@contextlib.contextmanager
def mounted_read_only(part, run=run_text):
    """Where a volume is, mounted read only for as long as the block lasts.

    None when it would not mount. A volume that would not let go afterwards
    is marked mounted, so nothing on it is offered.
    """
    from rayedisk_apply import private_folder
    try:
        folder = look_dir()
        private_folder(os.path.dirname(folder))
        private_folder(folder)
        where = private_folder(os.path.join(folder, os.path.basename(part["node"])))
    except Refused:
        yield None
        return
    code, _ = run(keep.mount_argv(part["node"], part["fstype"], where))
    if code != 0:
        yield None
        return
    try:
        yield where
    finally:
        # the desktop opens a volume that appears, for a moment
        for _ in range(UMOUNT_TRIES):
            code, _ = run(["umount", where])
            if code == 0:
                break
            time.sleep(UMOUNT_PAUSE)
        else:
            part["mounted"] = True


def add_extras(users, base, root, windows=False):
    """On top of the folders: one account's wallpaper and browser profiles
    (the first that has them), and for a Linux the Wi-Fi networks it saved
    (how many, never their keys) and its Flatpak apps."""
    with_wallpaper = with_browser = False
    for user in users:
        home = keep.real_dir(base, user["home"])
        if home is None:
            continue
        if not with_wallpaper:
            found = extras.windows_wallpaper(home) if windows else \
                extras.find_wallpaper(home, "/home/" + user["home"])
            if found:
                user["wallpaper"] = {"path": found, "bytes": os.lstat(os.path.join(home, found)).st_size}
                with_wallpaper = True
        if not windows and not with_browser:
            profiles = extras.browser_folders(home)
            if profiles:
                user["folders"] += profiles
                with_browser = True
    if windows:
        return {}
    homes = [h for h in (keep.real_dir(base, u["home"]) for u in users) if h]
    return {"wifi": len(extras.wifi_names(root)), "apps": extras.flatpak_apps(root, homes)}


def look_for_files(part, everything, opener):
    """The folders Raye can keep from one volume, None for nothing to keep."""
    fstype = part["fstype"]
    if fstype == "ntfs":
        with opener(part) as top:
            users_dir = keep.real_dir(top, "Users") if top else None
            if users_dir is None:
                return None
            users = keep.windows_users(users_dir)
            add_extras(users, users_dir, None, windows=True)
            return {"system": "windows", "name": part.get("os") or "Windows",
                    "base": "Users", "users": users}
    with opener(part) as top:
        info = keep.look_linux(top, fstype, part.get("uuid")) if top else None
        if info is None:
            return None
        root = os.path.join(top, info["root"])
        home = info["home"]
        if home["on"] == "self":
            base = keep.real_dir(top, home["path"]) if home["path"] else top
            users = keep.linux_users(root, base) if base else []
            return {"system": "linux", "name": info["name"], "base": home["path"], "users": users,
                    "extras": add_extras(users, base, root) if base else {}}
        other = keep.resolve_spec(home["spec"], everything)
        if other is None or other is part or other.get("mounted") or other.get("findings"):
            return None
        sub = keep.subvolume_of(home["options"]) if other["fstype"] == "btrfs" else ""
        with opener(other) as htop:
            base = (keep.real_dir(htop, sub) if sub else htop) if htop else None
            users = keep.linux_users(root, base) if base else []
            found = add_extras(users, base, root) if base else {}
        return {"system": "linux", "name": info["name"], "base": sub, "home": other["node"],
                "users": users, "extras": found}


def find_files_to_keep(disks, run=run_text, only=None, opener=None):
    """Adds "keep" to each volume of another system whose folders Raye can keep."""
    opener = opener or (lambda part: mounted_read_only(part, run))
    everything = [p for d in disks for p in d["parts"]]
    for disk in disks:
        if disk.get("live") or disk.get("unreadable") or disk.get("holders"):
            continue
        for part in disk["parts"]:
            if only and part["node"] != only:
                continue
            if part["mounted"] or part["findings"] or part["type"].upper() in HIDDEN_TYPES:
                continue
            if part["fstype"] not in LINUX_FS | {"xfs", "ntfs"}:
                continue
            if part["fstype"] == "ntfs" and part.get("os") != "Windows" and not is_windows(part["node"], run):
                continue
            found = look_for_files(part, everything, opener)
            if found and found["users"]:
                part["keep"] = found


def find_what_is_used(disks, run=run_text, opener=None):
    """Adds "used", in bytes, to each volume that can be looked at, and which
    Windows it is: what tells two disks apart for the person."""
    opener = opener or (lambda part: mounted_read_only(part, run))
    for disk in disks:
        if disk.get("live") or disk.get("unreadable") or disk.get("holders"):
            continue
        for part in disk["parts"]:
            if part["findings"] or part["type"].upper() in HIDDEN_TYPES:
                continue
            if part["fstype"] not in LINUX_FS | {"xfs", "ntfs", "vfat", "exfat"}:
                continue
            # the live desktop opens a USB stick by itself: look where it is
            opened = contextlib.nullcontext(part.get("open_at")) if part["mounted"] else opener(part)
            with opened as top:
                if not top:
                    continue
                try:
                    room = os.statvfs(top)
                except OSError:  # pulled out just now
                    continue
                part["used"] = (room.f_blocks - room.f_bfree) * room.f_frsize
                if part.get("os") == "Windows":
                    part["os_name"] = place.windows_name(top)


def efi_mounts(part, opener):
    """{"own": what it mounts on /boot/efi, "specs": all that may be its EFI
    partition}, None for a volume no system starts from.

    No specs at all means it can't be told which one the system uses.
    """
    unknown = {"own": None, "specs": []}
    if part["mounted"] or part["findings"]:
        return unknown
    with opener(part) as top:
        if not top:
            return unknown
        info = keep.look_linux(top, part["fstype"], part.get("uuid"))
    if info is None:
        # a system may sit in a subvolume Setup doesn't know
        return unknown if part["fstype"] == "btrfs" else None
    return {"own": info["efi"], "specs": info["efi_specs"]}


def find_efi_owners(disks, run=run_text, opener=None):
    """Adds "efi" to each volume with another Linux, read again right before the plan."""
    opener = opener or (lambda part: mounted_read_only(part, run))
    for disk in disks:
        if disk.get("live"):
            continue
        for part in disk["parts"]:
            if part["fstype"] in LINUX_FS | {"xfs"}:
                part["efi"] = efi_mounts(part, opener)


def read_machine(run=run_text, look=True):
    """(firmware, [disks]). look=False skips os-prober and the look for files to keep."""
    # --tree: with an --output list and no NAME, lsblk's JSON comes out flat
    code, text = run(["lsblk", "--json", "--tree=PATH", "--bytes", "--paths", "--output",
                      "PATH,TYPE,SIZE,MODEL,RM,TRAN,FSTYPE,LABEL,UUID,PARTUUID,MOUNTPOINTS,LOG-SEC,RO,VENDOR"])
    tree = json.loads(text).get("blockdevices", []) if code == 0 and text.strip() else []
    findings = preflight_findings(run)
    names = os_names(run) if look else {}
    disks = [read_disk(blk, findings, names, run, look) for blk in tree
             if blk.get("type") == "disk" and int(blk.get("size") or 0) > 0
             and not blk["path"].startswith(NOT_DISKS)]
    place.mark_start_stick(disks)
    if look:
        find_files_to_keep(disks, run)
        find_what_is_used(disks, run)
    firmware = "efi" if os.path.isdir("/sys/firmware/efi") else "bios"
    return firmware, disks
