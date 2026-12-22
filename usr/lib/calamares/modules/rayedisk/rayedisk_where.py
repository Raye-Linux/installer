# SPDX-License-Identifier: GPL-3.0-or-later
# Raye Setup: where a disk is, for people who have to pick the right one.
#
# where_is() answers "inside" only when the way the disk is connected proves
# it. Anything else is "usb-stick", "usb-disk", "card", or "unknown".

import mmap
import os
import re
import struct

SYS = "/sys"  # the tests point it at a folder of their own

INSIDE_WAYS = {"sata", "ata", "sas", "nvme", "virtio", "spi"}
CARD_WORDS = re.compile(r"\b(sd|mmc|sdhc|sdxc|microsd|card|cf)\b|card.?reader", re.IGNORECASE)
# what lsblk calls the maker when it names none
NO_MAKER = {"", "ata", "nvme", "generic", "usb", "qemu", "massstorageclass"}
# the port, the slot: what a disk inside a PC sits behind. A Thunderbolt
# case adds switches of its own.
INSIDE_DEPTH = 2


def _text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def _thunderbolt_in_use():
    """Something is plugged into a Thunderbolt or USB4 port ("0-0" is the PC itself)."""
    try:
        names = os.listdir(os.path.join(SYS, "bus/thunderbolt/devices"))
    except OSError:
        return False
    return any(re.fullmatch(r"\d+-[1-9a-f][0-9a-f]*", name) for name in names)


def _may_be_outside(real):
    """The firmware calls a port on the way removable, or it goes through Thunderbolt."""
    folder, slots = real, 0
    while folder.startswith(SYS) and folder != SYS:
        if _text(os.path.join(folder, "removable")) == "removable":
            return True
        slots += bool(re.fullmatch(r"[0-9a-f]{4,}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]", os.path.basename(folder)))
        folder = os.path.dirname(folder)
    return slots > INSIDE_DEPTH and _thunderbolt_in_use()


def where_is(blk):
    """"inside", "usb-stick", "usb-disk", "card" or "unknown" for one lsblk disk."""
    way = (blk.get("tran") or "").lower()
    removable = bool(blk.get("rm"))
    name = os.path.basename(blk["path"])
    link = os.path.join(SYS, "class/block", name)
    real = os.path.realpath(link) if os.path.exists(link) else ""

    if way == "usb" or re.search(r"/usb\d+/", real):
        if not removable:
            return "usb-disk"
        return "card" if CARD_WORDS.search(blk.get("model") or "") else "usb-stick"
    if name.startswith("mmcblk"):
        kind = _text(os.path.join(os.path.dirname(os.path.dirname(real)), "type")) if real else ""
        return "card" if kind.startswith("SD") else "inside" if kind == "MMC" and not removable else "unknown"
    if not real or removable or _may_be_outside(real):
        return "unknown"
    # a virtual machine's own disks often come without a "tran"
    if way in INSIDE_WAYS or re.search(r"/virtio\d+/|/VMBUS:", real, re.IGNORECASE):
        return "inside"
    return "unknown"


def name_of(blk):
    """The disk's maker and model, as printed on it."""
    model = " ".join((blk.get("model") or "").replace("_", " ").split())
    maker = " ".join((blk.get("vendor") or "").replace("_", " ").split())
    if maker.rstrip("-").lower() in NO_MAKER or model.lower().startswith(maker.lower()):
        return model
    return (maker + " " + model).strip()


def serial_of(hardware):
    found = re.search(r"(?:^|;)ID_SERIAL_SHORT=([^;]*)", hardware or "")
    return found.group(1).strip() if found else ""


def _build_number(path):
    """CurrentBuildNumber out of Windows' SOFTWARE hive, 0 when it is not there."""
    name = b"CurrentBuildNumber"
    with open(path, "rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        at = raw.find(name)
        while at >= 0:
            head = raw[max(at - 20, 0):at]
            if len(head) == 20 and head[:2] == b"vk":
                length, offset = struct.unpack("<II", head[4:12])
                start = 4096 + offset + 4
                text = raw[start:start + min(length, 32)].decode("utf-16-le", "replace").rstrip("\0")
                if re.fullmatch(r"\d{4,6}", text):
                    return int(text)
            at = raw.find(name, at + 1)
    return 0


def windows_name(top):
    """"Windows 11", "Windows 10", or "Windows" when it can't be told."""
    try:
        build = _build_number(os.path.join(top, "Windows/System32/config/SOFTWARE"))
    except (OSError, ValueError, struct.error):
        build = 0
    return "Windows 11" if build >= 22000 else "Windows 10" if build >= 10240 else "Windows"


def mark_start_stick(disks):
    """Raye can run from memory and leave nothing mounted: then the Ventoy
    stick is the one it started from."""
    if any(d["live"] for d in disks):
        return
    for disk in disks:
        if disk["where"] != "inside" and any(p["label"] == "VTOYEFI" for p in disk["parts"]):
            disk["live"] = True
