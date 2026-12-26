# SPDX-License-Identifier: GPL-3.0-or-later
"""The copy of the system: what went wrong is read from what rsync and the
kernel said, never from the exit code alone. The lines below were measured on
2026-12-21 in the 3.0.1 live session, one fault at a time."""
import importlib.machinery
import importlib.util
import json
import mmap
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import types

import pytest

REPO = pathlib.Path(__file__).parent.parent
MODULE = REPO / "usr/lib/calamares/modules/rayecopy"
sys.path.insert(0, str(MODULE))
import rayecopy_core as core  # noqa: E402

SUMMARY = "rsync error: some files/attrs were not transferred (see previous errors) (code 23) at main.c(1416) [sender=3.5.2]"
FULL_BTRFS = ['rsync: [receiver] write failed on "/t/x86_64-linux-gnu/libQt5Gui.so.5.15.18": No space left on device (28)',
              "rsync error: error in file IO (code 11) at receiver.c(660) [receiver=3.5.2]",
              "rsync: [sender] write error: Broken pipe (32)"]
FULL_EXT4 = ['rsync: [generator] symlink "/t/icons/a.svg" -> "b.svg" failed: No space left on device (28)', SUMMARY]
DEAD_BTRFS = ['rsync: [generator] symlink "/t/a.svg" -> "b.svg" failed: Read-only file system (30)',
              'rsync: [generator] recv_generator: mkdir "/t/xtables" failed: Input/output error (5)', SUMMARY]
DEAD_BTRFS_KERNEL = ["BTRFS error (device dm-2): bdev /dev/mapper/t errs: wr 1, rd 0, flush 0, corrupt 0, gen 0",
                     "BTRFS info (device dm-2 state EA): forced readonly"]
DEAD_EXT4 = ['rsync: [generator] symlink "/t/app.svg" -> "gitkraken.svg" failed: Input/output error (5)', SUMMARY]
BAD_STICK = ['rsync: [sender] read errors mapping "/s/x86_64-linux-gnu/libe2p.so.2.3": Input/output error (5)',
             "ERROR: x86_64-linux-gnu/libfaad.so.2 failed verification -- update discarded.", SUMMARY]
BAD_STICK_KERNEL = ["SQUASHFS error: zstd decompression failed, data probably corrupt",
                    "SQUASHFS error: Failed to read block 0x15a74d6b: -5"]
KILLED = ["Memory cgroup out of memory: Killed process 3053 (rsync) total-vm:26044kB, anon-rss:2196kB"]


@pytest.mark.parametrize("code, errors, kernel, target, expected", [
    (11, FULL_BTRFS, [], {"dm-0"}, core.FULL),
    (23, FULL_EXT4, [], {"dm-0"}, core.FULL),
    (23, DEAD_BTRFS, DEAD_BTRFS_KERNEL, {"dm-2"}, core.DISK),
    (23, DEAD_EXT4, [], set(), core.DISK),
    (11, ['rsync: [receiver] write failed on "/t/x": Input/output error (5)'], [], set(), core.DISK),
    (23, BAD_STICK, BAD_STICK_KERNEL, {"sda3", "sda"}, core.STICK),
    (-9, [], KILLED, {"sda3"}, core.MEMORY),
    (22, [], [], set(), core.MEMORY),
    (12, ["rsync: connection unexpectedly closed"], [], set(), core.UNKNOWN),
    (-9, [], [], set(), core.UNKNOWN),
])
def test_each_fault_gets_its_own_cause(code, errors, kernel, target, expected):
    assert core.cause(code, errors, kernel, target) == expected


def test_the_stick_is_never_blamed_for_code_11_or_for_an_error_on_the_disk():
    assert core.cause(11, [], [], {"sda"}) == core.UNKNOWN
    assert core.cause(11, [], ["I/O error, dev sda, sector 2048 op 0x1:(WRITE)"], {"sda", "sda3"}) == core.DISK
    # another disk of the PC is not the one Raye was written to
    assert core.cause(11, [], ["I/O error, dev sdc, sector 2048 op 0x1:(WRITE)"], {"sda"}) == core.UNKNOWN


