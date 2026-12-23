// SPDX-License-Identifier: GPL-3.0-or-later
#include "keyboardroom.h"

#include <QGuiApplication>
#include <QInputMethodQueryEvent>
#include <QKeyEvent>
#include <QMouseEvent>
#include <QQuickItem>
#include <QQuickRenderControl>
#include <QQuickWidget>
#include <QQuickWindow>

namespace
{
// The keyboard takes less than half of any screen: a field above the
// middle stays in sight.
constexpr qreal FreePart = 0.5;
// room kept around the text for the frame of its field
constexpr int Frame = 16;
// A page may focus a field before it has given it its place.
constexpr int SettleLook = 150;
constexpr int SettleLooks = 6;

// A page of Setup is a widget with a window of its own that nobody sees:
// Qt names the widget as the one in focus, the field is in that window.
QQuickWindow *windowOf(QObject *focus)
{
    if (auto *page = qobject_cast<QQuickWidget *>(focus))
        return page->quickWindow();
    auto *item = qobject_cast<QQuickItem *>(focus);
    return item ? item->window() : nullptr;
}

// A press reaches the page's unseen window as well, with other coordinates.
bool onScreen(QObject *watched)
{
    auto *page = qobject_cast<QQuickWindow *>(watched);
    return watched->isWindowType() && !(page && QQuickRenderControl::renderWindowFor(page));
}

bool takesText(QQuickItem *item)
{
    if (!(item->flags() & QQuickItem::ItemAcceptsInputMethod))
        return false;
    QInputMethodQueryEvent query(Qt::ImEnabled | Qt::ImReadOnly);
    QCoreApplication::sendEvent(item, &query);
    return query.value(Qt::ImEnabled).toBool() && !query.value(Qt::ImReadOnly).toBool();
}

QQuickItem *textField(QObject *focus)
{
    auto *item = qobject_cast<QQuickItem *>(focus);
    const QQuickWindow *window = windowOf(focus);
    if (!item && window)
        item = window->activeFocusItem();
    return item && takesText(item) ? item : nullptr;
}

// The window on the screen that shows this item, and where the item's own
// (off-screen, for the pages) window sits in it.
QWindow *shownIn(const QQuickItem *item, QPoint *offset)
{
    QWindow *real = QQuickRenderControl::renderWindowFor(item->window(), offset);
    return real ? real : item->window();
}

// A field with its frame and what else is in it, the eye of a password.
const QQuickItem *frameOf(const QQuickItem *field)
{
    const QQuickItem *parent = field->parentItem();
    if (!parent || parent->height() > 2 * field->height() + Frame || parent->height() < field->height())
        return field;
    // a row of fields is no frame
    const QList<QQuickItem *> beside = parent->childItems();
    for (const QQuickItem *item : beside) {
        if (item != field && item->flags().testFlag(QQuickItem::ItemAcceptsInputMethod))
            return field;
    }
    return parent;
}

bool holds(const QQuickItem *item, const QPointF &at, int around)
{
    QPoint offset;
    const QWindow *window = shownIn(item, &offset);
    const QPointF local = item->mapFromScene(window->mapFromGlobal(at) - offset);
    return QRectF(0, 0, item->width(), item->height()).adjusted(-around, -around, around, around).contains(local);
}

// A press may give the focus to the widget around a page's window instead
// of the page. KWin does that while the keyboard is up.
bool aroundThePage(QObject *focus)
{
    return focus && focus->inherits("QWindowContainer");
}

QQuickItem *fieldAt(QQuickItem *item, const QPointF &at)
{
    if (!item->isVisible() || !item->isEnabled())
        return nullptr;
    if (takesText(item) && holds(item, at, 0))
        return item;
    const QList<QQuickItem *> children = item->childItems();
    for (QQuickItem *child : children) {
        if (QQuickItem *field = fieldAt(child, at))
            return field;
    }
    return nullptr;
}

bool pressAt(QEvent *event, QPointF *at)
{
    if (event->type() != QEvent::MouseButtonPress && event->type() != QEvent::TouchBegin)
        return false;
    const auto *press = static_cast<QPointerEvent *>(event);
    if (press->points().isEmpty())
        return false;
    *at = press->points().constFirst().globalPosition();
    return true;
}

bool isRelease(QEvent *event)
{
    return event->type() == QEvent::MouseButtonRelease || event->type() == QEvent::TouchEnd
        || event->type() == QEvent::TouchCancel;
}

void scrollTo(QQuickItem *list, const QQuickItem *field)
{
    const auto *content = list->property("contentItem").value<QQuickItem *>();
    if (!content)
        return;
    const qreal top = field->mapToItem(content, QPointF(0, 0)).y() - Frame;
    const qreal bottom = top + field->height() + 2 * Frame;
    const qreal shown = list->property("contentY").toReal();
    const qreal last = qMax(0.0, list->property("contentHeight").toReal() - list->height());
    qreal wanted = shown;
    if (bottom > shown + list->height())
        wanted = bottom - list->height();
    if (top < wanted)
        wanted = top;
    wanted = qBound(0.0, wanted, last);
    if (!qFuzzyCompare(1 + wanted, 1 + shown))
        list->setProperty("contentY", wanted);
}
}

