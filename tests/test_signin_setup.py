# SPDX-License-Identifier: GPL-3.0-or-later
"""Raye 3.0 sign-in in Setup: password or PIN, and the security questions.
The pages leave the PIN and the answers in the root-only folder; the
rayesetupchoices job hashes them into the new system (raye-signind's files)
and wipes what the pages left."""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import types

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
BRANDING = REPO / "etc/calamares/branding/raye"
MODULE = REPO / "usr/lib/calamares/modules/rayesetupchoices/main.py"
# the sign-in core ships with raye-settings; the tests use a copy of it
CORE = os.environ.get("RAYE_SIGNIN_LIB", "/root/raye-v1.1/signin30/settings/data/signin")
ARGON2 = os.environ.get("RAYE_ARGON2_LIB", "/var/tmp/raye/signin30-argon2/root/usr/lib/x86_64-linux-gnu/libargon2.so.1")
needs_core = pytest.mark.skipif(not pathlib.Path(CORE, "raye_signin.py").exists(), reason="sign-in core not here")


@pytest.fixture
def sc(monkeypatch, tmp_path):
    fake = types.ModuleType("libcalamares")
    fake.utils = types.SimpleNamespace(debug=lambda *a: None, warning=lambda *a: None)
    monkeypatch.setitem(sys.modules, "libcalamares", fake)
    monkeypatch.setenv("RAYE_ARGON2_LIB", ARGON2)
    spec = importlib.util.spec_from_file_location("rayesetupchoices", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "SIGNIN_LIB", CORE)
    monkeypatch.setattr(module, "ANSWERS", str(tmp_path / "answers"))
    monkeypatch.setattr(module, "PRIVATE", str(tmp_path / "private"))
    (tmp_path / "answers").mkdir()
    (tmp_path / "private").mkdir(mode=0o700)
    return module


def target(tmp_path):
    root = tmp_path / "target"
    (root / "etc").mkdir(parents=True)
    (root / "etc/passwd").write_text("root:x:0:0:root:/root:/bin/bash\nana:x:1000:1000:Ana:/home/ana:/bin/bash\n")
    return root


def leave(tmp_path, method=None, pin=None, questions=None):
    if method is not None:
        (tmp_path / "answers/answer-signin-method").write_text(method)
    if pin is not None:
        (tmp_path / "private/answer-pin").write_text(pin)
    if questions is not None:
        (tmp_path / "private/answer-questions").write_text(json.dumps(questions))


QUESTIONS = {"ids": ["pet", "city", "school"], "answers": ["Rex", "Montréal", "Ste-Marie"]}


@needs_core
def test_a_pin_and_questions_land_hashed_and_root_only(sc, tmp_path):
    root = target(tmp_path)
    leave(tmp_path, "pin", "482916", QUESTIONS)
    sc.write_signin(str(root), "ana")
    folder = root / "var/lib/raye-signin/1000"
    assert folder.stat().st_mode & 0o777 == 0o700
    assert (root / "var/lib/raye-signin").stat().st_mode & 0o777 == 0o700
    pin = (folder / "pin").read_text()
    q = json.loads((folder / "questions").read_text())
    assert pin.startswith("$argon2id$") and "482916" not in pin
    # raye-signind empties a folder whose owner is not this person
    assert (folder / "owner").read_text() == "ana\n"
    assert q["ids"] == ["pet", "city", "school"] and q["verifier"].startswith("$argon2id$")
    assert "Rex" not in (folder / "questions").read_text()
    for f in folder.iterdir():
        assert f.stat().st_mode & 0o077 == 0
    sys.path.insert(0, CORE)
    import raye_signin
    assert raye_signin.verify_secret(pin, "482916")
    assert raye_signin.verify_answers(q["verifier"], ["rex", "montreal", "ste marie"])


@needs_core
def test_what_the_pages_left_is_wiped(sc, tmp_path):
    root = target(tmp_path)
    leave(tmp_path, "pin", "482916", QUESTIONS)
    sc.write_signin(str(root), "ana")
    assert not (tmp_path / "private/answer-pin").exists()
    assert not (tmp_path / "private/answer-questions").exists()


@needs_core
def test_the_password_choice_writes_no_pin(sc, tmp_path):
    root = target(tmp_path)
    leave(tmp_path, "password", "482916", QUESTIONS)
    sc.write_signin(str(root), "ana")
    folder = root / "var/lib/raye-signin/1000"
    assert not (folder / "pin").exists() and (folder / "questions").exists()


