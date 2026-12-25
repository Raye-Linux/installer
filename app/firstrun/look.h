// SPDX-License-Identifier: GPL-3.0-or-later
//
// The look step of the welcome: rayeshellrc [Appearance] Look, the one
// switch the taskbar, Start, Settings, Task Manager and the rest follow.
// The values and aliases are the shell's (ShellSettings).
#pragma once

#include <QString>
#include <QStringList>

namespace FirstRun {

// "windows11", "windows10" or "windows7" for a known value or alias, "" otherwise
inline QString knownLook(const QString &value)
{
    const QString v = value.trimmed().toLower();
    if (v == QLatin1String("windows10") || v == QLatin1String("10") || v == QLatin1String("win10"))
        return QStringLiteral("windows10");
    if (v == QLatin1String("windows7") || v == QLatin1String("7") || v == QLatin1String("win7"))
        return QStringLiteral("windows7");
    if (v == QLatin1String("windows11") || v == QLatin1String("11") || v == QLatin1String("win11"))
        return QStringLiteral("windows11");
    return QString();
}

// what the shell shows for a value read back: unknown is Windows 11
inline QString normalizeLook(const QString &value)
{
    const QString look = knownLook(value);
    return look.isEmpty() ? QStringLiteral("windows11") : look;
}

inline QStringList lookKey()
{
    return {QStringLiteral("--file"), QStringLiteral("rayeshellrc"),
            QStringLiteral("--group"), QStringLiteral("Appearance"),
            QStringLiteral("--key"), QStringLiteral("Look")};
}

// kwriteconfig6 with --notify: the shell and open apps follow at once
inline QStringList writeLookArgs(const QString &look)
{
    return lookKey() << QStringLiteral("--notify") << look;
}

} // namespace FirstRun