KeyboardRoom::KeyboardRoom(QObject *parent)
    : QObject(parent)
{
    m_settle.setInterval(SettleLook);
    connect(&m_settle, &QTimer::timeout, this, [this] {
        if (++m_looks >= SettleLooks || !m_field || !m_wanted)
            m_settle.stop();
        if (m_field && m_wanted)
            makeRoom();
    });
}

KeyboardRoom::~KeyboardRoom()
{
    giveBack();
}

void KeyboardRoom::setActive(bool active)
{
    if (m_active == active)
        return;
    m_active = active;
    if (active) {
        qGuiApp->installEventFilter(this);
        connect(qGuiApp, &QGuiApplication::focusObjectChanged, this, &KeyboardRoom::follow);
        follow(QGuiApplication::focusObject());
    } else {
        qGuiApp->removeEventFilter(this);
        disconnect(qGuiApp, nullptr, this, nullptr);
        follow(nullptr);
    }
    Q_EMIT activeChanged();
}

void KeyboardRoom::follow(QObject *focus)
{
    if (m_active && (m_down || (m_field && aroundThePage(focus))))
        return;
    QQuickWindow *window = m_active ? windowOf(focus) : nullptr;
    if (window != m_window) {
        if (m_window)
            disconnect(m_window, nullptr, this, nullptr);
        m_window = window;
        if (window)
            connect(window, &QQuickWindow::activeFocusItemChanged, this,
                    [this] { follow(QGuiApplication::focusObject()); });
    }
    QQuickItem *field = textField(focus);
    if (field != m_field)
        giveBack();
    m_field = field;
    if (field) {
        makeRoom();
        m_looks = 0;
        m_settle.start();
    }
    setWanted(field);
}

void KeyboardRoom::setWanted(bool wanted)
{
    if (m_wanted == wanted)
        return;
    m_wanted = wanted;
    Q_EMIT wantedChanged();
}

bool KeyboardRoom::eventFilter(QObject *watched, QEvent *event)
{
    if (event->type() == QEvent::KeyPress && m_field) {
        const int key = static_cast<QKeyEvent *>(event)->key();
        if (key == Qt::Key_Return || key == Qt::Key_Enter) {
            giveBack();
            setWanted(false);
        }
    } else if (QPointF at; pressAt(event, &at) && onScreen(watched)) {
        m_down = true;
        m_pressed = at;
        m_pressedIn = qobject_cast<QQuickWindow *>(watched);
    } else if (m_down && isRelease(event) && onScreen(watched)) {
        // after the release did its work: it may move the focus
        QMetaObject::invokeMethod(this, [this, at = m_pressed] { released(at); }, Qt::QueuedConnection);
    }
    return QObject::eventFilter(watched, event);
}

void KeyboardRoom::released(const QPointF &at)
{
    m_down = false;
    if (!m_active)
        return;
    QObject *focus = QGuiApplication::focusObject();
    if (aroundThePage(focus) && m_pressedIn) {
        QQuickItem *field = fieldAt(m_pressedIn->contentItem(), at);
        if (!field && m_field && m_field->window() == m_pressedIn && holds(frameOf(m_field), at, Frame))
            field = m_field;
        if (field) {
            m_pressedIn->requestActivate();
            field->forceActiveFocus();
            focus = field;
        }
    }
    QQuickItem *field = textField(focus);
    if (field && (field != m_field || holds(frameOf(field), at, Frame))) {
        const bool same = m_wanted && field == m_field;
        follow(focus);
        if (same)
            Q_EMIT askedAgain();
        return;
    }
    giveBack();
    setWanted(false);
}

void KeyboardRoom::makeRoom()
{
    if (!m_field || !m_field->window())
        return;
    for (QQuickItem *list = m_field->parentItem(); list; list = list->parentItem()) {
        if (list->inherits("QQuickFlickable"))
            scrollTo(list, m_field);
    }
    QPoint offset;
    const QWindow *window = shownIn(m_field, &offset);
    const qreal moved = m_moved ? m_moved->y() : 0;
    const qreal bottom = m_field->mapToScene(QPointF(0, m_field->height())).y() - moved + offset.y() + Frame;
    const int over = qRound(bottom - window->height() * FreePart);
    if (over <= 0 && !m_moved)
        return;
    if (!m_moved) {
        QQuickItem *page = m_field;
        while (page->parentItem() && page->parentItem() != m_field->window()->contentItem())
            page = page->parentItem();
        m_moved = page;
        m_field->window()->setColor(m_background);
    }
    m_moved->setY(-qMax(0, over));
}

void KeyboardRoom::giveBack()
{
    if (m_moved)
        m_moved->setY(0);
    m_moved = nullptr;
}