@needs_core
@pytest.mark.parametrize("pin", ["1234", "12", "12a456", ""])
def test_a_bad_pin_is_dropped_not_hashed(sc, tmp_path, pin):
    root = target(tmp_path)
    leave(tmp_path, "pin", pin, QUESTIONS)
    sc.write_signin(str(root), "ana")
    assert not (root / "var/lib/raye-signin/1000/pin").exists()


@needs_core
@pytest.mark.parametrize("bad", [
    {"ids": ["pet", "pet", "city"], "answers": ["a", "b", "c"]},
    {"ids": ["pet", "city", "nope"], "answers": ["a", "b", "c"]},
    {"ids": ["pet", "city", "school"], "answers": ["a", "!!", "c"]},
    {"ids": ["pet", "city"], "answers": ["a", "b"]},
    "not even a dict",
])
def test_bad_questions_are_dropped(sc, tmp_path, bad):
    root = target(tmp_path)
    leave(tmp_path, "pin", "482916", bad)
    sc.write_signin(str(root), "ana")
    assert not (root / "var/lib/raye-signin/1000/questions").exists()
    assert (root / "var/lib/raye-signin/1000/pin").exists()


@needs_core
def test_an_unknown_user_writes_nothing(sc, tmp_path):
    root = target(tmp_path)
    leave(tmp_path, "pin", "482916", QUESTIONS)
    sc.write_signin(str(root), "../../etc")
    sc.write_signin(str(root), "bob")
    assert not (root / "var/lib/raye-signin").exists()


