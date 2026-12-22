# SPDX-License-Identifier: GPL-3.0-or-later
"""The stick's "Install" entry must end on something a person can use.

A PC sat behind the boot animation for as long as anyone waited: Setup's
window waited for ntfs-3g.probe on every Windows volume, and nothing looked
whether the window ever came. Both scripts run here for real, with every
program they call replaced on PATH.
"""
import os
import pathlib
import subprocess
import time

REPO = pathlib.Path(__file__).parent.parent
SESSION = REPO / "usr/libexec/raye-setup-session"
RUN = REPO / "usr/libexec/raye-setup-run"


def bench(tmp_path, **programs):
    """PATH with the given stubs in front; every other call is a no-op."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (tmp_path / "home").mkdir()
    (tmp_path / "run").mkdir()
    quiet = ["busctl", "xhost", "kwriteconfig6", "pkill", "calamares", "sudo", "orca"]
    stubs = {**{name: "exit 0" for name in quiet},
             "systemd-inhibit": 'while case $1 in --*) true ;; *) false ;; esac; do shift; done; exec "$@"',
             **{name.replace("_", "-") if name != "kwin_wayland" else name: body
                for name, body in programs.items()}}
    for name, body in stubs.items():
        (bin_ / name).write_text(f"#!/bin/bash\nT={tmp_path}\n{body}\n")
        (bin_ / name).chmod(0o755)
    return {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "HOME": str(tmp_path / "home"),
            "RAYE_SETUP_DIR": str(tmp_path / "run"), "RAYE_SETUP_LIMIT": "2",
            "RAYE_PLASMA": "touch " + str(tmp_path / "desktop"), "XDG_CONFIG_HOME": ""}


KILL_KWIN = 'case "$*" in *kwin_wayland*) kill -9 "$(cat $T/kwin)" ;; esac'


def session(tmp_path, kwin):
    env = bench(tmp_path, pkill=KILL_KWIN, kwin_wayland=f"echo $$ >$T/kwin\n{kwin}")
    started = time.monotonic()
    subprocess.run(["sh", str(SESSION)], env=env, timeout=25, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.monotonic() - started


def test_setup_that_never_shows_ends_on_the_desktop_with_setup_opened(tmp_path):
    took = session(tmp_path, "exec sleep 60")
    assert (tmp_path / "desktop").exists()
    assert took < 20
    started = (tmp_path / "home/.config/autostart/raye-install.desktop").read_text()
    assert "Exec=/usr/bin/raye-install" in started


def test_a_window_manager_that_dies_first_ends_on_the_desktop(tmp_path):
    session(tmp_path, "exit 1")
    assert (tmp_path / "desktop").exists()


def test_setup_that_shows_is_left_alone_however_long_it_takes(tmp_path):
    session(tmp_path, "touch $T/run/shown; sleep 5; touch $T/finished")
    assert (tmp_path / "finished").exists()
    assert not (tmp_path / "desktop").exists()


def test_setup_opens_while_a_slow_disk_is_still_being_read(tmp_path):
    env = bench(tmp_path, sudo="""case "$*" in
  *raye-preflight*) sleep 8; echo "hibernated /dev/sda3" ;;
  *calamares*) date +%s.%N >>$T/calamares; sleep 11 ;;
esac""")
    started = time.time()
    subprocess.run(["bash", str(RUN), "--desktop"], env={**env, "RAYE_SETUP_INHIBITED": "1"},
                   timeout=40, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    opened = float((tmp_path / "calamares").read_text().split()[0])
    assert opened - started < 5, "Setup waited for the disks"
    # and what the check found still reaches the page, whole
    assert (tmp_path / "run/preflight").read_text() == "hibernated /dev/sda3\nchecked\n"


def test_the_first_page_says_it_is_there():
    page = (REPO / "etc/calamares/branding/raye/pages/Language.qml").read_text()
    assert 'Requests.write("shown"' in page
