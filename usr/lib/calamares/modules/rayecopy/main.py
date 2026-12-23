#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Copies Raye from the stick to the new system, in place of Calamares' own
# unpackfs. That one takes rsync's code 23 for a success, so an image that
# could not be read, or a disk that stopped taking writes, went on to an
# install with files missing; and it says "error code 11" and nothing else.
#
# This one checks the room before it writes, keeps what rsync and the kernel
# said, and names the cause (rayecopy_core). The code in the details
# (COPY-FULL, COPY-DISK...) is what strings.js picks the advice from, and what
# a person can read out to someone who helps.

import collections
import os
import re
import subprocess
import sys
import tempfile
import threading

import libcalamares

# Calamares runs this file without its folder on the import path.
sys.path.insert(0, libcalamares.job.working_path)
sys.dont_write_bytecode = True

import rayecopy_core as core

IMAGE = "/cdrom/casper/filesystem.squashfs"
# bytes of the system once unpacked, written by iso/build.sh
IMAGE_SIZE = "/cdrom/casper/filesystem.size"
CHOICES = "/run/raye-setup/choices"
MEDIA = "/run/raye-setup/media"
CHECKER = "/usr/libexec/raye-media-check"
KMSG = "/dev/kmsg"
UNFINISHED = ".raye-unfinished"
# what the steps after the copy write: initramfs, language packs, drivers
SPARE = 2 * 1000 ** 3
KEPT_LINES = 40

TEXT = {
    "en": {"name": "Copying Raye",
           "title": "Raye couldn't be copied to the disk",
           core.FULL: "There isn't enough room on the disk: Raye needs %1, and %2 is free.",
           core.DISK: "The disk stopped accepting data.",
           core.STICK: "The USB stick couldn't be read.",
           core.MEMORY: "The PC ran out of memory.",
           core.UNKNOWN: "The copy stopped, and the reason isn't known."},
    "fr": {"name": "Copie de Raye",
           "title": "Raye n'a pas pu être copié sur le disque",
           core.FULL: "Il n'y a pas assez de place sur le disque\u00a0: Raye a besoin de %1, et %2 sont libres.",
           core.DISK: "Le disque a cessé d'accepter des données.",
           core.STICK: "La clé USB n'a pas pu être lue.",
           core.MEMORY: "Le PC a manqué de mémoire.",
           core.UNKNOWN: "La copie s'est arrêtée, sans raison connue."},
    "es": {"name": "Copiando Raye",
           "title": "No se pudo copiar Raye en el disco",
           core.FULL: "No hay espacio suficiente en el disco: Raye necesita %1 y hay %2 libres.",
           core.DISK: "El disco dejó de aceptar datos.",
           core.STICK: "No se pudo leer la memoria USB.",
           core.MEMORY: "El PC se quedó sin memoria.",
           core.UNKNOWN: "La copia se detuvo y no se sabe por qué."},
    "de": {"name": "Raye wird kopiert",
           "title": "Raye konnte nicht auf den Datenträger kopiert werden",
           core.FULL: "Auf dem Datenträger ist nicht genug Platz: Raye braucht %1, frei sind %2.",
           core.DISK: "Der Datenträger nimmt keine Daten mehr an.",
           core.STICK: "Der USB-Stick konnte nicht gelesen werden.",
           core.MEMORY: "Dem PC ist der Arbeitsspeicher ausgegangen.",
           core.UNKNOWN: "Das Kopieren wurde abgebrochen, der Grund ist nicht bekannt."},
    "pt_BR": {"name": "Copiando o Raye",
              "title": "Não foi possível copiar o Raye para o disco",
              core.FULL: "Não há espaço suficiente no disco: o Raye precisa de %1 e há %2 livres.",
              core.DISK: "O disco parou de aceitar dados.",
              core.STICK: "Não foi possível ler o pen drive.",
              core.MEMORY: "O PC ficou sem memória.",
              core.UNKNOWN: "A cópia parou e o motivo não é conhecido."},
    "it": {"name": "Copia di Raye",
           "title": "Impossibile copiare Raye sul disco",
           core.FULL: "Non c'è abbastanza spazio sul disco: Raye ha bisogno di %1 e ne sono liberi %2.",
           core.DISK: "Il disco ha smesso di accettare dati.",
           core.STICK: "Impossibile leggere la chiavetta USB.",
           core.MEMORY: "Il PC ha esaurito la memoria.",
           core.UNKNOWN: "La copia si è fermata e il motivo non è noto."},
    "uk": {"name": "Копіювання Raye",
           "title": "Не вдалося скопіювати Raye на диск",
           core.FULL: "На диску недостатньо місця: Raye потрібно %1, а вільно %2.",
           core.DISK: "Диск перестав приймати дані.",
           core.STICK: "Не вдалося прочитати USB-накопичувач.",
           core.MEMORY: "На ПК закінчилася пам’ять.",
           core.UNKNOWN: "Копіювання зупинилося, причина невідома."},
    "ru": {"name": "Копирование Raye",
           "title": "Не удалось скопировать Raye на диск",
           core.FULL: "На диске недостаточно места: Raye нужно %1, а свободно %2.",
           core.DISK: "Диск перестал принимать данные.",
           core.STICK: "Не удалось прочитать USB-накопитель.",
           core.MEMORY: "На ПК закончилась память.",
           core.UNKNOWN: "Копирование остановилось, причина неизвестна."},
    "hu": {"name": "A Raye másolása",
           "title": "A Raye-t nem sikerült a lemezre másolni",
           core.FULL: "Nincs elég hely a lemezen: a Raye-nek %1 kell, és %2 szabad.",
           core.DISK: "A lemez már nem fogad adatokat.",
           core.STICK: "Az USB-kulcsot nem sikerült beolvasni.",
           core.MEMORY: "Elfogyott a számítógép memóriája.",
           core.UNKNOWN: "A másolás leállt, az oka nem ismert."},
}


