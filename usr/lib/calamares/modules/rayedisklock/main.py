#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Closes the disk Setup opened for writing again, whether the install worked
# or not. It never fails an install that is done: raye-setup-run does the
# same once more when Setup is gone.

import subprocess

import libcalamares

GUARD_TOOL = "/usr/libexec/raye-disk-guard"


def run():
    try:
        done = subprocess.run([GUARD_TOOL, "lock-again"], capture_output=True, text=True, timeout=120)
        if done.returncode != 0:
            libcalamares.utils.warning(f"rayedisklock: {done.stderr.strip()}")
    except (OSError, subprocess.TimeoutExpired) as no:
        libcalamares.utils.warning(f"rayedisklock: {no}")
    return None
