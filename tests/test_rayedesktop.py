# SPDX-License-Identifier: GPL-3.0-or-later
"""The desktop picked on Setup's "Choose your desktop" page: KDE Plasma
leaves the new system as the image made it, Hyprland is added to it and
becomes the account's session, with KDE Plasma still there."""
import configparser
import gzip
import importlib.util
import os
import pathlib
import re
import sys
import types

import pytest

MODULE = pathlib.Path(__file__).parent.parent / "usr/lib/calamares/modules/rayedesktop/main.py"
SESSION = "/usr/share/wayland-sessions/raye-hyprland.desktop"
POOL_ENTRY = (
    "Package: raye-hyprland\nVersion: 1.0~beta1\nArchitecture: all\n"
    "Filename: ./raye-hyprland_1.0~beta1_all.deb\n\n"
    "Package: hyprland\nVersion: 0.53.3+ds-4\nArchitecture: amd64\n"
    "Filename: ./hyprland_0.53.3+ds-4_amd64.deb\n\n")


class FakeStorage(dict):
    def value(self, key):
        return self.get(key)


@pytest.fixture
def rd(monkeypatch, tmp_path):
    fake = types.ModuleType("libcalamares")
    fake.utils = types.SimpleNamespace(debug=lambda *a: None, warning=lambda *a: None,
                                       target_env_call=None)
    fake.globalstorage = FakeStorage()
    fake.job = types.SimpleNamespace(configuration={})
    monkeypatch.setitem(sys.modules, "libcalamares", fake)
    spec = importlib.util.spec_from_file_location("rayedesktop", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "ANSWERS", str(tmp_path / "answers"))
    monkeypatch.setattr(module, "RESULT", str(tmp_path / "root-only/desktop-result"))
    (tmp_path / "answers").mkdir()
    (tmp_path / "root-only").mkdir()
    return module


@pytest.fixture
def chowns(rd, monkeypatch):
    seen = {}
    monkeypatch.setattr(rd.os, "chown", lambda path, uid, gid: seen.__setitem__(str(path), (uid, gid)))
    return seen


def answer(tmp_path, text):
    (tmp_path / "answers/answer-desktop").write_text(text)


def make_root(tmp_path):
    root = tmp_path / "target"
    (root / "etc").mkdir(parents=True)
    (root / "etc/passwd").write_text(
        "root:x:0:0:root:/root:/bin/bash\n"
        "sddm:x:118:124:Simple Desktop Display Manager:/var/lib/sddm:/bin/false\n"
        "ana:x:1000:1000:Ana,,,:/home/ana:/bin/bash\n")
    (root / "var/lib/sddm").mkdir(parents=True)
    (root / "usr/share/wayland-sessions").mkdir(parents=True)
    (root / "usr/share/wayland-sessions/plasma.desktop").write_text("[Desktop Entry]\nName=Plasma\n")
    return root


def make_pool(tmp_path, entries=POOL_ENTRY, gz=False):
    pool = tmp_path / "cdrom/raye/desktops"
    pool.mkdir(parents=True)
    if gz:
        with gzip.open(pool / "Packages.gz", "wt") as f:
            f.write(entries)
    else:
        (pool / "Packages").write_text(entries)
    return pool


class Target:
    """target_env_call: records each command, and "installs" the package
    when apt-get install is asked for it."""

    def __init__(self, root, codes=None, lands=True):
        self.root = root
        self.calls = []
        self.codes = codes or {}
        self.lands = lands
        self.sources = []

    def __call__(self, cmd, stdin=None, timeout=0):
        self.calls.append(list(cmd))
        for a in cmd:
            if a.startswith("Dir::Etc::SourceList="):
                inside = a.split("=", 1)[1]
                self.sources.append((self.root / inside.lstrip("/")).read_text())
        verb = "download" if "--download-only" in cmd else "install" if "install" in cmd else "update" if "update" in cmd else "other"
        code = self.codes.get(verb, 0)
        if verb == "install" and code == 0 and self.lands:
            # each desktop package brings the session of its own name
            name = "gnome" if cmd[-1] == "raye-gnome" else cmd[-1]
            session = f"/usr/share/wayland-sessions/{name}.desktop"
            (self.root / session.lstrip("/")).write_text("[Desktop Entry]\nName=Desktop\n")
        return code


def ini(path):
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    parser.optionxform = str
    parser.read(path)
    return parser


def run(rd, root, target, username="ana", pool=None):
    rd.libcalamares.globalstorage.update(rootMountPoint=str(root), username=username)
    rd.libcalamares.utils.target_env_call = target
    if pool is not None:
        rd.libcalamares.job.configuration["pool"] = str(pool)
    return rd.run()


# --- what the page left ------------------------------------------------------

def test_no_answer_means_plasma(rd):
    assert rd.read_choice() == "plasma"


