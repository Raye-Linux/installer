# SPDX-License-Identifier: GPL-3.0-or-later
"""Bootloader diagnostics, UEFI NVRAM fallback, package guards, and live-USB guards."""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).parent.parent
BOOTLOADER_DIR = ROOT / "usr/lib/calamares/modules/bootloader"
BOOTLOADER_DESC = BOOTLOADER_DIR / "module.desc"
BOOTLOADER_MAIN = BOOTLOADER_DIR / "main.py"
EFI_ENTRY = ROOT / "usr/libexec/raye-efi-entry"
RAYEDISK_DIR = ROOT / "usr/lib/calamares/modules/rayedisk"


def load_bootloader(gs_values=None, config=None):
    """Load Raye's bootloader/main.py with a lightweight fake libcalamares."""
    assert BOOTLOADER_MAIN.is_file(), f"missing {BOOTLOADER_MAIN}"
    logs = {"debug": [], "warning": []}
    store = dict(gs_values or {})
    cfg = {
        "efiBootLoader": "grub",
        "grubInstall": "grub-install",
        "grubMkconfig": "grub-mkconfig",
        "grubCfg": "/boot/grub/grub.cfg",
        "efiBootloaderId": "ubuntu",
    }
    if config:
        cfg.update(config)

    fake_lc = types.ModuleType("libcalamares")
    fake_utils = types.ModuleType("libcalamares.utils")
    fake_utils.debug = lambda msg: logs["debug"].append(str(msg))
    fake_utils.warning = lambda msg: logs["warning"].append(str(msg))

    class _GS:
        def value(self, key):
            return store.get(key)

        def contains(self, key):
            return key in store

        def insert(self, key, val):
            store[key] = val

    class _Job:
        configuration = cfg
        working_path = str(BOOTLOADER_DIR)

    fake_lc.utils = fake_utils
    fake_lc.globalstorage = _GS()
    fake_lc.job = _Job()

    sys.modules["libcalamares"] = fake_lc
    sys.modules["libcalamares.utils"] = fake_utils
    spec = importlib.util.spec_from_file_location("raye_bootloader_main", BOOTLOADER_MAIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, logs, store


def make_target_root(tmp_path, *, bios=True, uefi=True, shim=True, signed_grub=True,
                     grub_bin=True, mkconfig_bin=True):
    root = tmp_path / "target"
    (root / "boot/grub").mkdir(parents=True)
    (root / "boot/efi").mkdir(parents=True)
    if grub_bin:
        p = root / "usr/sbin/grub-install"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("#!/bin/sh\n")
        p.chmod(0o755)
    if mkconfig_bin:
        p = root / "usr/sbin/grub-mkconfig"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("#!/bin/sh\n")
        p.chmod(0o755)
    if bios:
        d = root / "usr/lib/grub/i386-pc"
        d.mkdir(parents=True)
        (d / "modinfo.sh").write_text("grub_modinfo_platform=pc\n")
        (d / "boot.img").write_bytes(b"BOOTIMG")
    if uefi:
        d = root / "usr/lib/grub/x86_64-efi"
        d.mkdir(parents=True)
        (d / "modinfo.sh").write_text("grub_modinfo_platform=efi\n")
    if signed_grub:
        d = root / "usr/lib/grub/x86_64-efi-signed"
        d.mkdir(parents=True)
        (d / "grubx64.efi.signed").write_bytes(b"SIGNED_GRUB_BIN")
    if shim:
        d = root / "usr/lib/shim"
        d.mkdir(parents=True)
        (d / "shimx64.efi.signed.latest").write_bytes(b"SIGNED_SHIM_BIN")
        (d / "mmx64.efi").write_bytes(b"MOKMANAGER_BIN")
    return root


def _bios_gs(root, disk="/dev/sda"):
    return {
        "firmwareType": "bios",
        "rootMountPoint": str(root),
        "bootLoader": {"installPath": disk},
        "partitions": [
            {"device": f"{disk}1", "mountPoint": "/boot", "fs": "ext4"},
            {"device": f"{disk}2", "mountPoint": "/", "fs": "btrfs"},
        ],
    }


def _efi_gs(root, disk="/dev/sda"):
    return {
        "firmwareType": "efi",
        "rootMountPoint": str(root),
        "efiSystemPartition": "/boot/efi",
        "partitions": [
            {"device": f"{disk}1", "mountPoint": "/boot/efi", "fs": "fat32"},
            {"device": f"{disk}2", "mountPoint": "/boot", "fs": "ext4"},
            {"device": f"{disk}3", "mountPoint": "/", "fs": "btrfs"},
        ],
    }


# ---- 1. Module wiring ----

def test_module_desc_uses_raye_bootloader_script():
    text = BOOTLOADER_DESC.read_text()
    script = re.search(r'^script:\s+"(.*)"$', text, re.M).group(1)
    assert script == "/usr/lib/calamares/modules/bootloader/main.py"
    assert BOOTLOADER_MAIN.is_file()


def test_pretty_name_matches_install_stage_rules():
    mod, _, _ = load_bootloader()
    assert mod.pretty_name() == "Install bootloader."


# ---- 2. Diagnosable stderr on failure ----

def test_bios_grub_install_failure_shows_real_stderr_in_dialog_and_log(tmp_path):
    root = make_target_root(tmp_path)
    mod, logs, _ = load_bootloader(_bios_gs(root, "/dev/sdb"))

    def fake_run(argv):
        if argv[0] == "grub-install":
            return 1, "", "Installing for i386-pc platform.\ngrub-install: error: embedding is not possible.\n"
        return 0, "", ""

    result = mod.run(run_target=fake_run, live_disks=set())
    assert result is not None
    title, details = result
    assert "Bootloader" in title
    assert "grub-install" in details
    assert "1" in details
    assert "embedding is not possible" in details
    assert any("embedding is not possible" in line for line in logs["warning"])


def test_grub_mkconfig_failure_shows_real_stderr(tmp_path):
    root = make_target_root(tmp_path)
    mod, logs, _ = load_bootloader(_bios_gs(root, "/dev/sda"))

    def fake_run(argv):
        if argv[0] == "grub-mkconfig":
            return 1, "", "grub-probe: error: cannot find a GRUB drive for /dev/sda2.\n"
        return 0, "", ""

    result = mod.run(run_target=fake_run, live_disks=set())
    assert result is not None
    _, details = result
    assert "grub-mkconfig" in details
    assert "cannot find a GRUB drive" in details
    assert any("cannot find a GRUB drive" in line for line in logs["warning"])


def test_long_stderr_keeps_tail_lines(tmp_path):
    root = make_target_root(tmp_path)
    mod, _, _ = load_bootloader(_bios_gs(root, "/dev/sda"))
    noisy = "\n".join(f"noise line {i}" for i in range(40)) + "\ngrub-install: error: final root cause\n"

    def fake_run(argv):
        if argv[0] == "grub-install":
            return 1, "", noisy
        return 0, "", ""

    _, details = mod.run(run_target=fake_run, live_disks=set())
    assert "final root cause" in details
    assert "noise line 0" not in details


# ---- 3. UEFI normal path and NVRAM-failure fallback ----

def test_uefi_normal_path_runs_once_and_logs_path(tmp_path):
    root = make_target_root(tmp_path)
    mod, logs, _ = load_bootloader(_efi_gs(root, "/dev/sda"))
    calls = []

    def fake_run(argv):
        calls.append(list(argv))
        return 0, "", ""

    result = mod.run(run_target=fake_run, live_disks=set())
    assert result is None
    gi_calls = [c for c in calls if c[0] == "grub-install"]
    assert len(gi_calls) == 1
    assert "--no-nvram" not in gi_calls[0]
    assert "--removable" not in gi_calls[0]
    assert any("grub-mkconfig" == c[0] for c in calls)
    assert any("normal" in line.lower() and "nvram" in line.lower() for line in logs["debug"])


def test_uefi_nvram_failure_retries_removable_and_installs_shim_fallback(tmp_path):
    root = make_target_root(tmp_path)
    mod, logs, _ = load_bootloader(_efi_gs(root, "/dev/sda"))
    calls = []

    def fake_run(argv):
        calls.append(list(argv))
        if argv[0] == "grub-install" and "--no-nvram" not in argv:
            return 1, "", "Could not prepare Boot variable: No space left on device\ngrub-install: error: efibootmgr failed to register the boot entry: Input/output error.\n"
        if argv[0] == "grub-install" and "--no-nvram" in argv:
            # Simulate grub-install --removable creating EFI/BOOT/grub.cfg & BOOTX64.EFI
            boot_dir = root / "boot/efi/EFI/BOOT"
            boot_dir.mkdir(parents=True, exist_ok=True)
            (boot_dir / "BOOTX64.EFI").write_bytes(b"SIGNED_SHIM_BIN")
            (boot_dir / "grubx64.efi").write_bytes(b"SIGNED_GRUB_BIN")
            (boot_dir / "grub.cfg").write_text("search.fs_uuid fake root\nset prefix=($root)'/grub'\n")
            return 0, "", ""
        return 0, "", ""

    result = mod.run(run_target=fake_run, live_disks=set())
    assert result is None
    gi_calls = [c for c in calls if c[0] == "grub-install"]
    assert len(gi_calls) == 2
    assert "--no-nvram" in gi_calls[1] and "--removable" in gi_calls[1]
    # Fallback path has shim as BOOTX64.EFI + grubx64.efi + mmx64.efi
    assert (root / "boot/efi/EFI/BOOT/BOOTX64.EFI").read_bytes() == b"SIGNED_SHIM_BIN"
    assert (root / "boot/efi/EFI/BOOT/grubx64.efi").read_bytes() == b"SIGNED_GRUB_BIN"
    assert (root / "boot/efi/EFI/BOOT/mmx64.efi").read_bytes() == b"MOKMANAGER_BIN"
    # Signed Ubuntu GRUB searches EFI/ubuntu/grub.cfg, so it must also be populated
    assert (root / "boot/efi/EFI/ubuntu/grub.cfg").is_file()
    assert (root / "boot/efi/EFI/ubuntu/shimx64.efi").read_bytes() == b"SIGNED_SHIM_BIN"
    assert (root / "boot/efi/EFI/ubuntu/grubx64.efi").read_bytes() == b"SIGNED_GRUB_BIN"
    # Logged primary stderr and fallback path used
    assert any("efibootmgr failed" in line for line in logs["warning"])
    assert any("fallback" in line.lower() and "--no-nvram" in line for line in logs["debug"] + logs["warning"])


def test_uefi_fallback_replaces_unsigned_bootx64_with_shim_when_shim_present(tmp_path):
    """Even if grub-install --removable only dropped grubx64 as BOOTX64.EFI,
    shim must land at BOOTX64.EFI with grubx64.efi next to it."""
    root = make_target_root(tmp_path)
    mod, _, _ = load_bootloader(_efi_gs(root, "/dev/sda"))

    def fake_run(argv):
        if argv[0] == "grub-install" and "--no-nvram" not in argv:
            return 1, "", "efibootmgr: Operation not permitted\n"
        if argv[0] == "grub-install" and "--no-nvram" in argv:
            boot_dir = root / "boot/efi/EFI/BOOT"
            boot_dir.mkdir(parents=True, exist_ok=True)
            (boot_dir / "BOOTX64.EFI").write_bytes(b"PLAIN_GRUB")
            (boot_dir / "grub.cfg").write_text("configfile /grub/grub.cfg\n")
            return 0, "", ""
        return 0, "", ""

    result = mod.run(run_target=fake_run, live_disks=set())
    assert result is None
    assert (root / "boot/efi/EFI/BOOT/BOOTX64.EFI").read_bytes() == b"SIGNED_SHIM_BIN"
    assert (root / "boot/efi/EFI/BOOT/grubx64.efi").read_bytes() == b"SIGNED_GRUB_BIN"
    assert (root / "boot/efi/EFI/BOOT/mmx64.efi").read_bytes() == b"MOKMANAGER_BIN"


def test_uefi_both_attempts_fail_reports_both_stderrs(tmp_path):
    root = make_target_root(tmp_path)
    mod, logs, _ = load_bootloader(_efi_gs(root, "/dev/sda"))

    def fake_run(argv):
        if argv[0] == "grub-install" and "--no-nvram" not in argv:
            return 1, "", "primary error: efibootmgr failed\n"
        if argv[0] == "grub-install" and "--no-nvram" in argv:
            return 1, "", "fallback error: /boot/efi doesn't look like an EFI partition\n"
        return 0, "", ""

    result = mod.run(run_target=fake_run, live_disks=set())
    assert result is not None
    _, details = result
    assert "primary error: efibootmgr failed" in details
    assert "fallback error: /boot/efi doesn't look like an EFI partition" in details


# ---- 4. Missing GRUB / shim package guards ----

def test_bios_missing_grub_pc_bin_fails_with_clear_package_message(tmp_path):
    root = make_target_root(tmp_path, bios=False)
    mod, _, _ = load_bootloader(_bios_gs(root, "/dev/sda"))
    called = []
    result = mod.run(run_target=lambda argv: (called.append(argv), (0, "", ""))[1], live_disks=set())
    assert result is not None
    _, details = result
    assert "grub-pc-bin" in details
    assert "/usr/lib/grub/i386-pc" in details
    assert not called


def test_uefi_missing_grub_efi_bin_fails_with_clear_package_message(tmp_path):
    root = make_target_root(tmp_path, uefi=False)
    mod, _, _ = load_bootloader(_efi_gs(root, "/dev/sda"))
    called = []
    result = mod.run(run_target=lambda argv: (called.append(argv), (0, "", ""))[1], live_disks=set())
    assert result is not None
    _, details = result
    assert "grub-efi-amd64-bin" in details
    assert not called


def test_uefi_missing_shim_or_signed_grub_fails_with_clear_package_message(tmp_path):
    root = make_target_root(tmp_path, shim=False, signed_grub=False)
    mod, _, _ = load_bootloader(_efi_gs(root, "/dev/sda"))
    called = []
    result = mod.run(run_target=lambda argv: (called.append(argv), (0, "", ""))[1], live_disks=set())
    assert result is not None
    _, details = result
    assert "shim-signed" in details
    assert "grub-efi-amd64-signed" in details
    assert not called


# ---- 5. Target disk vs live USB stick (/dev/sda or /dev/sdb) ----

@pytest.mark.parametrize("usb_disk,ssd_disk", [("/dev/sda", "/dev/sdb"), ("/dev/sdb", "/dev/sda")])
def test_bios_refuses_installing_grub_onto_live_usb_stick(tmp_path, usb_disk, ssd_disk):
    root = make_target_root(tmp_path)
    mod, _, _ = load_bootloader(_bios_gs(root, usb_disk))
    called = []
    result = mod.run(run_target=lambda argv: (called.append(argv), (0, "", ""))[1],
                     live_disks={usb_disk})
    assert result is not None
    _, details = result
    assert usb_disk in details
    assert "live" in details.lower() or "usb" in details.lower()
    assert not called


@pytest.mark.parametrize("usb_disk,ssd_disk", [("/dev/sda", "/dev/sdb"), ("/dev/sdb", "/dev/sda")])
def test_bios_refuses_mismatched_bootloader_disk_vs_root_disk(tmp_path, usb_disk, ssd_disk):
    root = make_target_root(tmp_path)
    gs = _bios_gs(root, ssd_disk)
    gs["bootLoader"] = {"installPath": usb_disk}
    mod, _, _ = load_bootloader(gs)
    called = []
    result = mod.run(run_target=lambda argv: (called.append(argv), (0, "", ""))[1],
                     live_disks=set())
    assert result is not None
    _, details = result
    assert usb_disk in details and ssd_disk in details
    assert not called


@pytest.mark.parametrize("usb_disk,ssd_disk", [("/dev/sda", "/dev/sdb"), ("/dev/sdb", "/dev/sda")])
def test_uefi_refuses_esp_on_live_usb_stick(tmp_path, usb_disk, ssd_disk):
    root = make_target_root(tmp_path)
    mod, _, _ = load_bootloader(_efi_gs(root, usb_disk))
    called = []
    result = mod.run(run_target=lambda argv: (called.append(argv), (0, "", ""))[1],
                     live_disks={usb_disk})
    assert result is not None
    _, details = result
    assert usb_disk in details
    assert not called


@pytest.mark.parametrize("usb_disk,ssd_disk", [("/dev/sda", "/dev/sdb"), ("/dev/sdb", "/dev/sda")])
def test_rayedisk_picks_ssd_not_usb_when_usb_is_sda_or_sdb(usb_disk, ssd_disk):
    sys.path.insert(0, str(RAYEDISK_DIR))
    import rayedisk_core as core
    import rayedisk_probe as probe

    lsblk_data = {
        "blockdevices": [
            {
                "path": usb_disk, "type": "disk", "size": 16 * core.GIB, "model": "USB Flash",
                "rm": True, "tran": "usb", "fstype": "iso9660", "label": "Raye", "uuid": "u1",
                "partuuid": None, "mountpoints": [None], "log-sec": 512,
                "children": [
                    {"path": f"{usb_disk}1", "type": "part", "size": 4 * core.GIB,
                     "fstype": "iso9660", "mountpoints": ["/cdrom"]},
                ],
            },
            {
                "path": ssd_disk, "type": "disk", "size": 256 * core.GIB, "model": "Lenovo SSD",
                "rm": False, "tran": "sata", "fstype": None, "label": None, "uuid": None,
                "partuuid": None, "mountpoints": [None], "log-sec": 512,
                "children": [],
            },
        ]
    }

    def fake_run(argv, timeout=60):
        cmd = argv[0]
        if cmd == "lsblk":
            return 0, json.dumps(lsblk_data)
        if cmd == "/usr/libexec/raye-preflight":
            return 0, ""
        if cmd == "udevadm":
            dev = argv[-1].split("=", 1)[1]
            return 0, f"ID_SERIAL=SER_{os.path.basename(dev)}\nID_MODEL=MODEL\n"
        if cmd == "blockdev":
            dev = argv[-1]
            return 0, str(16 * core.GIB if dev == usb_disk else 256 * core.GIB)
        if cmd == "sfdisk":
            return 1, ""
        if cmd == "wipefs":
            return 0, '{"signatures":[]}'
        if cmd == "findmnt":
            return 0, f"{usb_disk}1\n" if "/cdrom" in argv else ""
        return 1, ""

    _, disks = probe.read_machine(run=fake_run, look=False)
    rep = core.report("bios", disks)
    by_node = {d["node"]: d for d in rep["disks"]}
    assert by_node[usb_disk]["blocked"] == "live"
    assert by_node[ssd_disk]["blocked"] == ""
    usable = [d["node"] for d in rep["disks"] if not d["blocked"]]
    assert usable == [ssd_disk]


def test_raye_efi_entry_logs_efibootmgr_stderr_and_keeps_fallback(tmp_path):
    """When NVRAM writes fail, raye-efi-entry logs stderr and still installs EFI/BOOT fallback."""
    esp = tmp_path / "boot/efi"
    src = esp / "EFI/ubuntu"
    src.mkdir(parents=True)
    (src / "shimx64.efi").write_bytes(b"SHIM")
    (src / "grubx64.efi").write_bytes(b"GRUB")
    (src / "mmx64.efi").write_bytes(b"MM")
    efi_dir = tmp_path / "sys/firmware/efi"
    efi_dir.mkdir(parents=True)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "findmnt").write_text("#!/bin/sh\necho /dev/sda1\n")
    (bindir / "lsblk").write_text("#!/bin/sh\ncase \"$*\" in *PARTN*) echo 1;; *PKNAME*) echo sda;; esac\n")
    (bindir / "efibootmgr").write_text(
        "#!/bin/sh\necho 'Could not prepare Boot variable: No space left on device' >&2\nexit 1\n"
    )
    for name in ("findmnt", "lsblk", "efibootmgr"):
        (bindir / name).chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}",
               RAYE_EFI_DIR=str(efi_dir), RAYE_ESP=str(esp))
    proc = subprocess.run(["/bin/sh", str(EFI_ENTRY)], env=env, capture_output=True, text=True)
    assert proc.returncode == 0
    assert "No space left on device" in proc.stderr
    assert (esp / "EFI/BOOT/BOOTX64.EFI").read_bytes() == b"SHIM"
    assert (esp / "EFI/BOOT/grubx64.efi").read_bytes() == b"GRUB"
    assert (esp / "EFI/BOOT/mmx64.efi").read_bytes() == b"MM"
