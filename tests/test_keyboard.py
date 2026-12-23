# SPDX-License-Identifier: GPL-3.0-or-later
"""The on-screen keyboard of Setup: the gate that decides whether the
accessibility menu offers one at all.

What KWin really does, read in kwin 6.3.6 (apt-get source kwin, 2026-11-06):

  main_wayland.cpp:174-176  [Wayland] InputMethod of kwinrc is a PATH to a
                            .desktop file; KWin opens it with KDesktopFile
                            and runs its Exec. No file, or no Exec, leaves
                            the command empty and isAvailable() false --
                            nothing ever starts.
  inputmethod.cpp:91        [Wayland] VirtualKeyboardEnabled, default TRUE.
                            setActive(true) returns at once while it is
                            false, so the kwinrc value has to be written
                            out, and the session turns `enabled` on over
                            D-Bus before `active`.
  inputmethod.cpp:188       shouldShowOnActive() is touch or tablet only:
                            on a machine with a mouse the panel never shows
                            by itself, which is why Setup drives it.

⚠️ And the plan's claim that KWin's keyboard cannot serve Xwayland -- which
Calamares is, raye-setup-run sets QT_QPA_PLATFORM=xcb -- does not hold for
6.3.6. inputmethod.cpp carries an explicit fallback for "the application
has no way of communicating with the input method": commitString (l.569)
and keysymReceived (l.539) both end at seat()->notifyKeyboardKey(), real
key events through the Wayland seat, which Xwayland receives and hands to
its X11 clients. Window::setVirtualKeyboardGeometry (window.cpp:3061, the
base class, so X11 windows too) moves the window up so the panel does not
cover the field.

Since then (kwin 6.6.7, inputmethod.cpp forwardKeySym): a character the
keyboard layout does not have is sent through a keymap made for it, so none
is lost. The panel still shows for touch and pen only unless
KWIN_IM_SHOW_ALWAYS=1, and a window that reports no text field has to ask
with forceActivate.

Nothing ships one today: iso/packages/raye-base names keyboard-configuration
and console-setup and no on-screen keyboard, plasma-keyboard is not in
Debian, and it is owned in the theme
repository. So the flag must read 0 and the menu must hide the row.
"""
import pathlib
import re
import subprocess

REPO = pathlib.Path(__file__).parent.parent
RUN = REPO / "usr/libexec/raye-setup-run"
RUN_TEXT = RUN.read_text()
# without the comments: they are free to name what the script must not do
RUN_CODE = re.sub(r"^\s*#.*$", "", RUN_TEXT, flags=re.M)
KWINRC = (REPO / "usr/share/raye/setup/kwinrc").read_text()
NAVIGATION = (REPO / "etc/calamares/branding/raye/calamares-navigation.qml").read_text()


def shell_function(name):
    """One function of raye-setup-run, by name, up to the } in column 1.

    ⚠️ Not with sed: a range from the opening line to the next } in column
    1 runs past a one-line function and swallows the next one. Pulled line
    by line instead, and the caller gets a syntax error if the shape ever
    changes.
    """
    lines = RUN_TEXT.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith(f"{name}() {{"))
    end = next(i for i in range(start + 1, len(lines)) if lines[i] == "}")
    return "\n".join(lines[start:end + 1]) + "\n"


def ask(tmp_path, input_method=None, desktop=None):
    """Run the real gate of raye-setup-run against a fake HOME: `1` when it
    would offer the keyboard, `0` when it would not."""
    home = tmp_path / "home"
    (home / ".config").mkdir(parents=True, exist_ok=True)
    body = "[Wayland]\n"
    if input_method is not None:
        body += f"InputMethod[$e]={input_method}\n"
    body += "VirtualKeyboardEnabled=false\n"
    (home / ".config/kwinrc").write_text(body)
    if desktop is not None:
        path = tmp_path / "keyboard.desktop"
        path.write_text(desktop)
    script = (shell_function("osk_desktop") + shell_function("osk_available")
              + 'osk_available && echo 1 || echo 0\n')
    done = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                          env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": str(home)})
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


WORKING = "[Desktop Entry]\nName=Keyboard\nExec=plasma-keyboard\n"


def test_no_kwinrc_at_all_offers_nothing(tmp_path):
    (tmp_path / "home/.config").mkdir(parents=True)
    script = (shell_function("osk_desktop") + shell_function("osk_available")
              + 'osk_available && echo 1 || echo 0\n')
    done = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                          env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                               "HOME": str(tmp_path / "home")})
    assert done.stdout.strip() == "0", done.stderr