def test_hyprland_answer(rd, tmp_path):
    answer(tmp_path, "hyprland\n")
    assert rd.read_choice() == "hyprland"


@pytest.mark.parametrize("text", ["Hyprland", "GNOME", "raye-gnome", "hyprland; rm -rf /", "", "plasma"])
def test_anything_else_is_plasma(rd, tmp_path, text):
    answer(tmp_path, text)
    assert rd.read_choice() == "plasma"


def test_job_name_in_both_languages(rd, tmp_path, monkeypatch):
    answer(tmp_path, "hyprland")
    monkeypatch.setattr(rd, "read_lang", lambda: "fr")
    assert rd.pretty_name() == "Ajout de Hyprland"
    monkeypatch.setattr(rd, "read_lang", lambda: "en")
    assert rd.pretty_name() == "Adding Hyprland"


def test_job_name_never_moves_the_progress_line(rd, tmp_path, monkeypatch):
    # the progress line picks its stage from words of the job's name
    # (installStageRules in strings.js): this job sits in the download
    # stage and its name must match none of them
    strings = (MODULE.parents[5] / "etc/calamares/branding/raye/strings.js").read_text()
    rules = strings.split("var installStageRules", 1)[1].split("\n]\n", 1)[0]
    words = [w for block in re.findall(r"words: \[(.*?)\]", rules, re.S)
             for w in re.findall(r'"([^"]+)"', block)]
    assert len(words) > 20
    for choice in ("plasma", "hyprland", "plasma-standard", "gnome"):
        answer(tmp_path, choice)
        for lang in ("en", "fr"):
            monkeypatch.setattr(rd, "read_lang", lambda lang=lang: lang)
            name = rd.pretty_name().lower()
            assert not [w for w in words if w in name], name


# --- the pool on the stick ---------------------------------------------------

def test_pool_offers_the_package(rd, tmp_path):
    assert rd.pool_offers(str(make_pool(tmp_path)), "raye-hyprland")


def test_pool_index_may_be_compressed(rd, tmp_path):
    assert rd.pool_offers(str(make_pool(tmp_path, gz=True)), "raye-hyprland")


def test_pool_without_the_package(rd, tmp_path):
    pool = make_pool(tmp_path, entries="Package: raye-hyprland-extras\nVersion: 1\n\n")
    assert not rd.pool_offers(str(pool), "raye-hyprland")


def test_no_pool(rd, tmp_path):
    assert not rd.pool_offers(str(tmp_path / "nothing"), "raye-hyprland")


def test_standard_plasma_answer(rd, tmp_path):
    answer(tmp_path, "plasma-standard\n")
    assert rd.read_choice() == "plasma-standard"


