// SPDX-License-Identifier: GPL-3.0-or-later
// The on-screen keyboard comes for a text field, goes for anything else,
// and the field is never under it.
#include "keyboardroom.h"

#include <QQmlComponent>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickView>
#include <QQuickWidget>
#include <QQuickWindow>
#include <QSignalSpy>
#include <QTest>
#include <QVBoxLayout>

class TestKeyboardRoom : public QObject
{
    Q_OBJECT

    // Setup's shape: pages in QQuickWidgets of one window
    struct Setup {
        QWidget window;
        QQuickWidget *page = new QQuickWidget;
        QQuickWidget *bar = new QQuickWidget;
        QQuickItem *item(const char *name) { return page->rootObject()->findChild<QQuickItem *>(name); }
        void press(const char *name)
        {
            QQuickItem *i = item(name);
            const QPoint at = i->mapToScene(QPointF(20, i->height() / 2)).toPoint();
            // through the real window, which is what moves the focus, and
            // with time between press and release, as a finger has
            const QPoint in = page->mapTo(&window, at);
            QTest::mousePress(window.windowHandle(), Qt::LeftButton, {}, in);
            QTest::qWait(30);
            QTest::mouseRelease(window.windowHandle(), Qt::LeftButton, {}, in);
            QCoreApplication::processEvents();
        }
    };

    static void load(QQuickWidget *widget, const QByteArray &qml)
    {
        auto *component = new QQmlComponent(widget->engine(), widget);
        component->setData("import QtQuick\n" + qml, QUrl());
        QObject *root = component->create();
        QVERIFY2(root, qPrintable(component->errorString()));
        widget->setResizeMode(QQuickWidget::SizeRootObjectToView);
        widget->setContent(QUrl(), component, root);
    }

    static void build(Setup &s)
    {
        load(s.page, R"(Item {
            TextInput { objectName: "high"; y: 60; width: 300; height: 30 }
            TextInput { objectName: "low"; y: 560; width: 300; height: 30 }
            TextInput { objectName: "fixed"; y: 100; width: 300; height: 30; readOnly: true }
            Rectangle { objectName: "button"; y: 300; width: 300; height: 30; activeFocusOnTab: true
                MouseArea { anchors.fill: parent; onClicked: parent.forceActiveFocus() } }
            // a password field: the eye sits beside the text, in one frame
            Rectangle { objectName: "secret"; y: 620; width: 300; height: 40
                TextInput { objectName: "word"; x: 10; width: 200; height: 40 }
                Rectangle { objectName: "eye"; x: 260; width: 40; height: 40; property int presses: 0
                    MouseArea { anchors.fill: parent; onClicked: parent.presses++ } } }
            Rectangle { objectName: "go"; x: 320; y: 620; width: 60; height: 40; property int presses: 0
                MouseArea { anchors.fill: parent; onClicked: parent.presses++ } }
            Rectangle { objectName: "nothing"; y: 400; width: 300; height: 30 }
            // the disk page: a list that scrolls, and a field that takes
            // the focus before the page has given it its place
            Flickable { objectName: "list"; x: 400; y: 100; width: 400; height: 500
                clip: true; contentHeight: 900
                TextInput { objectName: "late"; width: 300; height: 30; visible: false
                    onVisibleChanged: { forceActiveFocus(); place.start() }
                    Timer { id: place; interval: 100; onTriggered: parent.y = 800 } } }
        })");
        load(s.bar, "Item {}");
        auto *box = new QVBoxLayout(&s.window);
        box->setContentsMargins(0, 0, 0, 0);
        box->addSpacing(56); // the steps bar
        box->addWidget(s.page, 1);
        box->addWidget(s.bar);
        s.bar->setFixedHeight(60);
        s.window.resize(1000, 800);
        s.window.show();
        s.window.activateWindow();
        QVERIFY(QTest::qWaitForWindowActive(&s.window));
    }