@needs_core
def test_a_linked_folder_is_never_followed(sc, tmp_path):
    root = target(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (root / "var/lib").mkdir(parents=True)
    os.symlink(elsewhere, root / "var/lib/raye-signin")
    leave(tmp_path, "pin", "482916", QUESTIONS)
    with pytest.raises(OSError):
        sc.write_signin(str(root), "ana")
    assert list(elsewhere.iterdir()) == []


def test_the_job_calls_it():
    text = MODULE.read_text()
    assert "write_signin(root, username)" in text


# -- the pages ---------------------------------------------------------------
def node(script):
    if not shutil.which("node"):
        pytest.skip("node is not here")
    return subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout


@pytest.mark.parametrize("pin,want", [
    ("482916", ""), ("4829", ""), ("740312985561", ""),
    ("123", "length"), ("1234567890123", "length"), ("12a4", "digits"), ("١٢٣٤", "digits"),
    ("0000", "simple"), ("1234", "simple"), ("9876", "simple"),
])
def test_the_pages_pin_rules_match_the_service(pin, want):
    rules = (BRANDING / "components/PinRules.js").read_text().replace(".pragma library", "")
    out = node(rules + f"\nprocess.stdout.write(problem({json.dumps(pin)}))")
    assert out == want


def test_both_pages_are_in_the_sequence_after_the_user_page():
    conf = (REPO / "etc/calamares/settings.conf").read_text()
    show = conf.split("- show:", 1)[1].split("- exec:", 1)[0]
    order = [l.strip()[2:] for l in show.splitlines() if l.strip().startswith("- ")]
    i = order.index("usersq")
    assert order[i + 1:i + 3] == ["notesqml@raye_signin", "notesqml@raye_questions"]
    for name in ("raye_signin", "raye_questions"):
        assert f"id: {name}" in conf


def test_secrets_go_to_the_root_only_folder():
    for page, names in (("SignIn.qml", ["answer-pin"]), ("Questions.qml", ["answer-questions"])):
        text = (BRANDING / "pages" / page).read_text()
        for name in names:
            assert f'Requests.secret("{name}"' in text
            assert f'Requests.write("{name}"' not in text and f'Requests.answer("{name}"' not in text
    # the answers themselves only ever travel through Requests.secret
    questions = (BRANDING / "pages" / "Questions.qml").read_text()
    for line in questions.splitlines():
        if "row1.answer" in line and "answers:" in line:
            assert "Requests.secret(" in line


def test_next_waits_for_both_pages():
    bar = (BRANDING / "calamares-navigation.qml").read_text()
    assert '"signin"' in bar and '"questions"' in bar and '+ "-ready"' in bar
    for page, step in (("SignIn.qml", "signin"), ("Questions.qml", "questions")):
        assert f'Requests.write("{step}-ready"' in (BRANDING / "pages" / page).read_text()


def test_the_question_ids_are_the_shared_catalog():
    import re
    catalog = json.loads(pathlib.Path(CORE, "questions.json").read_text())["questions"] if pathlib.Path(CORE, "questions.json").exists() else None
    if catalog is None:
        pytest.skip("catalog not here")
    strings = (BRANDING / "strings.js").read_text()
    for lang in ("en", "fr"):
        block = re.search(r"^    %s: \{\n(.*?)^    \}" % lang, strings, re.S | re.M).group(1)
        for q in catalog:
            assert f'question_{q["id"]}: "{q[lang]}"' in block
    assert set(MODULE.read_text().split("SIGNIN_QUESTIONS = (", 1)[1].split(")", 1)[0].replace('"', "").replace(",", " ").split()) \
        == {q["id"] for q in catalog}


# -- the Raye account, signed in during Setup ------------------------------
def live(tmp_path, sc, monkeypatch, data, mode=0o600):
    flags = tmp_path / "answers/flags"
    if not flags.exists():
        flags.write_text("account_preview=1\naccount_server=https://account.rayelinux.com\n")
    run_dir = tmp_path / "runuser"
    run_dir.mkdir(exist_ok=True)
    f = run_dir / "raye-setup-account.json"
    f.write_text(json.dumps(data))
    os.chmod(f, mode)
    monkeypatch.setattr(sc, "live_account_file", lambda: str(f))
    return f


ACCOUNT = {"server": "https://account.rayelinux.com", "secrets": {"refresh": "r-token", "device": "d"},
           "access_token": "a-token", "questions": None, "display_name": "Ana"}


@needs_core
def test_the_account_is_handed_to_the_new_person_and_wiped(sc, tmp_path, monkeypatch):
    root = target(tmp_path)
    (root / "home/ana").mkdir(parents=True)
    chowned = {}
    monkeypatch.setattr(sc.os, "chown", lambda p, u, g: chowned.__setitem__(str(p), (u, g)))
    f = live(tmp_path, sc, monkeypatch, ACCOUNT)
    (tmp_path / "answers/answer-account").write_text("signin")
    sc.hand_over_account(str(root), "ana", None, upload=lambda *a: None)
    handed = root / "home/ana/.config/raye-account/setup-signin.json"
    data = json.loads(handed.read_text())
    assert data == {"server": ACCOUNT["server"], "secrets": ACCOUNT["secrets"]}
    assert handed.stat().st_mode & 0o777 == 0o600 and chowned[str(handed)] == (1000, 1000)
    assert not f.exists()


@needs_core
def test_the_accounts_questions_are_used_when_setup_skipped_them(sc, tmp_path, monkeypatch):
    sys.path.insert(0, CORE)
    import raye_signin
    v = raye_signin.hash_answers(["Rex", "Laval", "Ste-Marie"], raye_signin.Cost(1024, 1))
    root = target(tmp_path)
    (root / "home/ana").mkdir(parents=True)
    monkeypatch.setattr(sc.os, "chown", lambda *a: None)
    live(tmp_path, sc, monkeypatch, dict(ACCOUNT, questions={"ids": ["pet", "city", "school"], "verifier": v}))
    (tmp_path / "answers/answer-account").write_text("signin")
    (tmp_path / "answers/answer-questions").write_text("account")
    sc.hand_over_account(str(root), "ana", None, upload=lambda *a: None)
    q = json.loads((root / "var/lib/raye-signin/1000/questions").read_text())
    assert q == {"ids": ["pet", "city", "school"], "verifier": v}
    assert (root / "var/lib/raye-signin/1000/owner").read_text() == "ana\n"


@needs_core
def test_answers_from_setup_go_to_an_account_without_questions(sc, tmp_path, monkeypatch):
    root = target(tmp_path)
    (root / "home/ana").mkdir(parents=True)
    monkeypatch.setattr(sc.os, "chown", lambda *a: None)
    live(tmp_path, sc, monkeypatch, ACCOUNT)
    (tmp_path / "answers/answer-account").write_text("signin")
    sent = []
    sc.hand_over_account(str(root), "ana", {"ids": ["pet", "city", "school"], "answers": ["a", "b", "c"]},
                         upload=lambda server, token, body: sent.append((server, token, body)))
    assert sent == [("https://account.rayelinux.com", "a-token", {"ids": ["pet", "city", "school"], "answers": ["a", "b", "c"]})]


@needs_core
def test_a_failed_upload_never_stops_the_install(sc, tmp_path, monkeypatch):
    root = target(tmp_path)
    (root / "home/ana").mkdir(parents=True)
    monkeypatch.setattr(sc.os, "chown", lambda *a: None)
    live(tmp_path, sc, monkeypatch, ACCOUNT)
    (tmp_path / "answers/answer-account").write_text("signin")
    def boom(*a):
        raise OSError("offline")
    sc.hand_over_account(str(root), "ana", {"ids": ["pet", "city", "school"], "answers": ["a", "b", "c"]}, upload=boom)
    assert (root / "home/ana/.config/raye-account/setup-signin.json").exists()


@needs_core
@pytest.mark.parametrize("why", ["not-signed-in", "world-readable", "bad-json", "bad-verifier"])
def test_nothing_doubtful_is_handed_over(sc, tmp_path, monkeypatch, why):
    root = target(tmp_path)
    (root / "home/ana").mkdir(parents=True)
    monkeypatch.setattr(sc.os, "chown", lambda *a: None)
    data = dict(ACCOUNT, questions={"ids": ["pet", "city", "school"], "verifier": "$argon2id$nope"})
    f = live(tmp_path, sc, monkeypatch, data, 0o644 if why == "world-readable" else 0o600)
    if why == "bad-json":
        f.write_text("{oops")
    (tmp_path / "answers/answer-account").write_text("later" if why == "not-signed-in" else "signin")
    (tmp_path / "answers/answer-questions").write_text("account")
    sc.hand_over_account(str(root), "ana", None, upload=lambda *a: None)
    assert not (root / "var/lib/raye-signin/1000/questions").exists()
    if why != "bad-verifier":
        assert not (root / "home/ana/.config/raye-account/setup-signin.json").exists()


def test_setup_asks_the_live_session_to_sign_in():
    run = (REPO / "usr/libexec/raye-setup-run").read_text()
    assert "account-signin) account_signin" in run
    assert "raye-accountd setup-signin --server" in run and "--status /run/raye-setup/account-status" in run
    assert "--setup-signin" not in run
    page = (BRANDING / "pages/Account.qml").read_text()
    assert 'Requests.send("account-signin")' in page and '"account-status"' in page
    questions = (BRANDING / "pages/Questions.qml").read_text()
    assert '"account-status"' in questions and 'Requests.answer("questions", "account")' in questions


@needs_core
@pytest.mark.parametrize("server", ["https://evil.example", "http://account.rayelinux.com", "", "http://127.0.0.1.evil.example"])
def test_answers_and_token_only_go_to_the_configured_https_server(sc, tmp_path, monkeypatch, server):
    root = target(tmp_path)
    (root / "home/ana").mkdir(parents=True)
    monkeypatch.setattr(sc.os, "chown", lambda *a: None)
    (tmp_path / "answers/flags").write_text("account_preview=1\naccount_server=https://account.rayelinux.com\n")
    live(tmp_path, sc, monkeypatch, dict(ACCOUNT, server=server))
    (tmp_path / "answers/answer-account").write_text("signin")
    sent = []
    sc.hand_over_account(str(root), "ana", {"ids": ["pet", "city", "school"], "answers": ["a", "b", "c"]},
                         upload=lambda *a: sent.append(a))
    assert sent == []
    assert not (root / "home/ana/.config/raye-account/setup-signin.json").exists()


def test_a_linked_answer_is_not_followed(sc, tmp_path):
    (tmp_path / "secret").write_text("root only")
    os.symlink(tmp_path / "secret", tmp_path / "answers/answer-password-hint")
    assert sc.read_answer("password-hint") == ""


def test_setup_wipes_old_pins_and_answers_before_and_after():
    helper = (REPO / "usr/libexec/raye-setup-private").read_text()
    for part in ("prepare)", "clear)"):
        block = helper.split(part, 1)[1].split(";;", 1)[0]
        assert "answer-pin" in block and "answer-questions" in block, part


@needs_core
def test_answers_are_not_sent_when_the_accounts_questions_are_unknown(sc, tmp_path, monkeypatch):
    root = target(tmp_path)
    (root / "home/ana").mkdir(parents=True)
    monkeypatch.setattr(sc.os, "chown", lambda *a: None)
    live(tmp_path, sc, monkeypatch, dict(ACCOUNT, questions_unknown=True))
    (tmp_path / "answers/answer-account").write_text("signin")
    sent = []
    sc.hand_over_account(str(root), "ana", {"ids": ["pet", "city", "school"], "answers": ["a", "b", "c"]},
                         upload=lambda *a: sent.append(a))
    assert sent == []
    assert (root / "home/ana/.config/raye-account/setup-signin.json").exists()