def chosen_lang():
    try:
        with open(CHOICES, encoding="utf-8", errors="replace") as f:
            for line in f.read(64 * 1024).splitlines():
                key, _, value = line.partition("=")
                if key.strip() == "lang" and value.strip().strip("\"'") in TEXT:
                    return value.strip().strip("\"'")
    except OSError:
        pass
    return "en"


def pretty_name():
    return TEXT[chosen_lang()]["name"]


def refusal(code, lines=(), needed=0, have=0):
    words = TEXT[chosen_lang()]
    said = words[code].replace("%1", core.gigabytes(needed)).replace("%2", core.gigabytes(have))
    libcalamares.utils.warning(f"rayecopy: {code}: {said}")
    return (words["title"], "\n".join([said, code, *lines]))


def unpacked_size():
    try:
        with open(IMAGE_SIZE, encoding="ascii") as f:
            return int(f.read(64))
    except (OSError, ValueError):
        return 0


def free_bytes(path):
    """Room on the volume that holds path, which may not exist yet."""
    while not os.path.exists(path) and path != "/":
        path = os.path.dirname(path)
    room = os.statvfs(path)
    return room.f_bavail * room.f_frsize


def media_is_bad():
    try:
        with open(MEDIA, encoding="utf-8", errors="replace") as f:
            return "state=bad" in f.read(4096).split()
    except OSError:
        return False


def target_names(root):
    """Kernel names of what is mounted on the new system, and of their disks."""
    try:
        done = subprocess.run(["findmnt", "-rnRo", "SOURCE", root], capture_output=True, text=True, timeout=20)
        sources = {re.sub(r"\[.*\]$", "", s) for s in done.stdout.split() if s.startswith("/dev/")}
        if not sources:
            return set()
        done = subprocess.run(["lsblk", "-rnso", "KNAME", *sorted(sources)], capture_output=True, text=True, timeout=20)
        return set(done.stdout.split())
    except (OSError, subprocess.SubprocessError):
        return set()