def test_a_kwinrc_naming_no_input_method_offers_nothing(tmp_path):
    assert ask(tmp_path) == "0"


def test_a_desktop_file_that_is_not_there_offers_nothing(tmp_path):
    """🚨 This is the case the old gate got wrong. It tested
    `-x /usr/bin/plasma-keyboard`, a path KWin never reads: a keyboard
    whose binary is installed and whose desktop file is not would have put
    a row in the accessibility menu that does nothing when pressed.
    """
    assert ask(tmp_path, input_method=str(tmp_path / "keyboard.desktop")) == "0"


def test_a_desktop_file_with_no_exec_offers_nothing(tmp_path):
    """KWin's command would be the empty string, and nothing starts."""
    assert ask(tmp_path, input_method=str(tmp_path / "keyboard.desktop"),
               desktop="[Desktop Entry]\nName=Keyboard\n") == "0"


def test_the_keyboard_kwin_can_start_is_offered(tmp_path):
    assert ask(tmp_path, input_method=str(tmp_path / "keyboard.desktop"),
               desktop=WORKING) == "1"


def test_the_gate_asks_about_no_other_path():
    assert "/usr/bin/plasma-keyboard" not in RUN_CODE, (
        "a second path for the same thing: KWin reads the desktop file of "
        "kwinrc and nothing else"
    )


def test_the_panel_never_comes_up_uninvited():
    """VirtualKeyboardEnabled defaults to TRUE in KWin, so leaving the key
    out is not the same as writing false."""
    assert re.search(r"^VirtualKeyboardEnabled=false$", KWINRC, re.M)
    assert re.search(r"^InputMethod\[\$e\]=/\S+\.desktop$", KWINRC, re.M)


def press(tmp_path, word, visible_after, looks=0):
    """Run the real osk function against a busctl that says the panel is
    visible once forceActivate was called often enough, and `looks` looks
    after that: the calls made."""
    calls, stub = tmp_path / "calls", tmp_path / "busctl"
    calls.write_text("")
    stub.write_text(f"""#!/bin/bash
printf '%s\\n' "$*" >> {calls}
case "$*" in *" visible") [ "$(grep -c forceActivate {calls})" -ge {visible_after} ] &&
    [ "$(grep -c visible {calls})" -gt {looks} ] && echo "b true" || echo "b false" ;; esac
""")
    stub.chmod(0o755)
    subprocess.run(["bash", "-c", f"PATH={tmp_path}:$PATH; sleep() {{ :; }}\n" + shell_function("osk") + f"osk {word}"],
                   check=True, timeout=20)
    return [c.split("VirtualKeyboard ", 1)[1].replace("org.kde.kwin.VirtualKeyboard ", "")
            for c in calls.read_text().splitlines()]


def test_turning_it_on_only_starts_its_program(tmp_path):
    """It covers the buttons of Setup: it comes with a text field."""
    assert press(tmp_path, "on", 1) == ["enabled b true"]


def test_a_text_field_asks_until_the_keyboard_is_there(tmp_path):
    """setActive(true) returns at once while m_enabled is false, and the
    keyboard's program needs a moment to start: one early call shows nothing."""
    made = press(tmp_path, "show", 3)
    assert made[0] == "enabled b true"
    assert made.count("forceActivate") == 3, made


def test_a_keyboard_that_is_there_is_left_alone(tmp_path):
    """KWin puts it away when it is asked for a second time."""
    assert press(tmp_path, "show", 0).count("forceActivate") == 0


def test_a_keyboard_on_its_way_is_not_asked_for_again(tmp_path):
    """On a slow PC the panel takes a second: the next call would hide it."""
    assert press(tmp_path, "show", 1, looks=8).count("forceActivate") == 1


def test_a_keyboard_that_never_comes_does_not_hold_setup(tmp_path):
    assert press(tmp_path, "show", 999).count("forceActivate") == 4


def test_leaving_the_field_puts_it_away_and_keeps_it_ready(tmp_path):
    assert press(tmp_path, "hide", 0) == ["active b false"]


def test_turning_it_off_puts_it_away(tmp_path):
    assert press(tmp_path, "off", 0) == ["active b false", "enabled b false"]


