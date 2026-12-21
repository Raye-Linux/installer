// SPDX-License-Identifier: GPL-3.0-or-later
#include "stamps.h"

#include <QCoreApplication>
#include <QFile>
#include <QTemporaryDir>

int main(int argc, char *argv[])
{
    QCoreApplication app(argc, argv);
    QTemporaryDir config;
    if (!config.isValid() || !qputenv("XDG_CONFIG_HOME", QFile::encodeName(config.path())))
        return 1;

    // the ISO's own session is not a first sign-in; an installed system is
    if (!FirstRun::liveSession("BOOT_IMAGE=/casper/vmlinuz boot=casper quiet splash ---\n")
        || !FirstRun::liveSession("boot=casper")
        || FirstRun::liveSession("BOOT_IMAGE=/boot/vmlinuz root=UUID=1 ro quiet")
        || FirstRun::liveSession("root=/dev/sda2 note=boot=casper-old")
        || FirstRun::liveSession(QByteArray()))
        return 1;

    QFile stamp(config.filePath(QStringLiteral("raye/welcome-done")));
    if (FirstRun::welcomeStamp() != stamp.fileName() || stamp.exists())
        return 1;

    if (!FirstRun::markWelcomeDone() || !FirstRun::markWelcomeDone())
        return 1;

    if (!stamp.open(QIODevice::ReadOnly) || stamp.readAll() != "done\n")
        return 1;

    return QFile::exists(FirstRun::recoveryStamp()) ? 1 : 0;
}