class KernelLog:
    """What the kernel says from now on."""

    def __init__(self):
        try:
            self.fd = os.open(KMSG, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            os.lseek(self.fd, 0, os.SEEK_END)
        except OSError:
            self.fd = None

    def lines(self):
        found = []
        while self.fd is not None:
            try:
                record = os.read(self.fd, 8192).decode("utf-8", "replace")
            except BrokenPipeError:
                continue    # older lines were overwritten: go on with the next
            except OSError:
                break
            found.append(record.partition(";")[2].splitlines()[0] if ";" in record else record)
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        return found


def excluded():
    """What mount.conf binds into the new system is not copied over."""
    mounts = libcalamares.globalstorage.value("extraMounts") or []
    return [arg for m in mounts if m.get("mountPoint") for arg in ("--exclude", m["mountPoint"] + "/")]


def run_rsync(source, root, total):
    """(exit code, the errors worth keeping). The first ones name the cause,
    a disk that died adds thousands more."""
    argv = ["rsync", "-aHAXS", "--filter=-x trusted.overlay.*", *excluded(),
            "--info=progress2", source + "/", root]
    process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, errors="replace", env=dict(os.environ, LC_ALL="C"))
    first, last = [], collections.deque(maxlen=KEPT_LINES)

    def listen():
        for line in process.stderr:
            line = line.rstrip("\n")
            if core.harmless(line):
                continue
            (first if len(first) < KEPT_LINES else last).append(line)

    listener = threading.Thread(target=listen)
    listener.start()
    # universal newlines: rsync's carriage returns end a line too
    for line in process.stdout:
        done = core.copied_bytes(line)
        if done is not None and total:
            libcalamares.job.setprogress(min(done / total, 1.0))
    code = process.wait()
    listener.join()
    return code, first + list(last)


def flush(root):
    """Everything copied is written to the disk now. [] or what went wrong."""
    try:
        done = subprocess.run(["findmnt", "-rnRo", "TARGET", root], capture_output=True, text=True, timeout=20)
        targets = done.stdout.split() or [root]
    except (OSError, subprocess.SubprocessError):
        targets = [root]
    said = []
    for target in targets:
        done = subprocess.run(["sync", "-f", target], capture_output=True, text=True, errors="replace",
                              env=dict(os.environ, LC_ALL="C"))
        if done.returncode != 0:
            said.append(done.stderr.strip() or f"sync {done.returncode}")
    return said


def copy(root, total):
    source = tempfile.mkdtemp(prefix="raye-image-")
    kernel = KernelLog()
    names = target_names(root)
    try:
        mounted = subprocess.run(["mount", "-t", "squashfs", "-o", "ro,loop", IMAGE, source],
                                 capture_output=True, text=True, errors="replace")
        if mounted.returncode != 0:
            said = kernel.lines()
            return refusal(core.STICK if any("SQUASHFS error" in k for k in said) else core.UNKNOWN,
                           [mounted.stderr.strip(), *core.useful([], said)])
        code, errors = run_rsync(source, root, total)
        unflushed = flush(root)
        said = kernel.lines()
    finally:
        subprocess.run(["umount", "-l", source], capture_output=True)
        try:
            os.rmdir(source)
        except OSError:
            pass
    # 23 with nothing kept: every line was harmless
    if code == 0 or (code == core.RSYNC_PARTIAL and not errors):
        lost = unflushed + core.lost_writes(said, names)
        if not lost:
            return None
        if any("No space left" in line for line in unflushed):
            return refusal(core.FULL, lost[:3], total + SPARE, free_bytes(root))
        return refusal(core.DISK, lost[:3])
    for line in errors:
        libcalamares.utils.debug("rayecopy: " + line)
    why = core.cause(code, errors, said, names)
    lines = [f"rsync {code}", *core.useful(errors, said)]
    if why == core.FULL:
        return refusal(why, lines, total + SPARE, free_bytes(core.full_path(errors) or root))
    return refusal(why, lines)


def run():
    root = libcalamares.globalstorage.value("rootMountPoint")
    # without the mount the copy would fill the live system's memory instead
    if not root or not os.path.ismount(root):
        return refusal(core.UNKNOWN, [f"not mounted: {root}"])
    if media_is_bad():
        return refusal(core.STICK, ["checksum"])
    total = unpacked_size()
    free = free_bytes(root)
    if total and free < total + SPARE:
        return refusal(core.FULL, [], total + SPARE, free)
    # until raye-install-logs, the last step, takes it away: a power cut in
    # between leaves it, and the next Setup says what happened (raye-preflight)
    try:
        with open(os.path.join(root, UNFINISHED), "w", encoding="ascii"):
            pass
    except OSError as error:
        libcalamares.utils.warning(f"rayecopy: no mark: {error}")
    # the copy reads the same stick, and says so itself when it can't
    subprocess.run(["pkill", "-TERM", "-f", CHECKER], capture_output=True)
    return copy(root, total)
