// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QDir>
#include <QFileInfo>
#include <QSaveFile>
#include <QStandardPaths>

namespace FirstRun {

inline QString configPath()
{
    const QString config = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation);
    return (config.isEmpty() ? QDir::homePath() + QStringLiteral("/.config") : config);
}

inline QString recoveryStamp()
{
    return configPath() + QStringLiteral("/raye-first-run");
}

inline QString welcomeStamp()
{
    return configPath() + QStringLiteral("/raye/welcome-done");
}

inline bool writeStamp(const QString &path, const QByteArray &contents)
{
    if (!QDir().mkpath(QFileInfo(path).path()))
        return false;
    QSaveFile stamp(path);
    return stamp.open(QIODevice::WriteOnly)
        && stamp.write(contents) == contents.size() && stamp.commit();
}

// The ISO boots with boot=casper: nobody has installed anything yet, so
// there is no first sign-in to welcome.
inline bool liveSession(const QByteArray &cmdline)
{
    return cmdline.simplified().split(' ').contains("boot=casper");
}

inline bool markWelcomeDone()
{
    return writeStamp(welcomeStamp(), "done\n");
}

} // namespace FirstRun