def test_standard_plasma_is_added_and_becomes_the_session(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    answer(tmp_path, "plasma-standard")
    target = Target(root)
    pool = make_pool(tmp_path, entries=POOL_ENTRY + "Package: raye-plasma-standard\nVersion: 1\n\n")
    run(rd, root, target, pool=pool)
    assert target.calls[-1][-1] == "raye-plasma-standard"
    assert ini(root / "var/lib/sddm/state.conf")["Last"]["Session"] == \
        "/usr/share/wayland-sessions/raye-plasma-standard.desktop"
    assert not os.path.exists(rd.RESULT)


# --- KDE Plasma: nothing happens ----------------------------------------------

def test_plasma_touches_nothing(rd, tmp_path):
    root = make_root(tmp_path)
    before = sorted(str(p) for p in root.rglob("*"))
    target = Target(root)
    run(rd, root, target, pool=make_pool(tmp_path))
    assert target.calls == []
    assert sorted(str(p) for p in root.rglob("*")) == before
    assert not os.path.exists(rd.RESULT)


# --- Hyprland -------------------------------------------------------------------

def test_hyprland_installs_from_the_stick_and_never_goes_online(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    pool = make_pool(tmp_path)
    answer(tmp_path, "hyprland")
    target = Target(root)
    run(rd, root, target, pool=pool)
    assert len(target.calls) == 2
    update, install = target.calls
    assert "update" in update and "install" in install
    assert install[-1] == "raye-hyprland"
    for cmd in target.calls:
        sources = [a for a in cmd if a.startswith("Dir::Etc::SourceList=")]
        parts = [a for a in cmd if a.startswith("Dir::Etc::SourceParts=")]
        lists = [a for a in cmd if a.startswith("Dir::State::Lists=")]
        assert sources and parts and lists, cmd
    # the only source apt knows of is the pool, as the new system sees it
    assert not (root / "var/tmp/raye-desktop").exists(), "the temporary apt files were left behind"
    assert target.sources == [f"deb [trusted=yes] file:{pool} ./\n"] * 2


def test_hyprland_from_the_network_without_a_pool(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")
    target = Target(root)
    run(rd, root, target, pool=tmp_path / "no-pool")
    update, download, install = target.calls
    assert update[-1] == "update" and not [a for a in update if a.startswith("Dir::")]
    assert "--download-only" in download and "--no-download" in install
    for cmd in (download, install):
        assert "install" in cmd and cmd[-1] == "raye-hyprland" and "--no-remove" in cmd
        assert not [a for a in cmd if a.startswith("Dir::")], "the network install must use the system's sources"


def test_hyprland_becomes_the_session_of_the_new_account(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    state = root / "var/lib/sddm/state.conf"
    last = ini(state)["Last"]
    # SDDM 0.21 compares the absolute path of the session file
    assert last["Session"] == SESSION
    assert last["User"] == "ana"
    # given to sddm before it takes the file's name: the greeter reads it
    assert [owner for path, owner in chowns.items()
            if os.path.dirname(path) == str(state.parent)] == [(118, 124)]
    # KDE Plasma is still there to pick on the sign-in screen
    assert (root / "usr/share/wayland-sessions/plasma.desktop").is_file()


def test_sddm_state_keeps_what_was_in_it(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    (root / "var/lib/sddm/state.conf").write_text("[Last]\nUser=old\nSession=/x.desktop\n\n[Other]\nKey=1\n")
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    parsed = ini(root / "var/lib/sddm/state.conf")
    assert parsed["Last"]["Session"] == SESSION
    assert parsed["Last"]["User"] == "ana"
    assert parsed["Other"]["Key"] == "1"


def test_accounts_service_knows_the_session_and_keeps_the_hint(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    users = root / "var/lib/AccountsService/users"
    users.mkdir(parents=True)
    (users / "ana").write_text("[User]\nPasswordHint=cat\n")
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    user = ini(users / "ana")["User"]
    assert user["Session"] == "raye-hyprland"
    assert user["SessionType"] == "wayland"
    assert user["PasswordHint"] == "cat"
    assert (users / "ana").stat().st_mode & 0o777 == 0o600


def test_autologin_session_follows_when_the_file_names_one(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    (root / "etc/sddm.conf").write_text("[Autologin]\nSession=plasma\n")
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    assert ini(root / "etc/sddm.conf")["Autologin"]["Session"] == "raye-hyprland.desktop"


def test_no_sddm_conf_is_made_up(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    assert not (root / "etc/sddm.conf").exists()


@pytest.mark.parametrize("codes", [{"install": 100}, {"update": 100}])
def test_a_failed_install_keeps_kde_and_says_so(rd, tmp_path, chowns, codes):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")
    target = Target(root, codes=codes)
    run(rd, root, target, pool=make_pool(tmp_path))
    assert not (root / "var/lib/sddm/state.conf").exists()
    assert not (root / "var/lib/AccountsService").exists()
    assert pathlib.Path(rd.RESULT).read_text().strip() == "plasma-fallback hyprland"
    if "update" in codes:
        assert len(target.calls) == 1, "installed after the pool could not be read"
    else:
        assert target.calls[-2][-3:] == ["dpkg", "--configure", "-a"], "left halfway"
        assert target.calls[-1][-2:] == ["--fix-broken", "install"], "left halfway"
        # from the stick as well, not from the network
        assert any(a.startswith("Dir::Etc::SourceList=") for a in target.calls[-1])


def test_a_broken_target_never_stops_the_install(rd, tmp_path, chowns, monkeypatch):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")

    def no_room(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(rd.os, "makedirs", no_room)
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    assert pathlib.Path(rd.RESULT).read_text().strip() == "plasma-fallback hyprland"


def test_an_install_that_brings_no_session_keeps_kde(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root, lands=False), pool=make_pool(tmp_path))
    assert not (root / "var/lib/sddm/state.conf").exists()
    assert pathlib.Path(rd.RESULT).read_text().strip() == "plasma-fallback hyprland"


def test_a_link_in_place_of_the_state_file_is_refused(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    victim = tmp_path / "victim"
    victim.write_text("keep me\n")
    os.symlink(victim, root / "var/lib/sddm/state.conf")
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    assert victim.read_text() == "keep me\n"


@pytest.mark.parametrize("name", ["", "Ana", "../etc", "root/x"])
def test_odd_account_names_write_nothing_for_the_account(rd, tmp_path, chowns, name):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), username=name, pool=make_pool(tmp_path))
    assert not (root / "var/lib/AccountsService").exists()
    assert not (root / "var/lib/sddm/state.conf").exists()


def test_no_sddm_account_leaves_the_state_alone(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    (root / "etc/passwd").write_text("root:x:0:0:root:/root:/bin/bash\nana:x:1000:1000::/home/ana:/bin/bash\n")
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    assert not (root / "var/lib/sddm/state.conf").exists()
    # the account still gets its session where AccountsService keeps it
    assert ini(root / "var/lib/AccountsService/users/ana")["User"]["Session"] == "raye-hyprland"


def test_no_root_mount_point_does_nothing(rd, tmp_path):
    answer(tmp_path, "hyprland")
    target = Target(tmp_path)
    rd.libcalamares.utils.target_env_call = target
    assert rd.run() is None
    assert target.calls == []


# --- GNOME ------------------------------------------------------------------------

LINK = "etc/systemd/system/display-manager.service"


def gnome_root(tmp_path, link=None):
    root = make_root(tmp_path)
    (root / "usr/bin").mkdir(parents=True)
    (root / "usr/bin/sddm").write_text("")
    (root / LINK).parent.mkdir(parents=True)
    if link:
        os.symlink(link, root / LINK)
    answer(tmp_path, "gnome")
    return root


def test_gnome_is_added_and_becomes_the_session(rd, tmp_path, chowns):
    root = gnome_root(tmp_path, "/usr/lib/systemd/system/sddm.service")
    (root / "etc/sddm.conf").write_text("[Autologin]\nSession=plasma\n")
    target = Target(root)
    run(rd, root, target, pool=tmp_path / "no-pool")
    assert [cmd[-1] for cmd in target.calls] == ["update", "raye-gnome", "raye-gnome"]
    assert all("--install-recommends" in cmd and "--no-remove" in cmd for cmd in target.calls[1:])
    assert ini(root / "var/lib/sddm/state.conf")["Last"]["Session"] == "/usr/share/wayland-sessions/gnome.desktop"
    assert ini(root / "var/lib/AccountsService/users/ana")["User"]["Session"] == "gnome"
    assert ini(root / "etc/sddm.conf")["Autologin"]["Session"] == "gnome.desktop"
    assert not os.path.exists(rd.RESULT)
    assert (root / "usr/share/wayland-sessions/plasma.desktop").is_file()


def test_one_list_that_cannot_be_read_does_not_stop_gnome(rd, tmp_path, chowns):
    root = gnome_root(tmp_path)
    target = Target(root, codes={"update": 100})
    run(rd, root, target, pool=tmp_path / "no-pool")
    assert not os.path.exists(rd.RESULT)
    assert (root / "usr/share/wayland-sessions/gnome.desktop").is_file()


def test_the_signin_screen_remembers_gnome_for_the_account(rd, tmp_path, chowns):
    root = gnome_root(tmp_path)
    run(rd, root, Target(root), pool=tmp_path / "no-pool")
    folder = root / "var/lib/sddm/.config"
    assert ini(folder / "raye-signin.conf")["sessions"]["ana"] == "gnome.desktop"
    # SDDM's own account reads and writes both
    assert chowns[str(folder)] == (118, 124)
    assert [o for p, o in chowns.items() if os.path.dirname(p) == str(folder)] == [(118, 124)]


def test_the_other_desktops_leave_the_signin_memory_alone(rd, tmp_path, chowns):
    root = make_root(tmp_path)
    answer(tmp_path, "hyprland")
    run(rd, root, Target(root), pool=make_pool(tmp_path))
    assert not (root / "var/lib/sddm/.config").exists()


def test_a_signin_memory_folder_that_is_a_link_is_refused(rd, tmp_path, chowns):
    root = gnome_root(tmp_path)
    (tmp_path / "elsewhere").mkdir()
    os.symlink(tmp_path / "elsewhere", root / "var/lib/sddm/.config")
    run(rd, root, Target(root), pool=tmp_path / "no-pool")
    assert not list((tmp_path / "elsewhere").iterdir())


def test_a_cut_download_installs_nothing_and_says_gnome(rd, tmp_path, chowns):
    root = gnome_root(tmp_path, "/usr/lib/systemd/system/sddm.service")
    target = Target(root, codes={"download": 100})
    run(rd, root, target, pool=tmp_path / "no-pool")
    assert [cmd[-1] for cmd in target.calls] == ["update", "raye-gnome"]
    assert pathlib.Path(rd.RESULT).read_text().strip() == "plasma-fallback gnome"
    assert not (root / "var/lib/sddm/state.conf").exists()
    assert not (root / "var/lib/sddm/.config").exists()


@pytest.mark.parametrize("link", [None, "/usr/lib/systemd/system/gdm3.service", "/usr/lib/systemd/system/gdm.service"])
@pytest.mark.parametrize("codes", [{}, {"install": 100}])
def test_sddm_stays_the_signin_screen(rd, tmp_path, chowns, link, codes):
    root = gnome_root(tmp_path, link)
    run(rd, root, Target(root, codes=codes), pool=tmp_path / "no-pool")
    assert os.readlink(root / LINK) == "/usr/lib/systemd/system/sddm.service"
    assert (root / "etc/X11/default-display-manager").read_text() == "/usr/bin/sddm\n"
