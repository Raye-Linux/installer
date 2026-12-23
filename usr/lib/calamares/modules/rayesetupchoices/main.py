#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Carries what the person chose in Raye Setup to the new system.
#
#  - keyboard: /etc/default/keyboard (console, disk password prompt at
#    boot, sign-in screen), its console keymap cache made again, and the person's own kxkbrc for the desktop,
#    with the second layout of the keyboard page when there is one.
#  - clock: when Windows is on the disk, the hardware clock keeps local
#    time like Windows does, so Windows' clock is right after Raye ran.
#  - the password hint, for the sign-in screen (AccountsService).
#  - the privacy page's switches, written where Settings keeps them.
#  - the wish to sign in to a Raye account after setup (preview only).
#  - next to Windows, "Bring my files from Windows": Settings opens on
#    Files from Windows after the first sign-in; "later" keeps its
#    notification from asking again.
#  - Raye 3.0 sign-in: the PIN (when the person chose one) and the three
#    security questions, hashed with the sign-in core raye-settings ships
#    (/usr/libexec/raye-signin) into /var/lib/raye-signin/<uid>, the files
#    raye-signind reads. The pages leave them in /run/raye-setup-root
#    (answer-pin, answer-questions); they are wiped once read.
#  - for a language the image does not carry (only English and French
#    do), a one-shot unit that fetches its language support the first time
#    the new system is online. Calamares' packages step tries the language
#    pack during the install already; this covers installs made offline.
#
# /run/raye-setup/choices, when something writes it before Calamares
# starts: key=value lines, lang, locale, layout, variant, region, windows.
# The Setup pages leave their answers next to it, one file each
# (answer-second-layout, answer-password-hint, answer-privacy,
# answer-account, answer-windows-files): Calamares' GlobalStorage is read-only from QML.
#
# This job has to run after `hwclock` (which sets the clock to UTC), so
# also after `users`, and before `initramfs`.

import json
import os
import re
import tempfile

import libcalamares

CHOICES = "/run/raye-setup/choices"
ANSWERS = "/run/raye-setup"
PRIVATE = "/run/raye-setup-root"
SIGNIN_LIB = "/usr/libexec/raye-signin"
SIGNIN_STATE = os.path.join("var", "lib", "raye-signin")
# the same ids as raye-settings' data/signin/questions.json
SIGNIN_QUESTIONS = ("pet", "city", "teacher", "street", "friend", "food", "car", "school")
# Owner's decision (2026-10-30): local time when Windows is found.
RTC_LOCAL_WITH_WINDOWS = True

# xkb layout and variant names: letters, digits, "_" and "-", nothing
# that could end a quoted value or a line.
XKB_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
USER_NAME = re.compile(r"[a-z_][a-z0-9_.-]{0,31}")
ANSWER_NAME = re.compile(r"[a-z-]{1,32}")
HINT_LENGTH = 120
# the same keys and values Settings writes (settings: backends/indexing.cpp,
# backends/permissions.cpp)
FEEDBACK_BASIC_USAGE = 32
REMEMBER_NOTHING = 2
WINDOWS_BOOT = ("EFI", "Microsoft", "Boot", "bootmgfw.efi")

DEFAULT_KEYBOARD = (
    "# KEYBOARD CONFIGURATION FILE\n"
    "\n"
    "# Consult the keyboard(5) manual page.\n"
    "\n"
    'XKBMODEL="pc105"\n'
    'XKBLAYOUT="{layout}"\n'
    'XKBVARIANT="{variant}"\n'
    'XKBOPTIONS=""\n'
    "\n"
    'BACKSPACE="guess"\n'
)

NAMES = {
    "en": "Setting up the keyboard and clock",
    "fr": "Configuration du clavier et de l'horloge",
    "es": "Configurando el teclado y el reloj",
    "de": "Tastatur und Uhr werden eingerichtet",
    "pt_BR": "Configurando o teclado e o relógio",
    "it": "Configurazione di tastiera e orologio",
    "uk": "Налаштування клавіатури та годинника",
    # Machine translation (2026-12), please review.
    "ru": "Настройка клавиатуры и часов",
    "hu": "A billentyűzet és az óra beállítása",
}


