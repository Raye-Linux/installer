# SPDX-License-Identifier: GPL-3.0-or-later
"""Why a copy of the system failed, read from what rsync and the kernel said.

rsync's exit code does not name the cause. Measured 2026-12-21 with rsync
3.5.2 in the live session: a full disk ends in 11 or in 23, a disk that stops
taking writes in 23, a damaged image on the stick in 23, no memory in a kill.
So the cause comes from the messages: the receiver and the generator write to
the PC's disk, the sender reads the stick. Nothing here runs a command.
"""
import re

FULL = "COPY-FULL"
DISK = "COPY-DISK"
STICK = "COPY-STICK"
MEMORY = "COPY-MEMORY"
UNKNOWN = "COPY-UNKNOWN"

RSYNC_PARTIAL = 23
RSYNC_NO_MEMORY = 22

WRITER = re.compile(r"^rsync: \[(receiver|generator)\]")
READER = re.compile(r"^rsync: \[sender\] (read errors mapping|readlink|opendir|send_files|readdir)")
NO_ROOM = "No space left on device (28)"
BROKEN = ("Input/output error (5)", "Read-only file system (30)", "No such device (19)",
          "No such device or address (6)")
KILLED = re.compile(r"Killed process \d+ \(rsync\)")
DEVICE = re.compile(r"(?:I/O error, dev |on dev |\(device )([\w-]+)")
KERNEL_TROUBLE = re.compile(r"I/O error|error \(device|SQUASHFS error|forced readonly|"
                            r"Remounting filesystem read-only|Killed process|device offline|"
                            r"USB disconnect|reset SuperSpeed|reset high-speed", re.I)
LOST_WRITE = re.compile(r"op 0x[0-9a-f]+:\(WRITE|\bwr [1-9]|lost \w* ?page write|forced readonly|"
                        r"Remounting filesystem read-only", re.I)
PROGRESS = re.compile(r"^\s*([\d,]+)B?\s+\d+%")
QUOTED = re.compile(r'"(/[^"]+)"')


def harmless(line):
    """What rsync says of a copy that is fine: a FAT EFI partition keeps no
    owner, mode or extended attribute."""
    return ("Operation not supported (95)" in line
            or ("Operation not permitted (1)" in line and "/boot/efi" in line)
            or line.startswith("rsync error: some files/attrs were not transferred")
            or not line.strip())


def failed(code, errors):
    """Whether files are missing: 23 is only fine when all of it is harmless."""
    if code == 0:
        return False
    return code != RSYNC_PARTIAL or not errors or not all(harmless(e) for e in errors)


def devices_in(kernel):
    """Devices the kernel complains about, not every one it mentions."""
    return {found for line in kernel if KERNEL_TROUBLE.search(line) for found in DEVICE.findall(line)}


def lost_writes(kernel, target):
    """The kernel's lines about writes the target disk did not keep. rsync does
    not see them: its files are still in memory when it ends."""
    return [line for line in kernel if LOST_WRITE.search(line) and set(DEVICE.findall(line)) & set(target)]


def cause(code, errors, kernel, target=()):
    """One of the codes above. target: kernel names of the disk written to.

    The stick is only named when the reading side failed and the disk did not."""
    if code == RSYNC_NO_MEMORY or any(KILLED.search(line) for line in kernel):
        return MEMORY
    # the first failed write tells: btrfs also logs an error when it is full,
    # and a disk that died answers anything after a while
    for line in filter(WRITER.match, errors):
        if NO_ROOM in line:
            return FULL
        if any(b in line for b in BROKEN):
            return DISK
    if devices_in(kernel) & set(target):
        return DISK
    if any("SQUASHFS error" in line for line in kernel) or any(
            READER.match(e) and any(b in e for b in BROKEN) for e in errors):
        return STICK
    return UNKNOWN


def full_path(errors):
    """The path rsync had no room for, to measure the right volume."""
    for line in errors:
        found = QUOTED.search(line) if NO_ROOM in line and WRITER.match(line) else None
        if found:
            return found.group(1)
    return None


def useful(errors, kernel, count=3):
    """The first lines that say something: what comes after is their echo."""
    said = [e for e in errors if not harmless(e) and "Broken pipe" not in e and not e.startswith("***")]
    heard = [k for k in kernel if KERNEL_TROUBLE.search(k)]
    return said[:count] + heard[:count]


def copied_bytes(line):
    """The byte count of an --info=progress2 line, or None."""
    found = PROGRESS.match(line)
    return int(found.group(1).replace(",", "")) if found else None


def gigabytes(size):
    return f"{size / 1000 ** 3:.1f} GB"
