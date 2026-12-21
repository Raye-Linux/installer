// SPDX-License-Identifier: GPL-3.0-or-later
// The box Calamares opens when an install fails is put away without the
// "finished" that makes Calamares quit.
#include "errorbox.h"

#include <QDialog>
#include <QSignalSpy>
#include <QTest>

namespace Calamares
{
// same class name as Calamares' own, which is what ErrorBox looks for
class ErrorDialog : public QDialog
{
    Q_OBJECT
};
}

class TestErrorBox : public QObject
{
    Q_OBJECT

private slots:
    void putsTheBoxAwayWithoutFinishingIt()
    {
        QWidget setup;
        setup.show();
        Calamares::ErrorDialog box;
        box.setModal(true);
        box.show();
        QSignalSpy finished(&box, &QDialog::finished);
        ErrorBox errorBox;

        QVERIFY(errorBox.putAway());

        QVERIFY(!box.isVisible());
        QCOMPARE(finished.count(), 0);
        QVERIFY(!QApplication::activeModalWidget());
        QVERIFY(setup.isVisible());
        QVERIFY(!errorBox.putAway());
    }

    void leavesOtherDialogsAlone()
    {
        QDialog other;
        other.show();
        QVERIFY(!ErrorBox().putAway());
        QVERIFY(other.isVisible());
    }
};

QTEST_MAIN(TestErrorBox)
#include "tst_error_box.moc"