def pretty_name():
    return NAMES.get(read_choices(CHOICES).get("lang"), NAMES["en"])


def read_choices(path):
    """The choices file as a dict; empty when it is missing or unreadable."""
    choices = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read(64 * 1024).splitlines()
    except OSError:
        return choices
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        choices[key.strip()] = value
    return choices


def read_answer(name):
    """What a Setup page left for the install, "" when nothing."""
    if not ANSWER_NAME.fullmatch(name):
        return ""
    try:
        # the folder is the live account's: a link there could point anywhere
        fd = os.open(os.path.join(ANSWERS, "answer-" + name), os.O_RDONLY | os.O_NOFOLLOW)
        with open(fd, encoding="utf-8", errors="replace") as f:
            return f.read(4096).strip()
    except OSError:
        return ""


def clean_hint(text):
    """One line of printable text, short enough for the sign-in screen."""
    text = "".join(c if c.isprintable() else " " for c in text)
    return " ".join(text.split())[:HINT_LENGTH]


def parse_privacy(text):
    """{"location": bool, ...} from "location=1 diagnostics=0 history=1"."""
    found = {}
    for word in text.split():
        key, _, value = word.partition("=")
        if key in ("location", "diagnostics", "history") and value in ("0", "1"):
            found[key] = value == "1"
    return found


def clean_layout(layout, variant):
    """(layout, variant) safe to write; layout None when it cannot be used."""
    if not layout or not XKB_NAME.fullmatch(layout):
        return None, ""
    return layout, variant if variant and XKB_NAME.fullmatch(variant) else ""


def atomic_write(path, data, mode):
    """Replace path in one step, never following a link at the end of it."""
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".raye-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_default_keyboard(root, layout, variant):
    """Set XKBLAYOUT and XKBVARIANT, every other line stays as it was."""
    path = os.path.join(root, "etc", "default", "keyboard")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "rb") as f:
            lines = f.read().splitlines(keepends=True)
    except FileNotFoundError:
        text = DEFAULT_KEYBOARD.format(layout=layout, variant=variant)
        atomic_write(path, text.encode(), 0o644)
        return

    wanted = {b"XKBLAYOUT": f'XKBLAYOUT="{layout}"'.encode(),
              b"XKBVARIANT": f'XKBVARIANT="{variant}"'.encode()}
    done = set()
    out = []
    for line in lines:
        key = line.split(b"=", 1)[0].strip()
        if b"=" in line and key in wanted and not line.lstrip().startswith(b"#"):
            ending = line[len(line.rstrip(b"\r\n")):] or b"\n"
            out.append(wanted[key] + ending)
            done.add(key)
        else:
            out.append(line)
    if out and not out[-1].endswith(b"\n"):
        out[-1] += b"\n"
    for key in (b"XKBLAYOUT", b"XKBVARIANT"):
        if key not in done:
            out.append(wanted[key] + b"\n")
    atomic_write(path, b"".join(out), 0o644)


def account(root, username):
    """(uid, gid, home inside root) from the new system's passwd, or None."""
    try:
        with open(os.path.join(root, "etc", "passwd")) as f:
            for line in f:
                fields = line.rstrip("\n").split(":")
                if len(fields) >= 7 and fields[0] == username:
                    home = os.path.normpath(fields[5])
                    if not home.startswith("/home/") and home != "/root":
                        return None
                    return int(fields[2]), int(fields[3]), os.path.join(root, home.lstrip("/"))
    except (OSError, ValueError):
        pass
    return None