def test_the_bar_of_every_page_watches_the_text_fields():
    """KeyboardRoom's own work is tested in app/setup-bridge."""
    assert re.search(r"KeyboardRoom \{\s+active: bar\.keyboardOn", NAVIGATION)
    assert 'wanted ? "osk show" : "osk hide"' in NAVIGATION


def test_a_mouse_is_enough_to_see_it():
    """KWin shows the panel for touch and pen only, unless this is set."""
    session = (REPO / "usr/libexec/raye-setup-session").read_text()
    assert session.index("export KWIN_IM_SHOW_ALWAYS=1") < session.index("    kwin_wayland --xwayland")
    assert "unset KWIN_COMPOSE KWIN_IM_SHOW_ALWAYS" in session


def test_the_menu_hides_the_row_until_the_flag_says_otherwise():
    """Async: Requests.flags answers later, so the default decides what is
    on screen first. False is the only safe default."""
    assert re.search(r"^\s*property bool hasKeyboard: false$", NAVIGATION, re.M)
    row = re.search(r"ListRow \{(?:(?!ListRow).)*?onScreenKeyboard.*?\n(\s*)\}",
                    NAVIGATION, re.S)
    assert row, "the on-screen keyboard row is gone"
    assert "visible: bar.hasKeyboard" in row.group(0), row.group(0)


# ---- what the pages are told about keyboard and screen reader

def flags(tmp_path, devices="", access=None, talking=False, network=None):
    """The flags raye-setup-run writes, from its own block."""
    for name, body in {"pgrep": f"exit {0 if talking else 1}", "sudo": "exit 1"}.items():
        fake = tmp_path / name
        fake.write_text(f"#!/bin/sh\n{body}\n")
        fake.chmod(0o755)
    (tmp_path / "devices").write_text(devices)
    if access is not None:
        (tmp_path / "choices").write_text(f"name=pc\naccess={access}\n")
    if network is not None:
        (tmp_path / "choices").write_text(f"name=pc\nnetwork={network}\n")
    block = "{\n    echo \"osk=" + RUN_TEXT.split("{\n    echo \"osk=", 1)[1].split('} > "$dir/flags"', 1)[0] + "}"
    stubs = "osk_available() { false; }; hyprland_offline() { false; }; flag_on() { false; }; desktop=0; dir=$1\n"
    out = subprocess.run(["bash", "-uc", stubs + block, "x", str(tmp_path)], capture_output=True, text=True,
                         env={"PATH": f"{tmp_path}:/usr/bin:/bin", "RAYE_INPUT_DEVICES": str(tmp_path / "devices")})
    assert out.returncode == 0, out.stderr
    return dict(line.split("=", 1) for line in out.stdout.splitlines())


POWER_BUTTON = 'N: Name="Power Button"\nB: PROP=0\nB: EV=3\nB: KEY=10000000000000 0\n\n'
MOUSE = 'N: Name="USB Mouse"\nB: EV=17\nB: KEY=1f0000 0 0 0 0\n\n'
KEYBOARD = 'N: Name="AT Translated Set 2 keyboard"\nB: PROP=0\nB: EV=120013\nB: LED=7\n\n'


def test_the_pages_know_whether_a_keyboard_is_plugged_in(tmp_path):
    assert flags(tmp_path, POWER_BUTTON + MOUSE)["keyboard"] == "0"
    assert flags(tmp_path, POWER_BUTTON + KEYBOARD + MOUSE)["keyboard"] == "1"


def test_a_reader_that_talks_already_is_known(tmp_path):
    assert "reader" not in flags(tmp_path)
    assert flags(tmp_path, talking=True)["reader"] == "1"


def test_help_asked_for_in_net_install_starts_in_setup(tmp_path):
    both = flags(tmp_path, access="osk,reader")
    assert both["start_osk"] == "1" and both["start_reader"] == "1"
    one = flags(tmp_path, access="reader")
    assert one["start_reader"] == "1" and "start_osk" not in one


def test_only_net_install_needs_the_internet(tmp_path):
    assert "needs_network" not in flags(tmp_path)
    assert "needs_network" not in flags(tmp_path, network="optional")
    assert flags(tmp_path, network="required")["needs_network"] == "1"


def test_nothing_else_in_the_choices_becomes_a_flag(tmp_path):
    found = flags(tmp_path, access="contrast,osk;reboot,desktop")
    assert not [name for name in found if name.startswith("start_")]
    assert found["desktop"] == "0"
