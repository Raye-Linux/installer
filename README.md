# Raye Linux installer

Everything between the USB stick and the first desktop: the setup that
starts when the stick boots (language, keyboard, install or try), the
installer pages (network, disk, account, progress, done), the scripts the
install runs, and the welcome shown after the first sign-in. The installer
is [Calamares](https://calamares.io) with Raye's pages and look.

- `etc/calamares/` the Calamares settings and the Raye branding
- `qml/`, `app/` the setup and welcome screens
- `usr/` scripts and job modules installed on the live system
- `tests/` the tests

## Build and test

    cmake -S . -B out && cmake --build out && ctest --test-dir out --output-on-failure

To build the packages: `dpkg-buildpackage -b -us -uc`. `VERSION` mirrors
the one in the iso repository; a test keeps the two equal.

## Packages and help

Packages: `calamares-settings-raye`, `qml6-module-org-raye-setup`, `raye-first-run`. The tag `calamares-settings-raye/<version>` marks the commit a version was built from; older versions may have none.
Every published file is also in [package-files](https://github.com/Raye-Linux/package-files/releases).

- Where everything is: [the map of Raye's repositories](https://github.com/Raye-Linux)
- Send a change: [CONTRIBUTING.md](CONTRIBUTING.md)
- Ask a question: `#development` on [Discord](https://discord.gg/rayelinux)
- Report a bug: [an issue here](https://github.com/Raye-Linux/installer/issues)

## License

GPL-3.0-or-later (`LICENSE`), artwork CC BY-SA 4.0.

## Links

- Website: https://rayelinux.com
- Discord: https://discord.gg/rayelinux (questions, bug reports, news)

## Translations

Setup (`etc/calamares/branding/raye/strings.js`) and the first-run welcome
(`app/firstrun/qml/words.js`) keep their words in JavaScript dictionaries.
For translators they are exported as gettext catalogues, one folder per
language (`de es fr hu it pt_BR ru uk`):

- `po/<lang>/raye-setup.po` — Setup (Calamares) pages
- `po/<lang>/raye-first-run.po` — first-run welcome

Each message has `msgctxt` = `<dictionary>:<key>` and the English text as
`msgid`; an empty `msgstr` means "not translated yet" (the screen then shows
English). Translate the `msgstr`, then run from the repository root:

    tools/po-sync.py import    # catalogues -> JavaScript
    tools/po-sync.py export    # JavaScript -> catalogues (after adding keys)

`import` writes only non-empty, changed `msgstr`. Hungarian (and Russian in
Setup) are not carried by the JavaScript yet: their catalogues are ready, but
the language must be registered (languages list and tests) before its words
can be imported. `tests/test_po_catalogues.py` fails when a catalogue is out
of step with the JavaScript.