def make_dir(path, owner):
    """mkdir that refuses links; the new folder is given to owner."""
    if os.path.islink(path):
        raise OSError(f"{path} is a link")
    if not os.path.isdir(path):
        os.mkdir(path, 0o755)
        if owner:
            os.chown(path, *owner)


def config_folder(root, username):
    """(~/.config of the new account, its owner), or /etc/skel/.config and
    None when the account is not made yet. None when the name is odd."""
    if not username or not USER_NAME.fullmatch(username):
        return None
    found = account(root, username)
    if found and os.path.isdir(found[2]) and not os.path.islink(found[2]):
        uid, gid, home = found
        owner = (uid, gid)
        config = os.path.join(home, ".config")
    else:
        owner = None
        skel = os.path.join(root, "etc", "skel")
        make_dir(skel, None)
        config = os.path.join(skel, ".config")
    make_dir(config, owner)
    return config, owner


def write_kxkbrc(root, username, layout, variant, second=None):
    """The desktop's keyboard layout for the new account, and the second
    layout after it when there is one.

    When the account is not made yet, the file goes to /etc/skel, which
    the account gets a copy of. Returns the path written, or None.
    """
    where = config_folder(root, username)
    if not where:
        return None
    config, owner = where
    if second and second != layout:
        layout, variant = f"{layout},{second}", f"{variant},"
    text = f"[Layout]\nLayoutList={layout}\nUse=true\nVariantList={variant}\n"

    path = os.path.join(config, "kxkbrc")
    if os.path.islink(path):
        raise OSError(f"{path} is a link")
    atomic_write(path, text.encode(), 0o644)
    if owner:
        os.chown(path, *owner)
    return path


def set_ini(path, group, key, value, owner):
    """key=value in [group] of a KDE config file; every other line stays."""
    if os.path.islink(path):
        raise OSError(f"{path} is a link")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []
    header = f"[{group}]"
    entry = f"{key}={value}"
    if header not in lines:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [header, entry]
    else:
        at = lines.index(header) + 1
        end = at
        while end < len(lines) and not lines[end].startswith("["):
            end += 1
        for i in range(at, end):
            if lines[i].split("=", 1)[0].strip() == key:
                lines[i] = entry
                break
        else:
            # after the group's last entry, before the blank line that ends it
            while end > at and not lines[end - 1].strip():
                end -= 1
            lines.insert(end, entry)
    atomic_write(path, ("\n".join(lines) + "\n").encode(), 0o644)
    if owner:
        os.chown(path, *owner)


def write_privacy(root, username, choices):
    """Only what differs from Raye's defaults: location on, usage
    statistics off, activity history on."""
    where = config_folder(root, username)
    if not where:
        return
    config, owner = where
    if choices.get("location") is False:
        set_ini(os.path.join(config, "raye-settingsrc"), "Privacy", "LocationAccess", "false", owner)
    if choices.get("diagnostics") is True:
        set_ini(os.path.join(config, "PlasmaUserFeedback"), "Global", "FeedbackLevel",
                str(FEEDBACK_BASIC_USAGE), owner)
    if choices.get("history") is False:
        set_ini(os.path.join(config, "kactivitymanagerd-pluginsrc"),
                "Plugin-org.kde.ActivityManager.Resources.Scoring", "what-to-remember",
                str(REMEMBER_NOTHING), owner)
        set_ini(os.path.join(config, "kdeglobals"), "RecentDocuments", "UseRecent", "false", owner)


def write_password_hint(root, username, hint):
    """The hint the sign-in screen offers, kept by AccountsService."""
    if not username or not USER_NAME.fullmatch(username) or not hint:
        return
    folder = os.path.join(root, "var", "lib", "AccountsService", "users")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    path = os.path.join(folder, username)
    # key files read a lone backslash as the start of an escape
    set_ini(path, "User", "PasswordHint", hint.replace("\\", "\\\\"), None)
    os.chmod(path, 0o600)


