// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QObject>

// Calamares opens its own error box over the last page when an install
// fails, and quits as soon as that box is closed: the page with the cause,
// Try again and Save the log could be seen behind it and never used.
class ErrorBox : public QObject
{
    Q_OBJECT

public:
    using QObject::QObject;

    // Hides that box without closing it. False as long as there is none.
    Q_INVOKABLE bool putAway();
};