def test_code_23_is_only_fine_when_all_of_it_is_harmless():
    fat = ['rsync: [generator] chown "/t/boot/efi" failed: Operation not permitted (1)',
           'rsync: [receiver] rsync_xattr_set: lsetxattr("/t/boot/efi/x","security.selinux") failed: Operation not supported (95)',
           SUMMARY]
    assert not core.failed(0, [])
    assert not core.failed(23, fat)
    assert core.failed(23, fat + BAD_STICK)
    assert core.failed(23, FULL_EXT4)
    assert core.failed(11, [])


def test_the_useful_lines_are_the_first_real_ones():
    lines = core.useful(FULL_BTRFS, ["audit: x", *BAD_STICK_KERNEL])
    assert lines[0].startswith("rsync: [receiver] write failed")
    assert not any("Broken pipe" in line or "audit" in line for line in lines)
    assert BAD_STICK_KERNEL[0] in lines


def test_progress_lines():
    # as rsync 3.5.2 writes them, with a unit, and as older ones do
    assert core.copied_bytes("  1,741,652,148B  99%    106MB/s    0:00:16 (xfr#6739, to-chk=0/8895)") == 1741652148
    assert core.copied_bytes("          1,148B   0%    0B/s    0:00:00  ") == 1148
    assert core.copied_bytes("  1,234,567  45%   12.3MB/s    0:00:10 (xfr#1, to-chk=2/9)") == 1234567
    assert core.copied_bytes("sending incremental file list") is None


# ------------------------------------------------------------------ the job
class Storage(dict):
    def value(self, key):
        return self.get(key)


@pytest.fixture
def job(monkeypatch, tmp_path):
    fake = types.ModuleType("libcalamares")
    fake.utils = types.SimpleNamespace(debug=lambda *a: None, warning=lambda *a: None)
    fake.globalstorage = Storage(rootMountPoint=str(tmp_path / "root"))
    fake.job = types.SimpleNamespace(working_path=str(MODULE), setprogress=lambda p: None)
    monkeypatch.setitem(sys.modules, "libcalamares", fake)
    spec = importlib.util.spec_from_file_location("rayecopy_main", MODULE / "main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("CHOICES", "MEDIA", "IMAGE_SIZE", "IMAGE"):
        monkeypatch.setattr(module, name, str(tmp_path / name))
    monkeypatch.setattr(module.os.path, "ismount", lambda p: True)
    monkeypatch.setattr(module, "CHECKER", "raye-media-check-of-no-one")
    (tmp_path / "root").mkdir()
    module.home = tmp_path
    return module


def never(*_a, **_k):
    raise AssertionError("the copy started")


def test_too_little_room_stops_before_the_copy_with_both_figures(job, monkeypatch):
    (job.home / "IMAGE_SIZE").write_text("8606756864\n")
    monkeypatch.setattr(job, "free_bytes", lambda p: 3_100_000_000)
    monkeypatch.setattr(job, "copy", never)
    title, details = job.run()
    assert "10.6 GB" in details and "3.1 GB" in details
    assert "COPY-FULL" in details.split("\n")


def test_a_damaged_stick_stops_before_the_copy(job, monkeypatch):
    (job.home / "MEDIA").write_text("state=bad ./casper/filesystem.squashfs\n")
    monkeypatch.setattr(job, "copy", never)
    assert "COPY-STICK" in job.run()[1].split("\n")


def test_a_system_that_is_not_mounted_never_fills_the_memory(job, monkeypatch):
    monkeypatch.setattr(job.os.path, "ismount", lambda p: False)
    monkeypatch.setattr(job, "copy", never)
    assert "COPY-UNKNOWN" in job.run()[1].split("\n")


def rsync_that(monkeypatch, job, code, errors, kernel=()):
    monkeypatch.setattr(job, "run_rsync", lambda *a: (code, [e for e in errors if not core.harmless(e)]))
    monkeypatch.setattr(job.KernelLog, "lines", lambda self: list(kernel))
    monkeypatch.setattr(job.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))


