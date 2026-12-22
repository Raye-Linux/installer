# SPDX-License-Identifier: GPL-3.0-or-later
"""Where a disk is (inside the PC, a USB stick, an external disk) and what is
on it, as the disk page says it. "inside" only when that is certain."""
import json
import os
import pathlib
import struct
import sys

import pytest

FOLDER = pathlib.Path(__file__).parent.parent / "usr/lib/calamares/modules/rayedisk"
sys.path.insert(0, str(FOLDER))
import rayedisk_core as core  # noqa: E402
import rayedisk_probe as probe  # noqa: E402
import rayedisk_where as where  # noqa: E402

GIB = core.GIB
SATA = "pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0/block/sda"
NVME = "pci0000:00/0000:00:1d.0/0000:01:00.0/nvme/nvme0/nvme0n1"
USB = "pci0000:00/0000:00:14.0/usb2/2-3/2-3:1.0/host4/target4:0:0/4:0:0:0/block/sdb"
DOCK = "pci0000:00/0000:00:07.0/0000:03:00.0/0000:04:01.0/0000:05:00.0/nvme/nvme1/nvme1n1"
SD = "pci0000:00/0000:00:1c.0/0000:02:00.0/mmc_host/mmc0/mmc0:aaaa/block/mmcblk0"


@pytest.fixture
def sys_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(where, "SYS", str(tmp_path))

    def add(node, path, **files):
        real = tmp_path / "devices" / path
        real.mkdir(parents=True, exist_ok=True)
        (tmp_path / "class/block").mkdir(parents=True, exist_ok=True)
        os.symlink(real, tmp_path / "class/block" / os.path.basename(node))
        for name, text in files.items():
            target = tmp_path / "devices" / name if "/" in name else real / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text + "\n")
    return add


def lsblk(node, tran, rm=False, model="Disk", vendor=""):
    return {"path": node, "tran": tran, "rm": rm, "model": model, "vendor": vendor}


@pytest.mark.parametrize("node, path, tran, rm, expected", [
    ("/dev/sda", SATA, "sata", False, "inside"),
    ("/dev/nvme0n1", NVME, "nvme", False, "inside"),
    ("/dev/vda", "pci0000:00/0000:00:05.0/virtio2/block/vda", None, False, "inside"),
    ("/dev/sdb", USB, "usb", True, "usb-stick"),
    ("/dev/sdb", USB, "usb", False, "usb-disk"),
    # tran missing, but it hangs from a USB port
    ("/dev/sdb", USB, None, False, "usb-disk"),
    # a USB case that answers as a SATA disk
    ("/dev/sdb", USB, "sata", False, "usb-disk"),
    # an outside SATA port says removable
    ("/dev/sda", SATA, "sata", True, "unknown"),
    # nothing says how it is connected: RAID cards, iSCSI, odd bridges
    ("/dev/sda", SATA.replace("ata1/", ""), None, False, "unknown"),
    ("/dev/sda", "platform/host9/session1/block/sda", "iscsi", False, "unknown"),
])
def test_where_a_disk_is(sys_tree, node, path, tran, rm, expected):
    sys_tree(node, path)
    assert where.where_is(lsblk(node, tran, rm)) == expected


def test_a_disk_the_kernel_does_not_show_is_never_called_inside(sys_tree):
    assert where.where_is(lsblk("/dev/sdq", "sata")) == "unknown"
    assert where.where_is(lsblk("/dev/sdq", "usb", True)) == "usb-stick"


def test_a_fast_disk_in_a_thunderbolt_case_is_not_called_inside(sys_tree, tmp_path):
    sys_tree("/dev/nvme1n1", DOCK)
    assert where.where_is(lsblk("/dev/nvme1n1", "nvme")) == "inside"
    (tmp_path / "bus/thunderbolt/devices/0-1").mkdir(parents=True)
    assert where.where_is(lsblk("/dev/nvme1n1", "nvme")) == "unknown"
    # the PC's own disk stays inside with a dock connected
    sys_tree("/dev/nvme0n1", NVME)
    assert where.where_is(lsblk("/dev/nvme0n1", "nvme")) == "inside"


