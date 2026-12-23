// SPDX-License-Identifier: GPL-3.0-or-later
#include "errorbox.h"
#include "installerdaemonbridge.h"
#include "keyboardpath.h"
#include "keyboardroom.h"

#include <QQmlExtensionPlugin>
#include <qqml.h>

class RayeSetupQmlPlugin : public QQmlExtensionPlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)

public:
    void registerTypes(const char *uri) override
    {
        qmlRegisterType<InstallerDaemonBridge>(uri, 1, 0, "InstallerDaemonBridge");
        qmlRegisterType<ErrorBox>(uri, 1, 0, "ErrorBox");
        qmlRegisterType<KeyboardRoom>(uri, 1, 0, "KeyboardRoom");
        qmlRegisterType<KeyboardPath>(uri, 1, 0, "KeyboardPath");
    }
};

#include "plugin.moc"