def test_a_stick_that_cannot_be_read_never_counts_as_installed(job, monkeypatch):
    # Calamares' unpackfs went on after this: code 23 was a success to it
    rsync_that(monkeypatch, job, 23, BAD_STICK, BAD_STICK_KERNEL)
    title, details = job.copy(str(job.home / "root"), 0)
    assert "COPY-STICK" in details.split("\n")
    assert "rsync 23" in details and "read errors mapping" in details and "SQUASHFS error" in details


LOST_BTRFS = ["I/O error, dev sda, sector 20971520 op 0x1:(WRITE) flags 0x4000 phys_seg 8 prio class 0",
              "BTRFS error (device sda3): bdev /dev/sda3 errs: wr 1, rd 0, flush 0, corrupt 0, gen 0"]


@pytest.mark.parametrize("kernel, target, lost", [
    (LOST_BTRFS, {"sda", "sda3"}, True),
    (["Buffer I/O error on dev sda2, logical block 5, lost async page write"], {"sda2"}, True),
    (["EXT4-fs (sda2): mounted filesystem", "I/O error, dev sda, sector 9 op 0x0:(READ) flags 0x0"], {"sda", "sda2"}, False),
    (["BTRFS error (device sda3): bdev /dev/sda3 errs: wr 0, rd 1, flush 0, corrupt 0, gen 0"], {"sda3"}, False),
    (LOST_BTRFS, {"nvme0n1", "nvme0n1p3"}, False),
])
def test_a_write_the_disk_lost_is_told_from_the_rest(kernel, target, lost):
    assert bool(core.lost_writes(kernel, target)) is lost


def test_a_disk_that_loses_writes_after_the_copy_never_counts_as_installed(job, monkeypatch):
    # rsync hands its files to the memory and ends in 0; the disk fails later
    rsync_that(monkeypatch, job, 0, [], LOST_BTRFS)
    monkeypatch.setattr(job, "target_names", lambda root: {"sda", "sda3"})
    details = job.copy(str(job.home / "root"), 0)[1]
    assert "COPY-DISK" in details.split("\n") and "sector 20971520" in details


@pytest.mark.parametrize("said, code", [("Input/output error", core.DISK), ("No space left on device", core.FULL)])
def test_what_the_last_flush_says_counts_too(job, monkeypatch, said, code):
    rsync_that(monkeypatch, job, 0, [])
    monkeypatch.setattr(job, "flush", lambda root: [f"sync: error syncing '/t': {said}"])
    monkeypatch.setattr(job, "free_bytes", lambda p: 0)
    assert code in job.copy(str(job.home / "root"), 0)[1].split("\n")


def test_the_copy_is_flushed_before_the_kernel_is_asked(job, monkeypatch):
    order = []
    rsync_that(monkeypatch, job, 0, [])
    monkeypatch.setattr(job, "flush", lambda root: order.append("flush") or [])
    monkeypatch.setattr(job.KernelLog, "lines", lambda self: order.append("kernel") or [])
    assert job.copy(str(job.home / "root"), 0) is None
    assert order == ["flush", "kernel"]


def test_harmless_attribute_errors_are_a_success(job, monkeypatch):
    rsync_that(monkeypatch, job, 23, [SUMMARY])
    assert job.copy(str(job.home / "root"), 0) is None


def test_every_language_says_everything(job):
    for lang, words in job.TEXT.items():
        assert set(words) == set(job.TEXT["en"]), lang
        assert "%1" in words[core.FULL] and "%2" in words[core.FULL], lang


@pytest.mark.skipif(not shutil.which("rsync"), reason="rsync is missing")
def test_a_real_copy_brings_everything_and_reports_its_progress(job):
    source, root = job.home / "source", job.home / "root"
    (source / "etc").mkdir(parents=True)
    (source / "etc/hostname").write_text("raye\n")
    (source / "proc").mkdir()
    (source / "proc/left-out").write_text("x")
    sys.modules["libcalamares"].globalstorage["extraMounts"] = [{"mountPoint": "/proc"}]
    seen = []
    sys.modules["libcalamares"].job.setprogress = seen.append
    code, errors = job.run_rsync(str(source), str(root), 5)
    assert (code, errors) == (0, [])
    assert (root / "etc/hostname").read_text() == "raye\n"
    assert not (root / "proc/left-out").exists()
    assert seen and max(seen) <= 1.0


@pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("rsync"), reason="mounts a small disk: root only")
def test_a_real_full_disk_is_called_full(job):
    source, root = job.home / "source", job.home / "root"
    source.mkdir()
    (source / "big").write_bytes(os.urandom(3 * 1024 * 1024))
    if subprocess.run(["mount", "-t", "tmpfs", "-o", "size=1m", "tmpfs", str(root)], capture_output=True).returncode:
        pytest.skip("no mounts here")
    try:
        code, errors = job.run_rsync(str(source), str(root), 0)
    finally:
        subprocess.run(["umount", str(root)], check=True)
    assert core.failed(code, errors)
    assert core.cause(code, errors, []) == core.FULL
    assert core.full_path(errors).startswith(str(root))


# ------------------------------------------------------------ how it is wired
def test_setup_uses_this_step_and_not_calamares_own():
    text = (REPO / "etc/calamares/settings.conf").read_text()
    steps = [line.strip()[2:] for line in text.split("- exec:")[1].split("- show:")[0].splitlines() if line.strip()]
    assert "unpackfs" not in steps
    assert steps.index("mount") + 1 == steps.index("rayecopy")


def test_the_copy_has_its_share_of_the_progress_bar():
    """Every other step counts for 1: at 1 too, the longest one stood still at 7 %."""
    text = (REPO / "usr/lib/calamares/modules/rayecopy/module.desc").read_text()
    assert re.search(r"^weight:\s+12$", text, re.M)


# ------------------------------------------------------------ the stick check
def load_script(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), str(REPO / "usr/libexec" / name))
    module = types.ModuleType(loader.name)
    loader.exec_module(module)
    return module


@pytest.fixture
def stick(tmp_path):
    import hashlib
    top = tmp_path / "stick"
    (top / "casper").mkdir(parents=True)
    (top / "casper/filesystem.squashfs").write_bytes(b"raye" * 1000)
    (top / "boot.catalog").write_bytes(b"written after the list")
    md5 = hashlib.md5((top / "casper/filesystem.squashfs").read_bytes()).hexdigest()
    (top / "md5sum.txt").write_text(f"{md5}  ./casper/filesystem.squashfs\n{'0' * 32}  ./boot.catalog\n")
    return top


def test_a_good_stick_is_good_although_the_boot_catalog_never_matches(stick):
    # seen on the 2.0 and 3.0.1 images: the catalog is made after the list
    assert load_script("raye-media-check").check(stick, rest=lambda s: None) == "state=good"


def test_a_damaged_file_or_a_missing_one_is_bad(stick):
    check = load_script("raye-media-check").check
    image = stick / "casper/filesystem.squashfs"
    image.write_bytes(b"raye" * 999 + b"rayf")
    assert check(stick, rest=lambda s: None) == "state=bad ./casper/filesystem.squashfs"
    image.unlink()
    assert check(stick, rest=lambda s: None).startswith("state=bad")


def test_without_checksums_nothing_is_claimed(tmp_path):
    assert load_script("raye-media-check").check(tmp_path, rest=lambda s: None) == "state=unknown"


def test_the_check_runs_in_the_background_and_stops_for_the_copy():
    run = (REPO / "usr/libexec/raye-setup-run").read_text()
    # without the lock of this Setup, or quitting and starting again does nothing
    assert '/usr/libexec/raye-media-check "$dir/media" >/dev/null 2>&1 9>&- &' in run
    assert '"pkill", "-TERM", "-f", CHECKER' in (MODULE / "main.py").read_text()


# ------------------------------------------------------------- saving the log
def disk(tran="usb", mounted=None, children=None, **more):
    return dict({"name": "sdb", "path": "/dev/sdb", "tran": tran, "mountpoints": [mounted], "ro": False,
                 "children": children or []}, **more)


def part(fstype="vfat", mounted=None, **more):
    return dict({"path": "/dev/sdb1", "fstype": fstype, "mountpoints": [mounted], "ro": False}, **more)