def test_a_port_the_firmware_calls_removable_is_not_inside(sys_tree):
    sys_tree("/dev/nvme1n1", DOCK, **{"pci0000:00/0000:00:07.0/0000:03:00.0/removable": "removable"})
    assert where.where_is(lsblk("/dev/nvme1n1", "nvme")) == "unknown"


@pytest.mark.parametrize("kind, rm, expected", [("SD", False, "card"), ("MMC", False, "inside"), ("", False, "unknown")])
def test_an_sd_card_is_not_the_memory_soldered_in(sys_tree, kind, rm, expected):
    sys_tree("/dev/mmcblk0", SD, **{SD.split("/block/")[0] + "/type": kind})
    assert where.where_is(lsblk("/dev/mmcblk0", "mmc", rm)) == expected


@pytest.mark.parametrize("model, vendor", [("SD/MMC", "Generic-"), ("Card Reader", "Realtek"), ("STORAGE DEVICE", "MassStorageClass")])
def test_a_card_in_a_usb_reader_is_a_card(sys_tree, model, vendor):
    sys_tree("/dev/sdb", USB)
    assert where.where_is(lsblk("/dev/sdb", "usb", True, model, vendor)) == ("card" if model != "STORAGE DEVICE" else "usb-stick")


@pytest.mark.parametrize("vendor, model, name", [
    ("Kingston", "DataTraveler 3.0", "Kingston DataTraveler 3.0"), ("ATA     ", "Samsung SSD 980", "Samsung SSD 980"),
    ("Samsung", "Samsung Flash Drive", "Samsung Flash Drive"), (None, "WD_BLACK_SN770", "WD BLACK SN770"), ("", None, "")])
def test_a_disk_is_named_with_its_brand(vendor, model, name):
    assert where.name_of({"vendor": vendor, "model": model}) == name


def test_the_serial_number_comes_from_the_hardware_line():
    assert where.serial_of("ID_SERIAL=Samsung_S5GX1234;ID_SERIAL_SHORT=S5GX1234;size=1") == "S5GX1234"
    assert where.serial_of("ID_SERIAL=x;ID_SERIAL_SHORT=;size=1") == ""
    assert where.serial_of("") == ""


def hive(build):
    data = build.encode("utf-16-le") + b"\0\0"
    raw = bytearray(4096 + 256)
    raw[0:4] = b"regf"
    raw[4096 + 128 + 4:4096 + 128 + 4 + len(data)] = data
    name = b"CurrentBuildNumber"
    raw[4096 + 32:4096 + 32 + 20 + len(name)] = struct.pack("<2sHIIIHH", b"vk", len(name), len(data), 128, 1, 1, 0) + name
    return bytes(raw)


@pytest.mark.parametrize("raw, name", [(hive("26100"), "Windows 11"), (hive("19045"), "Windows 10"),
                                       (hive("7601"), "Windows"), (hive("abc"), "Windows"), (b"regf", "Windows"), (None, "Windows")])
def test_which_windows_it_is(tmp_path, raw, name):
    if raw is not None:
        folder = tmp_path / "Windows/System32/config"
        folder.mkdir(parents=True)
        (folder / "SOFTWARE").write_bytes(raw)
    assert where.windows_name(str(tmp_path)) == name


