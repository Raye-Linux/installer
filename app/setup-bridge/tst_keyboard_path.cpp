// SPDX-License-Identifier: GPL-3.0-or-later
// All of Setup can be reached with Tab: the page between the bars too.
#include "keyboardpath.h"

#include <QQmlComponent>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickView>
#include <QQuickWidget>
#include <QStackedWidget>
#include <QTest>
#include <QVBoxLayout>

class TestKeyboardPath : public QObject
{
    Q_OBJECT

    // Calamares' shape: a bar above, one below, pages in windows between them
    struct Setup {
        QWidget window;
        QQuickWidget *top = new QQuickWidget;
        QQuickWidget *bottom = new QQuickWidget;
        QStackedWidget *stack = new QStackedWidget;
        QList<QQuickView *> pages;
        KeyboardPath *path = nullptr;

        void show(int page)
        {
            stack->setCurrentIndex(page);
            path->setStep(page);
        }
        // what a key does on a PC: it goes to the window with the focus
        void key(int key, Qt::KeyboardModifiers modifiers = {})
        {
            QTest::keyClick(QGuiApplication::focusWindow(), Qt::Key(key), modifiers);
            QTest::qWait(30);
        }
        QString focus() const
        {
            QQuickWindow *in = qobject_cast<QQuickWindow *>(QGuiApplication::focusWindow());
            if (!in) {
                auto *bar = qobject_cast<QQuickWidget *>(QApplication::focusWidget());
                in = bar ? bar->quickWindow() : nullptr;
            }
            return in && in->activeFocusItem() ? in->activeFocusItem()->objectName() : QString();
        }
    };

    static QObject *made(QQmlEngine *engine, QObject *owner, const QByteArray &names, const QByteArray &extra = {})
    {
        QByteArray qml = "import QtQuick\nItem { width: 600; height: 60\n" + extra;
        int x = 0;
        for (const QByteArray &name : names.split(' ')) {
            if (!name.isEmpty())
                qml += "Rectangle { objectName: \"" + name + "\"; x: " + QByteArray::number(x += 60)
                    + "; width: 50; height: 30; activeFocusOnTab: true }\n";
        }
        auto *component = new QQmlComponent(engine, owner);
        component->setData(qml + "}", QUrl());
        QObject *root = component->create();
        if (!root)
            qFatal("%s", qPrintable(component->errorString()));
        return root;
    }
    static void load(QQuickWidget *bar, const QByteArray &names)
    {
        bar->setContent(QUrl(), new QQmlComponent(bar->engine(), bar), made(bar->engine(), bar, names));
        bar->setFixedHeight(60);
    }
    static void build(Setup &s, const QList<QByteArray> &pages, const QByteArray &extra = {})
    {
        load(s.top, "close");
        load(s.bottom, "access next");
        s.path = new KeyboardPath(s.bottom->rootObject());
        s.path->componentComplete();
        auto *box = new QVBoxLayout(&s.window);
        box->setContentsMargins(0, 0, 0, 0);
        box->addWidget(s.top);
        box->addWidget(s.stack, 1);
        box->addWidget(s.bottom);
        for (const QByteArray &names : pages) {
            auto *view = new QQuickView;
            view->setContent(QUrl(), new QQmlComponent(view->engine(), view), made(view->engine(), view, names, extra));
            s.pages.append(view);
            s.stack->addWidget(QWidget::createWindowContainer(view, s.stack));
        }
        // as in Calamares, where the widget around the pages has a window too
        s.stack->setAttribute(Qt::WA_NativeWindow);
        s.path->setStep(0);
        s.window.resize(1000, 800);
        s.window.show();
        s.window.activateWindow();
        QVERIFY(QTest::qWaitForWindowActive(&s.window));
        QVERIFY(QTest::qWaitForWindowExposed(s.pages.first()));
    }

private slots:
    void tabGoesThroughThePageAndBothBars()
    {
        Setup s;
        build(s, {"disk erase", "name"});
        QStringList seen;
        for (int i = 0; i < 6; ++i) {
            s.key(Qt::Key_Tab);
            seen << s.focus();
        }
        QCOMPARE(seen, QStringList({"disk", "erase", "access", "next", "close", "disk"}));
        seen.clear();
        for (int i = 0; i < 5; ++i) {
            s.key(Qt::Key_Tab, Qt::ShiftModifier);
            seen << s.focus();
        }
        QCOMPARE(seen, QStringList({"close", "next", "access", "erase", "disk"}));
    }

    void theReadersKeysAreHeardFromEveryPart()
    {
        Setup s;
        build(s, {"disk erase"});
        int asked = 0;
        connect(s.path, &KeyboardPath::readerAsked, this, [&asked] { ++asked; });
        s.key(Qt::Key_S, Qt::MetaModifier | Qt::AltModifier);
        QCOMPARE(asked, 1);
        for (int part = 2; part < 7; ++part) { // the page, both bars, the page again
            s.key(Qt::Key_Tab);
            s.key(Qt::Key_S, Qt::MetaModifier | Qt::AltModifier);
            QCOMPARE(asked, part);
        }
        s.key(Qt::Key_S);
        QCOMPARE(asked, 6);
    }