def write_account_wish(root, username):
    """Sign in to a Raye account after setup: a note for the account
    pages of the new system, nothing is sent from here."""
    where = config_folder(root, username)
    if where:
        config, owner = where
        set_ini(os.path.join(config, "raye-account-setuprc"), "Setup", "SignIn", "pending", owner)


# Run once at the first sign-in, from the account's own autostart folder.
WINDOWS_FILES = ("autostart", "raye-windows-files.desktop")
WINDOWS_FILES_SCRIPT = """#!/bin/sh
# Once, after the first sign-in: Settings on Files from Windows, as asked
# in Setup. The welcome window goes first, so the two don't open together.
rm -f "$HOME/.config/autostart/raye-windows-files.desktop" "$0"
command -v raye-settings >/dev/null || exit 0
sleep 5
waited=0
while [ "$waited" -lt 600 ] && pgrep -u "$(id -u)" -x raye-first-run >/dev/null; do
    sleep 2
    waited=$((waited + 2))
done
exec raye-settings accounts/windows-files
"""


def write_windows_files(root, username, answer):
    """"bring": Settings opens on Files from Windows after the first sign-in.
    Either way the notification of Settings doesn't ask again."""
    where = config_folder(root, username)
    if not where or answer not in ("bring", "later"):
        return
    config, owner = where
    set_ini(os.path.join(config, "raye-settingsrc"), "WindowsImport", "Offered", "true", owner)
    if answer != "bring" or owner is None:
        return
    home = os.path.dirname(config)
    folder = home
    for name in (".local", "share", "raye"):
        folder = os.path.join(folder, name)
        make_dir(folder, owner)
    script = os.path.join(folder, "windows-files")
    if os.path.islink(script):
        raise OSError(f"{script} is a link")
    atomic_write(script, WINDOWS_FILES_SCRIPT.encode(), 0o755)
    os.chown(script, *owner)
    autostart = os.path.join(config, WINDOWS_FILES[0])
    make_dir(autostart, owner)
    entry = os.path.join(autostart, WINDOWS_FILES[1])
    if os.path.islink(entry):
        raise OSError(f"{entry} is a link")
    in_target = "/" + os.path.relpath(script, root)
    atomic_write(entry, ("[Desktop Entry]\nType=Application\nName=Files from Windows\n"
                         "Name[fr]=Fichiers de Windows\nNoDisplay=true\nOnlyShowIn=KDE;\n"
                         "X-KDE-autostart-phase=2\n"
                         f"Exec=/bin/sh {in_target}\n").encode(), 0o644)
    os.chown(entry, *owner)


# languages whose support is in the image (language-pack-*, kde, hunspell)
IMAGE_LANGUAGES = ("en", "fr", "es", "de", "pt", "it", "uk")
LANG_VALUE = re.compile(r"([a-z]{2,3})(?:_([A-Z]{2}))?(?:\.[A-Za-z0-9-]+)?(?:@[a-z]+)?")
LANGUAGE_UNIT = """[Unit]
Description=Language support for the language chosen in Raye Setup
Documentation=man:check-language-support(1)
Wants=network-online.target
After=network-online.target
ConditionPathExists=/var/lib/raye/language-pack-pending

[Service]
Type=oneshot
Nice=10
# systemd would read $name itself: $$ hands a plain $ to the shell
ExecStart=/bin/sh -ec 'code=$$(cat /var/lib/raye/language-pack-pending); \\
    apt-get update -q; \\
    apt-get install -y -q $$(check-language-support -l "$$code"); \\
    rm -f /var/lib/raye/language-pack-pending'
Restart=on-failure
RestartSec=15min

[Install]
WantedBy=multi-user.target
"""


def language_code(lang):
    """What check-language-support calls the language of LANG, or None."""
    match = LANG_VALUE.fullmatch(lang or "")
    if not match:
        return None
    language, country = match.group(1), match.group(2)
    if language == "zh":
        return "zh-hant" if country in ("TW", "HK", "MO") else "zh-hans"
    return language