def test_the_log_only_goes_to_a_usb_volume_nothing_uses():
    volumes = load_script("raye-save-log").volumes
    pick = lambda *disks: [v["path"] for v in volumes({"blockdevices": list(disks)})]  # noqa: E731
    assert pick(disk(children=[part()])) == ["/dev/sdb1"]
    assert pick(disk(fstype="exfat")) == ["/dev/sdb"]
    assert pick(disk(tran="sata", children=[part()])) == []
    assert pick(disk(children=[part("iso9660")])) == []
    assert pick(disk(children=[part(), part(mounted="/cdrom")])) == []
    # Ventoy: the running image sits on a volume of the stick
    assert pick(disk(children=[part(children=[{"name": "ventoy"}])])) == []
    # the desktop opens a stick by itself as soon as it is plugged in
    assert pick(disk(children=[part(mounted="/run/media/raye/KEY")])) == ["/dev/sdb1"]
    assert pick(disk(fstype="vfat", mounted="/media/raye/KEY")) == ["/dev/sdb"]
    assert json.dumps(pick()) == "[]"


def test_a_stick_that_does_not_unmount_keeps_its_files(tmp_path, monkeypatch):
    script = load_script("raye-save-log")
    stick = tmp_path / "stick"
    stick.mkdir()
    (stick / "holiday.jpg").write_text("mine")
    monkeypatch.setattr(script.tempfile, "mkdtemp", lambda **_: str(stick))

    def run(argv):
        if argv[0] == "umount":
            raise subprocess.TimeoutExpired(argv, 60)
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(script, "run", run)
    assert script.save({"path": "/dev/sdb1"}, "log", "1")
    assert (stick / "holiday.jpg").read_text() == "mine"
    assert "TemporaryDirectory(" not in (REPO / "usr/libexec/raye-save-log").read_text()


def test_a_line_that_only_mentions_the_disk_is_no_disk_failure():
    errors = ['rsync: [sender] read errors mapping "/x/a": Input/output error (5)']
    kernel = ["BTRFS info (device sda2): enabling ssd", "SQUASHFS error: Failed to read block 0x1: -5"]
    assert core.cause(23, errors, kernel, {"sda2", "sda"}) == core.STICK


def test_try_again_closes_an_encrypted_disk_calamares_already_unmounted(tmp_path):
    tools, said = tmp_path / "bin", tmp_path / "said"
    tools.mkdir()
    fakes = {"dmsetup": "printf 'luks-12ab-34\\t(252:0)\\nvg-home\\t(252:1)\\n'",
             "cryptsetup": f'echo "$@" >> {said}', "id": "echo 0"}
    for name, body in fakes.items():
        (tools / name).write_text("#!/bin/sh\n" + body + "\n")
        (tools / name).chmod(0o755)
    subprocess.run(["sh", str(REPO / "usr/libexec/raye-setup-private"), "release"], check=True,
                   env={"PATH": f"{tools}:{os.environ['PATH']}"})
    assert said.read_text().split() == ["close", "luks-12ab-34"]


# ------------------------------------------------- a power cut in the middle
def test_the_mark_of_an_unfinished_copy_goes_with_the_last_step(tmp_path):
    main = (MODULE / "main.py").read_text()
    assert main.index("UNFINISHED), ") < main.index("return copy(root, total)")
    (tmp_path / ".raye-unfinished").touch()
    subprocess.run(["sh", str(REPO / "usr/libexec/raye-install-logs"), str(tmp_path)], check=True)
    assert not (tmp_path / ".raye-unfinished").exists()


# ------------------------------------------------------ the stick taken out
def stick_watch(tmp_path, setup=True):
    """raye-stick-watch with a stick, a screen and a kernel of its own."""
    blocks, tools, trigger = tmp_path / "block", tmp_path / "tools", tmp_path / "sysrq"
    (blocks / "sdb1").mkdir(parents=True)
    (tmp_path / "proc/7").mkdir(parents=True)
    (tmp_path / "proc/7/comm").write_text("kwin_wayland\n")
    (tmp_path / "proc/8").mkdir()
    (tmp_path / "proc/8/comm").write_text("calamares\n" if setup else "bash\n")
    tools.mkdir()
    (tools / "findmnt").write_text("#!/bin/sh\necho /dev/sdb1\n")
    (tools / "findmnt").chmod(0o755)
    trigger.touch()
    watch = subprocess.Popen(["bash", str(REPO / "usr/libexec/raye-stick-watch"), str(tmp_path)], env={
        "PATH": f"{tools}:/usr/bin:/bin", "RAYE_BLOCKS": str(blocks), "RAYE_SYSRQ": str(trigger),
        "RAYE_PROC": str(tmp_path / "proc"), "RAYE_HOLD": "true", "RAYE_PAGE": "true"})
    time.sleep(1.5)
    assert not (tmp_path / "stick").exists()
    # from here on nothing can be started
    (tools / "findmnt").unlink()
    (blocks / "sdb1").rmdir()
    time.sleep(2)
    assert (tmp_path / "stick").read_text() == "gone\n" and trigger.read_text() == ""
    return watch, trigger