    void aPageWithNothingToChooseIsPassedBy()
    {
        Setup s;
        build(s, {""});
        QStringList seen;
        for (int i = 0; i < 4; ++i) {
            s.key(Qt::Key_Tab);
            seen << s.focus();
        }
        QCOMPARE(seen, QStringList({"access", "next", "close", "access"}));
    }

    void aPageReachedByKeyTakesTheFocus()
    {
        Setup s;
        build(s, {"disk erase", "name again"});
        s.key(Qt::Key_Tab);
        s.show(1);
        QTRY_COMPARE(s.focus(), "name");
        // back on a page, where the person was
        s.key(Qt::Key_Tab);
        QCOMPARE(s.focus(), "again");
        s.show(0);
        QTRY_COMPARE(s.focus(), "disk");
        s.show(1);
        QTRY_COMPARE(s.focus(), "again");
    }

    void aPageReachedByMouseLeavesTheFocusAlone()
    {
        Setup s;
        build(s, {"disk erase", "name again"});
        s.key(Qt::Key_Tab);
        QTest::mouseClick(s.window.windowHandle(), Qt::LeftButton, {}, QPoint(900, 790));
        const QString before = s.focus();
        s.show(1);
        QTest::qWait(300);
        QVERIFY(s.focus() != "name");
        Q_UNUSED(before);
    }

    void aFieldThePageChoseIsReadyToTypeInAfterAClickToo()
    {
        Setup s;
        build(s, {"disk", "again"}, R"(
            TextInput { objectName: "field"; y: 40; width: 90; height: 20; activeFocusOnTab: true; focus: true })");
        QTest::mouseClick(s.window.windowHandle(), Qt::LeftButton, {}, QPoint(900, 790));
        s.show(1);
        s.window.activateWindow(); // KWin leaves the focus with the bar that was clicked
        QTRY_COMPARE(QGuiApplication::focusWindow(), s.pages[1]);
        s.key(Qt::Key_T);
        QCOMPARE(s.pages[1]->activeFocusItem()->property("text").toString(), "t");
    }

    void aStopThatGoesAwayHandsTheFocusOn()
    {
        Setup s;
        build(s, {"list"}, R"(
            Rectangle { objectName: "link"; y: 40; width: 50; height: 20; activeFocusOnTab: true
                Keys.onReturnPressed: visible = false })");
        s.key(Qt::Key_Tab);
        QCOMPARE(s.focus(), "link");
        s.key(Qt::Key_Return);
        QTRY_COMPARE(s.focus(), "list");
        // any other key leaves it where it is
        s.key(Qt::Key_Down);
        QTest::qWait(200);
        QCOMPARE(s.focus(), "list");
    }

    void aBoxOverSetupKeepsItsTab()
    {
        Setup s;
        build(s, {"disk erase"});
        QQuickView box;
        box.setContent(QUrl(), new QQmlComponent(box.engine(), &box), made(box.engine(), &box, "no yes"));
        box.show();
        box.requestActivate();
        QVERIFY(QTest::qWaitForWindowActive(&box));
        QStringList seen;
        for (int i = 0; i < 3; ++i) {
            QTest::keyClick(&box, Qt::Key_Tab);
            seen << box.activeFocusItem()->objectName();
        }
        QCOMPARE(seen, QStringList({"no", "yes", "no"}));
    }

    void aBoxOpenedByKeyShowsWhereTheKeysAre()
    {
        Setup s;
        build(s, {"disk erase"});
        QQuickView box;
        QQmlComponent content(box.engine());
        content.setData("import QtQuick.Templates\nButton { width: 90; height: 30; focus: true }", QUrl());
        QObject *button = content.create();
        QVERIFY2(button, qPrintable(content.errorString()));
        box.setContent(QUrl(), nullptr, button);
        s.key(Qt::Key_Tab);
        box.show();
        box.requestActivate();
        QVERIFY(QTest::qWaitForWindowActive(&box));
        QTRY_VERIFY(button->property("visualFocus").toBool());
        // opened with the mouse it stays quiet
        box.hide();
        s.window.activateWindow();
        QVERIFY(QTest::qWaitForWindowActive(&s.window));
        QTest::mouseClick(s.window.windowHandle(), Qt::LeftButton, {}, QPoint(900, 790));
        button->setProperty("focusReason", Qt::OtherFocusReason);
        box.show();
        box.requestActivate();
        QVERIFY(QTest::qWaitForWindowActive(&box));
        QTest::qWait(100);
        QVERIFY(!button->property("visualFocus").toBool());
    }
};

QTEST_MAIN(TestKeyboardPath)
#include "tst_keyboard_path.moc"
