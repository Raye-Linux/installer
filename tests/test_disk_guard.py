# SPDX-License-Identifier: GPL-3.0-or-later
"""The PC's own disks can't be written while Raye runs from the stick, until
Setup is told to install on one: not even the journal repair a read-only
mount makes (measured in VM 190 on 2026-12-24: 9800 bytes of an ext4 volume
and 59471 of a btrfs one, only by starting the 3.0.1 stick)."""
import importlib
import os
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).parent.parent
GUARD = REPO / "usr/libexec/raye-disk-guard"
RULE = REPO / "usr/lib/udev/rules.d/05-raye-disk-guard.rules"
MOUNT = REPO / "usr/share/raye/setup/casper-mount"
HOOK = REPO / "usr/share/initramfs-tools/hooks/raye_disk_guard"
sys.path.insert(0, str(REPO / "usr/lib/calamares/modules/rayedisk"))
apply = importlib.import_module("rayedisk_apply")
probe = importlib.import_module("rayedisk_probe")


@pytest.fixture
def pc(tmp_path):
    """sda with sda1, as /sys shows them, and blockdev writing down its calls."""
    disk = tmp_path / "devices/sda"
    (disk / "sda1").mkdir(parents=True)
    (disk / "ro").write_text("0\n")
    (disk / "sda1/partition").write_text("1\n")
    names = tmp_path / "block"
    names.mkdir()
    (names / "sda").symlink_to(disk)
    (names / "sda1").symlink_to(disk / "sda1")
    stub = tmp_path / "stub"
    stub.mkdir()
    (stub / "blockdev").write_text(f'#!/bin/sh\necho "$*" >> "{tmp_path}/calls"\n')
    (stub / "blockdev").chmod(0o755)
    return tmp_path


def guard(pc, *args):
    env = {"PATH": f"{pc / 'stub'}:/usr/bin:/bin", "RAYE_DISK_GUARD_RUN": str(pc / "run"),
           "RAYE_DISK_GUARD_SYS": str(pc / "block")}
    subprocess.run(["sh", str(GUARD), *args], env=env, check=True)
    calls = pc / "calls"
    return calls.read_text().splitlines() if calls.exists() else []


def test_a_disk_is_locked_when_it_appears(pc):
    assert guard(pc, "lock", "sda") == ["--setro /dev/sda"]
    assert (pc / "run/sda").exists()


def test_a_disk_that_was_write_protected_is_not_called_ours(pc):
    (pc / "devices/sda/ro").write_text("1\n")
    assert guard(pc, "lock", "sda") == []
    assert guard(pc, "unlock", "/dev/sda") == []


@pytest.mark.parametrize("node", ["/dev/sda", "/dev/sda1"])
def test_the_install_opens_the_whole_disk_and_it_stays_open(pc, node):
    guard(pc, "lock", "sda")
    assert guard(pc, "unlock", node)[-1] == "--setrw /dev/sda"
    # udev says "add" again: the install must not lose its disk
    assert guard(pc, "lock", "sda")[-1] == "--setrw /dev/sda"


def test_the_rule_acts_on_the_stick_only_and_leaves_usb_drives_alone():
    lines = [l for l in RULE.read_text().splitlines() if l and not l.startswith("#")]
    run = next(i for i, l in enumerate(lines) if l.startswith("RUN"))
    for line in ('ENV{boot}!="casper", GOTO="raye_disk_guard_end"', 'SUBSYSTEMS=="usb", GOTO="raye_disk_guard_end"',
                 'ENV{DEVTYPE}!="disk", GOTO="raye_disk_guard_end"'):
        assert lines.index(line) < run


def test_the_live_start_file_gets_the_lock_before_casper_looks():
    text = HOOK.read_text()
    assert "/usr/libexec/raye-disk-guard" in text and "05-raye-disk-guard.rules" in text and "blockdev" in text
    assert '"$DESTDIR/scripts/casper-helpers"' in text
    subprocess.run(["sh", "-n", str(HOOK)], check=True)


def mounted(tmp_path, shell, *args, ro="0"):
    (tmp_path / "vol").mkdir(exist_ok=True)
    (tmp_path / "vol/ro").write_text(ro + "\n")
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "mount").write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    (stub / "mount").chmod(0o755)
    script = MOUNT.read_text().replace('/sys/class/block/${raye_node##*/}/ro', str(tmp_path / "vol/ro"))
    return subprocess.run([*shell, "-c", script + '\nmount "$@"', "x", *args], capture_output=True, text=True, check=True,
                          env={"PATH": f"{stub}:/usr/bin:/bin"}).stdout.splitlines()


@pytest.mark.parametrize("fstype, safe", [("ext4", ",noload"), ("ext3", ",noload"), ("btrfs", ",rescue=nologreplay"),
                                          ("xfs", ",norecovery"), ("ext2", ""), ("vfat", ""), ("iso9660", "")])
def test_casper_looks_without_repairing(tmp_path, fstype, safe):
    assert mounted(tmp_path, ["sh"], "-t", fstype, "-o", "ro,noatime", "/dev/sda2", "/cdrom") == \
        ["-t", fstype, "-o", "ro,noatime" + safe, "/dev/sda2", "/cdrom"]


def test_casper_can_only_read_a_locked_disk(tmp_path):
    """iso-scan asks for rw: an image kept on the PC's own disk still starts."""
    asked = ("-t", "ext4", "-o", "rw", "/dev/sda2", "/isodevice")
    assert mounted(tmp_path, ["sh"], *asked, ro="1") == ["-t", "ext4", "-o", "ro,noload", "/dev/sda2", "/isodevice"]
    assert mounted(tmp_path, ["sh"], *asked) == list(asked)


def test_other_mounts_of_casper_stay_as_they_are(tmp_path):
    for args in (["-o", "bind", "/a b", "/c"], ["-t", "overlay", "-o", "lowerdir=/x,upperdir=/y", "/cow", "/root"],
                 ["-w", "/dev/sdb4", "/log"]):
        assert mounted(tmp_path, ["sh"], *args) == args


def test_setup_offers_a_disk_that_only_the_guard_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "GUARD", str(tmp_path))
    assert not probe.guarded("/dev/sda")
    (tmp_path / "sda").touch()
    assert probe.guarded("/dev/sda")


def test_the_install_opens_its_disk_and_the_home_it_takes_over_and_no_other():
    calls = []
    writer = apply.Writer(lambda argv, **more: calls.append(argv), None)
    writer.unlock({"disk": "/dev/sda", "keep": {"home": "/dev/sdb2"}})
    writer.unlock({"disk": "/dev/sdc", "keep": None})
    assert [c[1:] for c in calls] == [["unlock", "/dev/sda"], ["unlock", "/dev/sdb2"], ["unlock", "/dev/sdc"]]
    assert os.path.basename(calls[0][0]) == GUARD.name


@pytest.mark.parametrize("step", ["apply", "apply_keep"])
def test_nothing_is_written_before_the_disk_is_open(step):
    """...and it is opened only after it proved to be the disk of the plan."""
    body = (REPO / "usr/lib/calamares/modules/rayedisk/rayedisk_apply.py").read_text()
    body = body.split(f"    def {step}(self", 1)[1]
    assert body.index("self.same_disk(plan)") < body.index("self.unlock(plan)") < body.index("self.unmount(")