def queue_language_pack(root, lang):
    """Leave the unit and its note for a language the image lacks.
    True when something was queued."""
    code = language_code(lang)
    if not code or code in IMAGE_LANGUAGES:
        return False
    state = os.path.join(root, "var", "lib", "raye")
    os.makedirs(state, exist_ok=True)
    atomic_write(os.path.join(state, "language-pack-pending"), f"{code}\n".encode(), 0o644)
    units = os.path.join(root, "etc", "systemd", "system")
    wants = os.path.join(units, "multi-user.target.wants")
    os.makedirs(wants, exist_ok=True)
    atomic_write(os.path.join(units, "raye-language-pack.service"), LANGUAGE_UNIT.encode(), 0o644)
    link = os.path.join(wants, "raye-language-pack.service")
    if os.path.lexists(link):
        os.unlink(link)
    os.symlink("/etc/systemd/system/raye-language-pack.service", link)
    return True


def windows_found(choices, root, esp):
    """Windows on this PC: the setup app says so; when it says nothing,
    Windows' boot manager on the new system's EFI partition."""
    answer = choices.get("windows", "").lower()
    if answer in ("yes", "no"):
        return answer == "yes"
    esp = os.path.join(root, (esp or "/boot/efi").lstrip("/"))
    return os.path.isfile(os.path.join(esp, *WINDOWS_BOOT))


def set_rtc_local(root, target_call):
    """Hardware clock in local time, and /etc/adjtime saying so."""
    if target_call(["hwclock", "--systohc", "--localtime"]) != 0:
        # no RTC the system can reach (some VMs): the file is still right
        libcalamares.utils.debug("setupchoices: hwclock --localtime failed")
    path = os.path.join(root, "etc", "adjtime")
    try:
        with open(path) as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []
    # adjtime(5): drift line, calibration time, then UTC or LOCAL
    lines += ["0.0 0 0.0", "0", "LOCAL"][len(lines):]
    lines[2] = "LOCAL"
    atomic_write(path, ("\n".join(lines) + "\n").encode(), 0o644)


def read_secret(name):
    """What a page left in the root-only folder, then wiped; "" when nothing."""
    if not ANSWER_NAME.fullmatch(name):
        return ""
    path = os.path.join(PRIVATE, name)
    try:
        fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
    except OSError:
        return ""
    try:
        data = os.read(fd, 8192)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, b"\0" * len(data))
        os.fsync(fd)
    finally:
        os.close(fd)
        os.unlink(path)
    return data.decode("utf-8", errors="replace").strip()


def uid_in(root, username):
    if not username or not USER_NAME.fullmatch(username):
        return None
    try:
        with open(os.path.join(root, "etc", "passwd"), encoding="utf-8") as f:
            for line in f:
                parts = line.split(":")
                if len(parts) > 3 and parts[0] == username and parts[2].isdigit():
                    return int(parts[2])
    except OSError:
        pass
    return None


def signin_folder(root, uid, username, core):
    """/var/lib/raye-signin/<uid> with the owner file raye-signind checks."""
    folder = private_folder(root, *SIGNIN_STATE.split(os.sep), str(uid))
    core.write_private(os.path.join(folder, "owner"), username + "\n")
    return folder


def private_folder(root, *names):
    """A 0700 root folder under root, made one level at a time, never
    through a link."""
    path = root
    for name in names:
        path = os.path.join(path, name)
        if os.path.islink(path):
            raise OSError(f"{path} is a link")
        if not os.path.isdir(path):
            os.mkdir(path, 0o700)
    os.chmod(path, 0o700)
    return path