def machine(devices, monkeypatch):
    """raye-disks' answer for a made-up lsblk tree, nothing read from this PC."""
    def run(argv, *_rest, **_more):
        if argv[0] == "lsblk":
            return 0, json.dumps({"blockdevices": devices})
        if argv[0] == "udevadm":
            return 0, "ID_SERIAL_SHORT=AB" + argv[-1][-3:] + "\n"
        if argv[0] == "blockdev":
            return 0, "1000\n"
        if argv[:2] == ["sfdisk", "--json"]:
            parts = [c for d in devices if d["path"] == argv[-1] for c in d.get("children", []) if c["type"] == "part"]
            return (0, json.dumps({"partitiontable": {"label": "dos", "partitions": [
                {"node": c["path"], "start": 2048, "size": c["size"] // 512, "type": "7"} for c in parts]}})) if parts else (1, "")
        if argv[0] == "wipefs":
            return 0, ""
        return 1, ""
    _firmware, disks = probe.read_machine(run, look=False)
    return {d["node"]: d for d in disks}


def device(node, size=64, tran="usb", rm=True, **more):
    return {"path": node, "type": "disk", "size": size * GIB, "model": "Stick", "vendor": "Any", "rm": rm, "tran": tran,
            "fstype": None, "mountpoints": [None], "log-sec": 512, "ro": False, **more}


def test_a_second_stick_is_told_from_the_one_raye_started_from(sys_tree, monkeypatch):
    start = device("/dev/sdb", fstype="iso9660", mountpoints=["/cdrom"])
    found = machine([device("/dev/sda", 500, "sata", False), start, device("/dev/sdc")], monkeypatch)
    assert (found["/dev/sdb"]["live"], found["/dev/sdc"]["live"]) == (True, False)
    assert found["/dev/sdc"]["where"] == "usb-stick" and found["/dev/sdc"]["serial"] == "ABsdc"
    assert found["/dev/sdc"]["name"] == "Any Stick"


VENTOY = [{"path": "/dev/sdb1", "type": "part", "size": 60 * GIB, "fstype": "exfat", "label": "Ventoy", "mountpoints": [None]},
          {"path": "/dev/sdb2", "type": "part", "size": 32 << 20, "fstype": "vfat", "label": "VTOYEFI", "mountpoints": [None]}]


def test_a_ventoy_stick_raye_started_from_is_known(sys_tree, monkeypatch):
    mapped = {"path": "/dev/mapper/ventoy", "type": "dm", "size": 3 * GIB, "fstype": "iso9660", "mountpoints": ["/cdrom"]}
    found = machine([device("/dev/sdb", children=VENTOY + [mapped]), device("/dev/sdc")], monkeypatch)
    assert (found["/dev/sdb"]["live"], found["/dev/sdc"]["live"]) == (True, False)


def test_a_ventoy_stick_is_the_start_stick_when_the_image_runs_from_memory(sys_tree, monkeypatch):
    found = machine([device("/dev/sdb", children=VENTOY), device("/dev/sdc")], monkeypatch)
    assert (found["/dev/sdb"]["live"], found["/dev/sdc"]["live"]) == (True, False)


def test_a_ventoy_stick_beside_the_start_stick_is_an_ordinary_one(sys_tree, monkeypatch):
    start = device("/dev/sdc", mountpoints=["/cdrom"])
    found = machine([device("/dev/sdb", children=VENTOY), start], monkeypatch)
    assert (found["/dev/sdb"]["live"], found["/dev/sdc"]["live"]) == (False, True)


def test_how_much_is_used_is_read_where_it_can_be(tmp_path):
    import contextlib

    @contextlib.contextmanager
    def opener(part):
        yield str(tmp_path) if part["node"] != "/dev/sda2" else None
    part = {"mounted": False, "findings": [], "type": core.MS_BASIC_TYPE, "fstype": "exfat"}
    disk = {"parts": [{**part, "node": "/dev/sda1"}, {**part, "node": "/dev/sda2"},
                      {**part, "node": "/dev/sda3", "findings": ["hibernated"]},
                      {**part, "node": "/dev/sda4", "type": core.ESP_TYPE, "fstype": "vfat"}]}
    probe.find_what_is_used([disk], opener=opener)
    assert disk["parts"][0]["used"] > 0
    assert all("used" not in p for p in disk["parts"][1:])


def test_a_stick_the_desktop_opened_still_says_how_full_it_is(sys_tree, monkeypatch, tmp_path):
    stick = {"path": "/dev/sdc1", "type": "part", "size": 40 * GIB, "fstype": "exfat", "label": "", "mountpoints": [str(tmp_path)]}
    disk = machine([device("/dev/sdc", children=[stick])], monkeypatch)["/dev/sdc"]

    def opener(_part):
        raise AssertionError("it is open already")
    probe.find_what_is_used([disk], opener=opener)
    assert disk["parts"][0]["mounted"] and disk["parts"][0]["used"] > 0