private slots:
    void aTextFieldBringsItAndAButtonPutsItAway()
    {
        Setup s;
        build(s);
        KeyboardRoom room;
        room.setActive(true);
        QVERIFY(!room.wanted());
        s.press("high");
        QTRY_VERIFY(room.wanted());
        QCOMPARE(s.page->rootObject()->y(), 0.0);
        s.press("button");
        QTRY_VERIFY(!room.wanted());
        s.press("fixed");
        QTest::qWait(50);
        QVERIFY(!room.wanted());
    }

    void aFieldLowOnThePageMovesAboveTheMiddle()
    {
        Setup s;
        build(s);
        KeyboardRoom room;
        room.setActive(true);
        s.press("low");
        QTRY_VERIFY(room.wanted());
        QQuickItem *low = s.item("low");
        QVERIFY(low->mapToScene(QPointF(0, low->height())).y() <= s.window.height() / 2);
        // still there while the person types and presses it again
        const qreal y = s.page->rootObject()->y();
        QTest::keyClick(s.window.windowHandle(), Qt::Key_A);
        s.press("low");
        QTest::qWait(50);
        QVERIFY(room.wanted());
        QCOMPARE(s.page->rootObject()->y(), y);
        QCOMPARE(s.page->quickWindow()->color(), QColor(Qt::black));
        s.press("nothing");
        QTRY_VERIFY(!room.wanted());
        QCOMPARE(s.page->rootObject()->y(), 0.0);
    }

    void aButtonBesideAMovedFieldStillGetsItsPress()
    {
        Setup s;
        build(s);
        KeyboardRoom room;
        room.setActive(true);
        s.press("word");
        QTRY_VERIFY(room.wanted());
        QTRY_VERIFY(s.page->rootObject()->y() < 0);
        // the eye belongs to the field: the keyboard stays
        s.press("eye");
        QTest::qWait(50);
        QCOMPARE(s.item("eye")->property("presses").toInt(), 1);
        QVERIFY(room.wanted());
        QVERIFY(s.page->rootObject()->y() < 0);
        // another button puts it away, after it did its own work
        s.press("go");
        QTRY_VERIFY(!room.wanted());
        QCOMPARE(s.item("go")->property("presses").toInt(), 1);
        QCOMPARE(s.page->rootObject()->y(), 0.0);
    }

    void aFieldPlacedAfterItsFocusIsBroughtIntoSight()
    {
        Setup s;
        build(s);
        KeyboardRoom room;
        room.setActive(true);
        QQuickItem *late = s.item("late");
        late->setVisible(true);
        QTRY_VERIFY(room.wanted());
        QTRY_COMPARE(late->y(), 800.0);
        QTest::qWait(1100);
        const qreal top = late->mapToScene(QPointF(0, 0)).y();
        const qreal list = s.item("list")->mapToScene(QPointF(0, 0)).y();
        QVERIFY(top + late->height() <= s.window.height() / 2);
        QVERIFY(top >= list && top + late->height() <= list + 500);
        // and then the person can scroll as they like
        s.item("list")->setProperty("contentY", 0);
        QTest::qWait(400);
        QCOMPARE(s.item("list")->property("contentY").toReal(), 0.0);
    }

    void aPressOnTheFieldAsksAgainAfterItsOwnHideKey()
    {
        Setup s;
        build(s);
        KeyboardRoom room;
        room.setActive(true);
        s.press("high");
        QTRY_VERIFY(room.wanted());
        QSignalSpy again(&room, &KeyboardRoom::askedAgain);
        s.press("high");
        QTRY_VERIFY(again.count() > 0);
        QVERIFY(room.wanted());
        s.press("low");
        QTRY_VERIFY(s.page->rootObject()->y() < 0);
        again.clear();
        s.press("low");
        QTRY_VERIFY(again.count() > 0);
        QVERIFY(room.wanted());
    }

    // The pages Calamares shows are windows inside a widget. With the
    // keyboard up, KWin gives a press's focus to that widget.
    void aPressThatLosesTheFocusToTheWidgetKeepsTheField()
    {
        QWidget window;
        auto *view = new QQuickView;
        QQmlComponent component(view->engine());
        component.setData(R"(import QtQuick
            Item { TextInput { objectName: "word"; y: 560; width: 300; height: 30 }
                // the disk password and its confirmation, side by side
                Row { y: 100; height: 40
                    TextInput { objectName: "first"; width: 300; height: 30 }
                    TextInput { objectName: "next"; width: 300; height: 30 } } })", QUrl());
        view->setContent(QUrl(), &component, component.create());
        view->setResizeMode(QQuickView::SizeRootObjectToView);
        QWidget *around = QWidget::createWindowContainer(view, &window);
        around->setFocusPolicy(Qt::StrongFocus);
        around->setGeometry(0, 60, 1000, 680);
        window.resize(1000, 800);
        window.show();
        QVERIFY(QTest::qWaitForWindowExposed(view));
        auto *word = view->rootObject()->findChild<QQuickItem *>("word");
        KeyboardRoom room;
        room.setActive(true);
        const auto press = [&](const QPointF &on) {
            const QPoint at = word->mapToScene(on).toPoint();
            QTest::mousePress(view, Qt::LeftButton, {}, at);
            window.activateWindow();
            around->setFocus();
            QTest::qWait(30);
            QTest::mouseRelease(view, Qt::LeftButton, {}, at);
        };
        view->requestActivate();
        word->forceActiveFocus();
        QTRY_VERIFY(room.wanted());
        QTRY_VERIFY(view->rootObject()->y() < 0);
        QSignalSpy again(&room, &KeyboardRoom::askedAgain);
        press({20, 10});
        QTRY_VERIFY(again.count() > 0);
        QTest::qWait(100);
        QVERIFY(room.wanted());
        QVERIFY(view->rootObject()->y() < 0);
        QTRY_COMPARE(QGuiApplication::focusObject(), word);
        // another field of the same page
        for (const char *name : {"first", "next", "first"}) {
            auto *other = view->rootObject()->findChild<QQuickItem *>(name);
            press(other->mapToItem(word, QPointF(20, 10)));
            QTRY_COMPARE(QGuiApplication::focusObject(), other);
            QTest::qWait(50);
            QVERIFY(room.wanted());
        }
        press({20, -200});
        QTRY_VERIFY(!room.wanted());
    }

    void enterEndsTheTyping()
    {
        Setup s;
        build(s);
        KeyboardRoom room;
        room.setActive(true);
        s.press("low");
        QTRY_VERIFY(room.wanted());
        QTest::keyClick(s.window.windowHandle(), Qt::Key_Return);
        QTRY_VERIFY(!room.wanted());
        QCOMPARE(s.page->rootObject()->y(), 0.0);
    }

    void turnedOffItTouchesNothing()
    {
        Setup s;
        build(s);
        KeyboardRoom room;
        s.press("low");
        QTest::qWait(50);
        QVERIFY(!room.wanted());
        QCOMPARE(s.page->rootObject()->y(), 0.0);
        room.setActive(true);
        QVERIFY(room.wanted());
        QVERIFY(s.page->rootObject()->y() < 0);
        room.setActive(false);
        QVERIFY(!room.wanted());
        QCOMPARE(s.page->rootObject()->y(), 0.0);
    }
};

QTEST_MAIN(TestKeyboardRoom)
#include "tst_keyboard_room.moc"