def write_signin(root, username):
    """The PIN and the security questions of the new account, hashed."""
    method = read_answer("signin-method")
    pin = read_secret("answer-pin")
    questions = read_secret("answer-questions")
    uid = uid_in(root, username)
    if uid is None:
        return
    import sys
    if SIGNIN_LIB not in sys.path:
        sys.path.insert(0, SIGNIN_LIB)
    import raye_signin as core
    files = {}
    if method == "pin" and core.pin_problem(pin) is None:
        files["pin"] = core.hash_secret(pin)
    try:
        q = json.loads(questions) if questions else None
        ids, answers = q["ids"], q["answers"]
        if (isinstance(ids, list) and len(ids) == 3 and len(set(ids)) == 3
                and all(i in SIGNIN_QUESTIONS for i in ids) and isinstance(answers, list)):
            files["questions"] = json.dumps({"ids": ids, "verifier": core.hash_answers([str(a) for a in answers])})
    except (ValueError, TypeError, KeyError):
        pass
    if not files:
        return None
    folder = signin_folder(root, uid, username, core)
    for name, text in files.items():
        core.write_private(os.path.join(folder, name), text)
    libcalamares.utils.debug(f"setupchoices: sign-in {', '.join(sorted(files))} written")
    return {"ids": ids, "answers": [str(a) for a in answers]} if "questions" in files else None


def live_account_file():
    """Where the live session's sign-in left the account (raye-accountd
    --setup-signin): the live account's own runtime folder."""
    try:
        live_uid = os.stat(ANSWERS).st_uid
    except OSError:
        return None
    return os.path.join("/run/user", str(live_uid), "raye-setup-account.json")


def read_live_account():
    """The file, only when it is the live account's own and private."""
    path = live_account_file()
    if not path:
        return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        ok = st.st_mode & 0o077 == 0 and st.st_uid == os.stat(os.path.dirname(path)).st_uid
        data = os.read(fd, 65536) if ok else b""
    finally:
        os.close(fd)
        os.unlink(path)
    try:
        account = json.loads(data.decode("utf-8")) if data else None
    except ValueError:
        return None
    return account if isinstance(account, dict) and isinstance(account.get("secrets"), dict) else None


def upload_questions(server, token, body):
    """PUT the answers chosen in Setup to an account that has none yet. The
    server hashes them; nothing here keeps them."""
    import urllib.request
    request = urllib.request.Request(server.rstrip("/") + "/v1/me/recovery-questions", method="PUT",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10):
        pass


