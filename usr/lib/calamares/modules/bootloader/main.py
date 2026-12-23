#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Raye Linux Calamares bootloader module.

Installs GRUB for UEFI (with Secure Boot shim and automatic --no-nvram
--removable fallback when firmware refuses NVRAM writes) or legacy BIOS,
verifies required target GRUB/shim packages and target disk safety before
writing, and surfaces real command stderr in both the session log and error
dialog on failure.
"""
import os
import pathlib
import re
import shlex
import shutil
import subprocess

import libcalamares

LIVE_MOUNTS = (
    "/cdrom",
    "/run/live/medium",
    "/isodevice",
    "/lib/live/mount/medium",
    "/usr/lib/live/mount/medium",
)

MAX_STDERR_LINES = 12
MAX_STDERR_CHARS = 1200


def pretty_name():
    return "Install bootloader."


class BootloaderError(Exception):
    """Raised when bootloader installation cannot proceed or fails."""

    def __init__(self, summary, details):
        super().__init__(summary)
        self.summary = summary
        self.details = details


def format_cmd(argv):
    return " ".join(shlex.quote(str(a)) for a in argv)


def tail_output(stderr, stdout="", max_lines=MAX_STDERR_LINES, max_chars=MAX_STDERR_CHARS):
    """Return the last meaningful lines of stderr (falling back to stdout)."""
    text = (stderr or "").strip()
    if not text:
        text = (stdout or "").strip()
    if not text:
        return "(no output captured)"
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    tail = "\n".join(lines[-max_lines:])
    if len(tail) > max_chars:
        tail = "..." + tail[-(max_chars - 3):]
    return tail


def parent_disk_of(device):
    """Return the parent whole-disk path for a partition or disk device path."""
    if not device:
        return ""
    dev = str(device).strip()
    if os.path.exists(dev):
        dev = os.path.realpath(dev)
    # nvme0n1p1, mmcblk0p2, loop0p1, md0p1
    m = re.match(r"^(/dev/(?:nvme\d+n\d+|mmcblk\d+|loop\d+|md\d+))p\d+$", dev)
    if m:
        return m.group(1)
    # sda1, sdb12, vda2, hda1, xvda1
    m = re.match(r"^(/dev/(?:sd|vd|hd|xvd)[a-z]+)\d+$", dev)
    if m:
        return m.group(1)
    return dev


def _lsblk_parent_disk(device):
    """Resolve the underlying physical disk for a partition/dm/loop device."""
    if not device:
        return ""
    try:
        proc = subprocess.run(
            ["lsblk", "-nrso", "PATH,TYPE", device],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            text=True,
            errors="replace",
            timeout=15,
        )
        if proc.returncode == 0:
            disk = ""
            for line in proc.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "disk":
                    disk = parts[0]
            if disk:
                return disk
    except (OSError, subprocess.SubprocessError):
        pass
    return parent_disk_of(device)


def detect_live_disks():
    """Return the set of whole-disk device paths backing the live medium."""
    disks = set()
    for mp in LIVE_MOUNTS:
        try:
            proc = subprocess.run(
                ["findmnt", "-no", "SOURCE", mp],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                text=True,
                errors="replace",
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode != 0:
            continue
        for raw in proc.stdout.splitlines():
            src = raw.strip().split("[", 1)[0]
            if not src.startswith("/dev/"):
                continue
            # Follow loop backing file to its underlying mount if present
            m_loop = re.match(r"^/dev/(loop\d+)$", src)
            if m_loop:
                backing = pathlib.Path(f"/sys/block/{m_loop.group(1)}/loop/backing_file")
                try:
                    bpath = backing.read_text(encoding="utf-8", errors="replace").strip()
                    if bpath:
                        p2 = subprocess.run(
                            ["findmnt", "-no", "SOURCE", "--target", bpath],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL,
                            text=True,
                            errors="replace",
                            timeout=10,
                        )
                        if p2.returncode == 0 and p2.stdout.strip().startswith("/dev/"):
                            src = p2.stdout.strip().splitlines()[0].split("[", 1)[0]
                except OSError:
                    pass
            disk = _lsblk_parent_disk(src)
            if disk:
                disks.add(disk)
    return disks


def _find_in_target(root, command):
    """Return path inside root if command exists, else None."""
    root_p = pathlib.Path(root)
    if os.path.isabs(command):
        cand = root_p / command.lstrip("/")
        return cand if cand.is_file() else None
    for bindir in ("usr/sbin", "sbin", "usr/bin", "bin"):
        cand = root_p / bindir / command
        if cand.is_file():
            return cand
    return None


def get_grub_efi_parameters():
    """Return (grub_target, grub_efi_name, boot_efi_name)."""
    size = "64"
    try:
        size = pathlib.Path("/sys/firmware/efi/fw_platform_size").read_text().strip()
    except OSError:
        pass
    if size == "32":
        return "i386-efi", "grubia32.efi", "BOOTIA32.EFI"
    return "x86_64-efi", "grubx64.efi", "BOOTX64.EFI"


def _find_shim_source(root):
    """Return path to signed shim binary inside target root, or None."""
    shim_dir = pathlib.Path(root) / "usr/lib/shim"
    for name in ("shimx64.efi.signed.latest", "shimx64.efi.signed"):
        cand = shim_dir / name
        if cand.is_file():
            return cand
    return None


def check_target_packages(root, fw_type, efi_target, grub_install_cmd, grub_mkconfig_cmd):
    """Verify the target root has the GRUB/shim binaries and modules needed."""
    root_p = pathlib.Path(root)
    missing = []

    if _find_in_target(root_p, grub_install_cmd) is None:
        missing.append(f"grub2-common ({grub_install_cmd} not found in target)")
    if _find_in_target(root_p, grub_mkconfig_cmd) is None:
        missing.append(f"grub2-common ({grub_mkconfig_cmd} not found in target)")

    if fw_type == "efi":
        mod_dir = root_p / "usr/lib/grub" / efi_target
        pkg_bin = "grub-efi-ia32-bin" if efi_target == "i386-efi" else "grub-efi-amd64-bin"
        if not (mod_dir / "modinfo.sh").is_file():
            missing.append(f"{pkg_bin} (/usr/lib/grub/{efi_target}/modinfo.sh missing)")
        if efi_target == "x86_64-efi":
            signed_grub = root_p / "usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed"
            if not signed_grub.is_file():
                missing.append("grub-efi-amd64-signed (/usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed missing)")
            if _find_shim_source(root_p) is None:
                missing.append("shim-signed (/usr/lib/shim/shimx64.efi.signed* missing)")
    else:
        mod_dir = root_p / "usr/lib/grub/i386-pc"
        if not (mod_dir / "modinfo.sh").is_file() or not (mod_dir / "boot.img").is_file():
            missing.append("grub-pc-bin (/usr/lib/grub/i386-pc/ modules missing)")

    if missing:
        detail = (
            "Required bootloader package(s) are missing from the target system:\n- "
            + "\n- ".join(missing)
        )
        raise BootloaderError("Bootloader installation error", detail)


def check_target_disk(fw_type, boot_loader, partitions, efi_directory, live_disks):
    """Guard against writing GRUB onto the live USB stick or wrong disk."""
    live = {parent_disk_of(d) for d in (live_disks or set()) if d}

    if fw_type == "efi":
        esp_part = next(
            (p for p in (partitions or []) if p.get("mountPoint") == efi_directory),
            None,
        )
        if esp_part and esp_part.get("device"):
            esp_disk = parent_disk_of(esp_part["device"])
            if esp_disk in live:
                raise BootloaderError(
                    "Bootloader installation error",
                    f"Refusing to install UEFI bootloader onto live USB disk {esp_disk} "
                    f"(ESP {esp_part['device']}).",
                )
        return None

    install_path = (boot_loader or {}).get("installPath")
    if not install_path:
        return None
    target_disk = parent_disk_of(install_path)
    if target_disk in live:
        raise BootloaderError(
            "Bootloader installation error",
            f"Refusing to install BIOS GRUB onto live USB disk {target_disk}.",
        )

    # Cross-check against the target system's /boot or / partition
    boot_part = next((p for p in (partitions or []) if p.get("mountPoint") == "/boot"), None)
    root_part = next((p for p in (partitions or []) if p.get("mountPoint") == "/"), None)
    anchor = boot_part or root_part
    if anchor and anchor.get("device"):
        anchor_disk = parent_disk_of(anchor["device"])
        if anchor_disk and anchor_disk.startswith("/dev/") and anchor_disk != target_disk:
            raise BootloaderError(
                "Bootloader installation error",
                f"Bootloader target disk {target_disk} does not match the target system disk "
                f"{anchor_disk} ({anchor['mountPoint']} on {anchor['device']}).",
            )
    return install_path


def _find_or_make_vfat_dir(base, name):
    """Locate an existing directory matching name case-insensitively, or create it."""
    base_p = pathlib.Path(base)
    if base_p.is_dir():
        for entry in base_p.iterdir():
            if entry.is_dir() and entry.name.lower() == name.lower():
                return entry
    target = base_p / name
    target.mkdir(parents=True, exist_ok=True)
    return target


def _find_vfat_file(directory, name):
    dir_p = pathlib.Path(directory)
    if dir_p.is_dir():
        for entry in dir_p.iterdir():
            if entry.is_file() and entry.name.lower() == name.lower():
                return entry
    return None


def ensure_uefi_fallback_files(root, efi_directory, bootloader_id, efi_target, boot_efi_name, grub_efi_name):
    """Ensure EFI/BOOT fallback (with shim if installed) and EFI/<id>/grub.cfg exist."""
    root_p = pathlib.Path(root)
    esp = root_p / efi_directory.lstrip("/")
    efi_root = _find_or_make_vfat_dir(esp, "EFI")
    boot_dir = _find_or_make_vfat_dir(efi_root, "BOOT")
    vendor_dir = _find_or_make_vfat_dir(efi_root, bootloader_id)

    if efi_target == "x86_64-efi":
        shim_src = _find_shim_source(root_p)
        signed_grub = root_p / "usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed"
        mm_src = root_p / "usr/lib/shim/mmx64.efi"
        if shim_src is not None and signed_grub.is_file():
            shutil.copyfile(shim_src, boot_dir / boot_efi_name)
            shutil.copyfile(signed_grub, boot_dir / grub_efi_name)
            shutil.copyfile(shim_src, vendor_dir / "shimx64.efi")
            shutil.copyfile(signed_grub, vendor_dir / grub_efi_name)
            if mm_src.is_file():
                shutil.copyfile(mm_src, boot_dir / "mmx64.efi")
                shutil.copyfile(mm_src, vendor_dir / "mmx64.efi")

    # Ubuntu's signed GRUB reads EFI/<bootloader_id>/grub.cfg, while
    # grub-install --removable writes EFI/BOOT/grub.cfg. Keep both populated.
    boot_cfg = _find_vfat_file(boot_dir, "grub.cfg")
    vendor_cfg = _find_vfat_file(vendor_dir, "grub.cfg")
    if boot_cfg is not None and vendor_cfg is None:
        shutil.copyfile(boot_cfg, vendor_dir / "grub.cfg")
    elif vendor_cfg is not None and boot_cfg is None:
        shutil.copyfile(vendor_cfg, boot_dir / "grub.cfg")


def default_run_target(root):
    """Return a runner that executes commands in target chroot and captures stdout/stderr."""
    def _run(argv):
        cmd = ["chroot", str(root)] + [str(a) for a in argv]
        libcalamares.utils.debug("bootloader: running " + format_cmd(argv))
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            errors="replace",
        )
        return proc.returncode, proc.stdout, proc.stderr

    return _run


def _log_failure(argv, rc, stdout, stderr):
    tail = tail_output(stderr, stdout)
    libcalamares.utils.warning(
        f"bootloader: command failed (exit {rc}): {format_cmd(argv)}\n{tail}"
    )
    return tail


def _set_grub_debconf(run_target, device_name, efi=False):
    """Record debconf grub install device in target (best-effort)."""
    debconf_target = "grub-efi" if efi else "grub-pc"
    line = f"grub-pc {debconf_target}/install_devices multiselect {device_name}"
    run_target(["sh", "-c", f"printf '%s\\n' {shlex.quote(line)} | debconf-set-selections"])


def install_uefi_grub(root, efi_directory, bootloader_id, grub_install_cmd, run_target):
    efi_target, grub_efi_name, boot_efi_name = get_grub_efi_parameters()
    esp_host = pathlib.Path(root) / efi_directory.lstrip("/")
    esp_host.mkdir(parents=True, exist_ok=True)

    primary_cmd = [
        grub_install_cmd,
        f"--target={efi_target}",
        f"--efi-directory={efi_directory}",
        f"--bootloader-id={bootloader_id}",
        "--force",
    ]
    rc, out, err = run_target(primary_cmd)
    if rc == 0:
        libcalamares.utils.debug(
            f"bootloader: UEFI grub-install succeeded via normal NVRAM path ({efi_target}, id={bootloader_id})"
        )
        _set_grub_debconf(run_target, efi_target, efi=True)
        return "nvram"

    primary_tail = _log_failure(primary_cmd, rc, out, err)
    libcalamares.utils.warning(
        "bootloader: primary UEFI grub-install failed; retrying once with --no-nvram --removable fallback"
    )

    fallback_cmd = [
        grub_install_cmd,
        f"--target={efi_target}",
        f"--efi-directory={efi_directory}",
        f"--bootloader-id={bootloader_id}",
        "--no-nvram",
        "--removable",
        "--force",
    ]
    rc2, out2, err2 = run_target(fallback_cmd)
    if rc2 == 0:
        ensure_uefi_fallback_files(
            root, efi_directory, bootloader_id, efi_target, boot_efi_name, grub_efi_name
        )
        libcalamares.utils.warning(
            f"bootloader: UEFI grub-install succeeded via --no-nvram --removable fallback "
            f"(EFI/BOOT/{boot_efi_name}; NVRAM write was skipped)"
        )
        _set_grub_debconf(run_target, efi_target, efi=True)
        return "removable-fallback"

    fallback_tail = _log_failure(fallback_cmd, rc2, out2, err2)
    details = (
        f"The bootloader could not be installed.\n\n"
        f"Command: {format_cmd(primary_cmd)} (exit code {rc})\n"
        f"{primary_tail}\n\n"
        f"Fallback command: {format_cmd(fallback_cmd)} (exit code {rc2})\n"
        f"{fallback_tail}"
    )
    raise BootloaderError("Bootloader installation error", details)


def install_bios_grub(install_path, grub_install_cmd, run_target):
    cmd = [
        grub_install_cmd,
        "--target=i386-pc",
        "--recheck",
        "--force",
        install_path,
    ]
    rc, out, err = run_target(cmd)
    if rc != 0:
        tail = _log_failure(cmd, rc, out, err)
        details = (
            f"The bootloader could not be installed.\n\n"
            f"Command: {format_cmd(cmd)} (exit code {rc})\n"
            f"{tail}"
        )
        raise BootloaderError("Bootloader installation error", details)
    libcalamares.utils.debug(f"bootloader: BIOS grub-install succeeded on {install_path}")
    _set_grub_debconf(run_target, install_path, efi=False)
    return "bios"


def run_grub_mkconfig(grub_mkconfig_cmd, output_file, run_target):
    cmd = [grub_mkconfig_cmd, "-o", output_file]
    rc, out, err = run_target(cmd)
    if rc != 0:
        tail = _log_failure(cmd, rc, out, err)
        details = (
            f"The bootloader configuration could not be generated.\n\n"
            f"Command: {format_cmd(cmd)} (exit code {rc})\n"
            f"{tail}"
        )
        raise BootloaderError("Bootloader installation error", details)
    libcalamares.utils.debug(f"bootloader: grub-mkconfig wrote {output_file}")


def run(run_target=None, live_disks=None):
    gs = libcalamares.globalstorage
    cfg = libcalamares.job.configuration or {}

    fw_type = gs.value("firmwareType")
    efi_boot_loader = cfg.get("efiBootLoader", "grub")
    if str(efi_boot_loader).casefold() == "none":
        libcalamares.utils.debug("bootloader: skipping because efiBootLoader=none")
        return None

    partitions = gs.value("partitions") or []
    boot_loader = gs.value("bootLoader")
    efi_directory = gs.value("efiSystemPartition") or "/boot/efi"
    root = gs.value("rootMountPoint")

    if fw_type != "efi" and boot_loader is None:
        libcalamares.utils.warning("bootloader: non-EFI system and no bootLoader set")
        return None
    if not partitions:
        libcalamares.utils.warning("bootloader: no partitions defined in global storage")
        return None
    if fw_type == "efi":
        if not any(p.get("mountPoint") == efi_directory for p in partitions):
            libcalamares.utils.warning(f"bootloader: EFI system, but nothing mounted on {efi_directory}")
            return None

    grub_install_cmd = cfg.get("grubInstall", "grub-install")
    grub_mkconfig_cmd = cfg.get("grubMkconfig", "grub-mkconfig")
    grub_cfg = cfg.get("grubCfg", "/boot/grub/grub.cfg")
    bootloader_id = cfg.get("efiBootloaderId", "ubuntu")

    efi_target, _, _ = get_grub_efi_parameters()
    runner = run_target or default_run_target(root)
    detected_live = detect_live_disks() if live_disks is None else set(live_disks)

    try:
        check_target_packages(root, fw_type, efi_target, grub_install_cmd, grub_mkconfig_cmd)
        install_path = check_target_disk(fw_type, boot_loader, partitions, efi_directory, detected_live)
        if fw_type == "efi":
            install_uefi_grub(root, efi_directory, bootloader_id, grub_install_cmd, runner)
        elif install_path:
            install_bios_grub(install_path, grub_install_cmd, runner)
        run_grub_mkconfig(grub_mkconfig_cmd, grub_cfg, runner)
    except BootloaderError as err:
        libcalamares.utils.warning(f"bootloader: {err.summary}: {err.details}")
        # the last page's words for it (strings.js, failures)
        return (err.summary, f"{err.details}\nSETUP-START")

    return None
