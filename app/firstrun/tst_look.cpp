// SPDX-License-Identifier: GPL-3.0-or-later
#include "look.h"

#include <cstdio>

static int failures = 0;

static void check(bool ok, const char *what)
{
    if (!ok) {
        std::fprintf(stderr, "FAIL: %s\n", what);
        ++failures;
    }
}

int main()
{
    using namespace FirstRun;
    check(knownLook(QStringLiteral("windows10")) == QLatin1String("windows10"), "windows10");
    check(knownLook(QStringLiteral(" Win10 ")) == QLatin1String("windows10"), "alias win10");
    check(knownLook(QStringLiteral("10")) == QLatin1String("windows10"), "alias 10");
    check(knownLook(QStringLiteral("7")) == QLatin1String("windows7"), "alias 7");
    check(knownLook(QStringLiteral("11")) == QLatin1String("windows11"), "alias 11");
    check(knownLook(QStringLiteral("aqua")).isEmpty(), "unknown is refused for a write");
    check(normalizeLook(QString()) == QLatin1String("windows11"), "no key reads as Windows 11");
    check(normalizeLook(QStringLiteral("aqua")) == QLatin1String("windows11"), "unknown reads as Windows 11");
    const QStringList args = writeLookArgs(QStringLiteral("windows10"));
    check(args == (QStringList{QStringLiteral("--file"), QStringLiteral("rayeshellrc"),
                               QStringLiteral("--group"), QStringLiteral("Appearance"),
                               QStringLiteral("--key"), QStringLiteral("Look"),
                               QStringLiteral("--notify"), QStringLiteral("windows10")}),
          "kwriteconfig6 arguments");
    return failures == 0 ? 0 : 1;
}