def test_a_stick_taken_out_is_said_and_the_restart_needs_no_program(tmp_path):
    watch, trigger = stick_watch(tmp_path)
    try:
        time.sleep(11)
        assert trigger.read_text() == "", "it never restarts by itself while there is a screen"
        (tmp_path / "stick-restart").write_text("1")
        assert watch.wait(10) == 0
        assert trigger.read_text() == "b\n"
    finally:
        watch.kill()


@pytest.mark.parametrize("gone", ["7", "8"])
def test_without_a_screen_or_setup_the_text_page_says_it(tmp_path, gone):
    watch, trigger = stick_watch(tmp_path)
    try:
        assert not (tmp_path / "stick-page").exists()
        (tmp_path / f"proc/{gone}/comm").write_text("bash\n")
        time.sleep(6)
        assert (tmp_path / "stick-page").exists()
        time.sleep(5)
        assert trigger.read_text() == "", "the person has time to read"
        (tmp_path / "stick-restart").write_text("1")
        assert watch.wait(10) == 0
        assert trigger.read_text() == "b\n"
    finally:
        watch.kill()


def test_a_desktop_whose_setup_was_closed_is_left_alone(tmp_path):
    watch, trigger = stick_watch(tmp_path, setup=False)
    try:
        time.sleep(6)
        assert not (tmp_path / "stick-page").exists() and trigger.read_text() == ""
    finally:
        watch.kill()


def test_without_the_text_page_the_pc_still_restarts(tmp_path):
    watch, trigger = stick_watch(tmp_path)
    try:
        (tmp_path / "proc/7/comm").write_text("bash\n")
        assert watch.wait(65) == 0
        assert trigger.read_text() == "b\n"
    finally:
        watch.kill()


@pytest.fixture
def hold():
    path = REPO / "usr/libexec/raye-stick-hold"
    loader = importlib.machinery.SourceFileLoader("raye_stick_hold", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("raye_stick_hold", loader))
    loader.exec_module(module)
    return module


def test_blocks_that_follow_each_other_are_locked_together(hold):
    assert hold.runs({7, 1, 2, 3, 9, 8}) == [(1, 3), (7, 3)]


@pytest.mark.skipif(os.geteuid() != 0, reason="the page map is for root")
def test_what_a_program_uses_is_locked_once(hold, tmp_path):
    file = tmp_path / "program"
    file.write_bytes(b"x" * (hold.BLOCK * hold.PAGE * 4 + 5))
    with open(file, "rb") as handle, mmap.mmap(handle.fileno(), 0, prot=mmap.PROT_READ) as mapped:
        assert mapped[hold.BLOCK * hold.PAGE * 2] == ord("x")
        used = hold.used_blocks(os.getpid())[str(file)]
    assert 2 in used and 4 not in used
    holder = hold.Holder()
    assert holder.keep(str(file), used | {4}) == len(used) * hold.BLOCK * hold.PAGE + 5
    assert holder.keep(str(file), used) == 0
    assert holder.keep(str(tmp_path / "gone"), {0}) == 0


def test_the_programs_setup_needs_are_found_under_their_short_name(hold, tmp_path):
    for number, name in {"5": "kwin_wayland", "6": "raye-stick-watc", "7": "rsync"}.items():
        (tmp_path / number).mkdir()
        (tmp_path / number / "comm").write_text(name + "\n")
    assert sorted(hold.programs(str(tmp_path))) == ["5", "6"]
