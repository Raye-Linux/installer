// SPDX-License-Identifier: GPL-3.0-or-later
#include "errorbox.h"

#include <QApplication>
#include <QWidget>

bool ErrorBox::putAway()
{
    // the QML tests run without widgets
    if (!qobject_cast<QApplication *>(QCoreApplication::instance()))
        return false;
    const QWidgetList windows = QApplication::topLevelWidgets();
    for (QWidget *window : windows) {
        if (window->isVisible() && window->inherits("Calamares::ErrorDialog")) {
            // hide() and not close(): closing is what makes Calamares quit
            window->hide();
            return true;
        }
    }
    return false;
}