def configured_server():
    """The account server raye-setup-run validated for the pages (flags),
    https only: the token and the answers go nowhere else."""
    try:
        with open(os.path.join(ANSWERS, "flags"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("account_server="):
                    server = line.split("=", 1)[1].strip().rstrip("/")
                    local = re.fullmatch(r"http://127\.0\.0\.1(:[0-9]{1,5})?", server)
                    return server if server.startswith("https://") or local else ""
    except OSError:
        pass
    return ""


def hand_over_account(root, username, local_questions, upload=upload_questions):
    """The Raye account signed in during Setup goes to the new person: its
    device secrets for raye-accountd (imported into the keyring at the first
    start, then deleted), and the security questions one way or the other."""
    account = read_live_account()
    if account is None or read_answer("account") != "signin":
        return False
    server = configured_server()
    if not server or str(account.get("server", "")).rstrip("/") != server:
        libcalamares.utils.warning("setupchoices: the account file names another server, not handed over")
        return False
    uid = uid_in(root, username)
    home = os.path.join(root, "home", username)
    if uid is None or not os.path.isdir(home) or os.path.islink(home):
        return False
    import sys
    if SIGNIN_LIB not in sys.path:
        sys.path.insert(0, SIGNIN_LIB)
    import raye_signin as core
    config = home
    for name in (".config", "raye-account"):
        config = os.path.join(config, name)
        if os.path.islink(config):
            return False
        if not os.path.isdir(config):
            os.mkdir(config, 0o700)
            os.chown(config, uid, uid)
    handed = os.path.join(config, "setup-signin.json")
    core.write_private(handed, json.dumps({"server": server, "secrets": account["secrets"]}))
    os.chown(handed, uid, uid)
    theirs = account.get("questions")
    if read_answer("questions") == "account" and isinstance(theirs, dict):
        ids, verifier = theirs.get("ids"), theirs.get("verifier")
        if (isinstance(ids, list) and len(ids) == 3 and len(set(ids)) == 3
                and all(i in SIGNIN_QUESTIONS for i in ids) and core.acceptable_hash(verifier)):
            folder = signin_folder(root, uid, username, core)
            core.write_private(os.path.join(folder, "questions"), json.dumps({"ids": ids, "verifier": verifier}))
    elif local_questions and not theirs and not account.get("questions_unknown") and account.get("access_token"):
        try:
            upload(server, account["access_token"], local_questions)
        except Exception as e:  # offline, refused: the website can take them later
            libcalamares.utils.warning(f"setupchoices: questions not sent to the account: {type(e).__name__}")
    return True


def run():
    gs = libcalamares.globalstorage
    root = gs.value("rootMountPoint")
    if not root:
        return None
    choices = read_choices(CHOICES)
    if not choices:
        libcalamares.utils.warning(f"setupchoices: no choices in {CHOICES}")

    layout, variant = clean_layout(choices.get("layout"), choices.get("variant"))
    if not layout and "layout" not in choices:
        # started without the setup app: Calamares' own keyboard page, if any
        layout, variant = clean_layout(gs.value("keyboardLayout"), gs.value("keyboardVariant"))
    second, _ = clean_layout(read_answer("second-layout"), "")
    username = gs.value("username")
    if layout:
        write_default_keyboard(root, layout, variant)
        # the console keymap cache (/etc/console-setup/cached_*.kmap.gz) is
        # what the disk password prompt types with: made again from the new
        # file, before the initramfs step copies it into the boot image
        if libcalamares.utils.target_env_call(["setupcon", "--force", "--save-only"]) != 0:
            libcalamares.utils.warning("setupchoices: the console keymap was not made again")
        try:
            where = write_kxkbrc(root, username, layout, variant, second)
            libcalamares.utils.debug(f"setupchoices: kxkbrc in {where}")
        except OSError as e:
            libcalamares.utils.warning(f"setupchoices: kxkbrc not written: {e}")
    else:
        libcalamares.utils.warning("setupchoices: no usable keyboard layout, left as is")

    if RTC_LOCAL_WITH_WINDOWS and windows_found(choices, root, gs.value("efiSystemPartition")):
        set_rtc_local(root, libcalamares.utils.target_env_call)
        libcalamares.utils.debug("setupchoices: Windows found, clock in local time")

    try:
        locale_conf = gs.value("localeConf") or {}
        if queue_language_pack(root, locale_conf.get("LANG", "")):
            libcalamares.utils.debug("setupchoices: language support queued for the first online boot")
    except OSError as e:
        libcalamares.utils.warning(f"setupchoices: language support not queued: {e}")

    try:
        write_password_hint(root, username, clean_hint(read_answer("password-hint")))
        write_privacy(root, username, parse_privacy(read_answer("privacy")))
        local_questions = None
        try:
            local_questions = write_signin(root, username)
        except (OSError, ImportError, RuntimeError, ValueError) as e:
            # the password still works: only the PIN or questions are missing
            libcalamares.utils.warning(f"setupchoices: sign-in options not written: {type(e).__name__}")
        handed = False
        try:
            handed = hand_over_account(root, username, local_questions)
        except (OSError, ImportError, ValueError) as e:
            libcalamares.utils.warning(f"setupchoices: Raye account not handed over: {type(e).__name__}")
        # signed in already: no "finish signing in" at the first start
        if read_answer("account") == "signin" and not handed:
            write_account_wish(root, username)
        if (gs.value("partitionChoices") or {}).get("install") == "alongside":
            write_windows_files(root, username, read_answer("windows-files"))
    except OSError as e:
        libcalamares.utils.warning(f"setupchoices: account settings not written: {e}")
    return None
