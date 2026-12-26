// SPDX-License-Identifier: GPL-3.0-or-later
#include "keyboardpath.h"

#include <QAccessible>
#include <QApplication>
#include <QKeyEvent>
#include <QQuickItem>
#include <QQuickWidget>
#include <QQuickWindow>
#include <algorithm>

namespace
{
// A page is made when its step comes: look for it for a second.
constexpr int ArrivalLook = 100;
constexpr int ArrivalLooks = 10;
constexpr int HandLook = 5;
constexpr int HandLooks = 60;

QQuickItem *firstStop(const QQuickWindow *window, bool forward)
{
    QQuickItem *root = window->contentItem();
    QQuickItem *stop = root->nextItemInFocusChain(forward);
    return stop && stop != root && stop->isVisible() && stop->isEnabled() ? stop : nullptr;
}

// A page's window may sit in windows of the widgets around it.
bool isInside(const QWindow *window, const QWindow *setup)
{
    for (const QWindow *around = window->parent(); around; around = around->parent()) {
        if (around == setup)
            return true;
    }
    return false;
}

// The stop that has the focus, not a page or a box around it.
QQuickItem *current(const QQuickWindow *window)
{
    QQuickItem *item = window->activeFocusItem();
    return item && item != window->contentItem() ? item : nullptr;
}

// A control forgets it was reached by key when its window becomes the
// active one, and with that the ring around it.
void showStop(const QQuickWindow *window)
{
    QQuickItem *stop = window ? current(window) : nullptr;
    if (stop && stop->property("focusReason").isValid())
        stop->setProperty("focusReason", Qt::TabFocusReason);
}
}

KeyboardPath::KeyboardPath(QObject *parent)
    : QObject(parent)
{
    m_arrival.setInterval(ArrivalLook);
    connect(&m_arrival, &QTimer::timeout, this, &KeyboardPath::arrive);
    m_pick.setInterval(ArrivalLook);
    m_pick.setSingleShot(true);
    connect(&m_pick, &QTimer::timeout, this, &KeyboardPath::afterPick);
    m_hand.setInterval(HandLook);
    connect(&m_hand, &QTimer::timeout, this, &KeyboardPath::handOver);
}

void KeyboardPath::componentComplete()
{
    qApp->installEventFilter(this);
}

void KeyboardPath::setStep(int step)
{
    if (m_step == step)
        return;
    m_step = step;
    m_cameByKey = m_byKey;
    m_looks = 0;
    m_arrival.start();
    Q_EMIT stepChanged();
}

QWidget *KeyboardPath::setupWindow() const
{
    const auto *item = qobject_cast<QQuickItem *>(parent());
    if (!item || !item->window())
        return nullptr;
    const QWidgetList widgets = QApplication::allWidgets();
    for (QWidget *widget : widgets) {
        const auto *bar = qobject_cast<QQuickWidget *>(widget);
        if (bar && bar->quickWindow() == item->window())
            return widget->window();
    }
    return nullptr;
}

QList<KeyboardPath::Part> KeyboardPath::parts() const
{
    QList<Part> found;
    const QWidget *setup = setupWindow();
    if (!setup)
        return found;
    const auto bars = setup->findChildren<QQuickWidget *>();
    for (QQuickWidget *bar : bars) {
        if (bar->isVisible())
            found.append({bar, bar->quickWindow(), bar->mapToGlobal(QPoint(0, 0)).y()});
    }
    const QWindowList windows = QGuiApplication::allWindows();
    for (QWindow *window : windows) {
        auto *page = qobject_cast<QQuickWindow *>(window);
        if (page && page->isVisible() && isInside(page, setup->windowHandle()))
            found.append({nullptr, page, page->mapToGlobal(QPoint(0, 0)).y()});
    }
    std::sort(found.begin(), found.end(), [](const Part &a, const Part &b) { return a.top < b.top; });
    return found;
}

bool KeyboardPath::eventFilter(QObject *watched, QEvent *event)
{
    if (event->type() == QEvent::MouseButtonPress || event->type() == QEvent::TouchBegin) {
        m_byKey = false;
    } else if (event->type() == QEvent::KeyPress && watched->isWindowType()) {
        const auto *press = static_cast<QKeyEvent *>(event);
        m_byKey = true;
        if (press->key() == Qt::Key_S && press->modifiers() == (Qt::MetaModifier | Qt::AltModifier)) {
            if (!press->isAutoRepeat())
                Q_EMIT readerAsked();
            return true;
        }
        const bool plain = !(press->modifiers() & ~Qt::ShiftModifier);
        const bool back = press->key() == Qt::Key_Backtab
            || (press->key() == Qt::Key_Tab && press->modifiers() & Qt::ShiftModifier);
        if (plain && (back || press->key() == Qt::Key_Tab) && move(watched, !back))
            return true;
        m_pick.start();
    } else if (event->type() == QEvent::FocusIn && m_byKey) {
        const auto *bar = qobject_cast<QQuickWidget *>(watched);
        const QPointer<QQuickWindow> window = bar ? bar->quickWindow() : qobject_cast<QQuickWindow *>(watched);
        if (window)
            QTimer::singleShot(0, this, [window] { showStop(window); });
    }
    return QObject::eventFilter(watched, event);
}

bool KeyboardPath::move(QObject *watched, bool forward)
{
    const QList<Part> all = parts();
    if (all.isEmpty())
        return false;
    const auto *setup = setupWindow();
    QQuickWindow *here = qobject_cast<QQuickWindow *>(watched);
    if (!here && watched == setup->windowHandle()) {
        const auto *bar = qobject_cast<QQuickWidget *>(QApplication::focusWidget());
        here = bar ? bar->quickWindow() : nullptr;
    } else if (!here || !isInside(here, setup->windowHandle())) {
        return false; // a box over Setup keeps its keys
    }

    const auto at = std::find_if(all.cbegin(), all.cend(), [here](const Part &p) { return p.window == here; });
    QQuickItem *stop = at != all.cend() ? current(here) : nullptr;
    if (stop) {
        QQuickItem *next = stop->nextItemInFocusChain(forward);
        if (next && next != firstStop(here, forward) && next != here->contentItem())
            return false; // stays in this part: Qt moves it
    }
    // nothing has the focus yet: the page comes first
    qsizetype i = at - all.cbegin();
    const qsizetype count = all.size();
    if (!stop) {
        const auto page = std::find_if(all.cbegin(), all.cend(), [](const Part &p) { return !p.bar; });
        i = page != all.cend() ? page - all.cbegin() : 0;
        i = (i + (forward ? count - 1 : 1)) % count;
    }
    for (qsizetype step = 0; step < count; ++step) {
        i = (i + (forward ? 1 : count - 1)) % count;
        if (firstStop(all[i].window, forward)) {
            enter(all[i], forward);
            return true;
        }
    }
    return false;
}

void KeyboardPath::enter(const Part &part, bool forward)
{
    QQuickItem *stop = firstStop(part.window, forward);
    if (!stop)
        return;
    m_reason = forward ? Qt::TabFocusReason : Qt::BacktabFocusReason;
    m_stop = stop;
    m_bar = part.bar;
    if (!part.bar) {
        part.window->requestActivate();
        stop->forceActiveFocus(m_reason);
        return;
    }
    // a bar only hears about the focus once its window is the active one,
    // and the display server takes its time over that
    part.bar->window()->activateWindow();
    m_waits = 0;
    m_hand.start();
}

void KeyboardPath::handOver()
{
    if (!m_bar || !m_stop) {
        m_hand.stop();
        return;
    }
    if (QGuiApplication::focusWindow() != m_bar->window()->windowHandle() && ++m_waits < HandLooks)
        return;
    m_hand.stop();
    m_bar->clearFocus();
    m_bar->setFocus(m_reason);
    m_stop->forceActiveFocus(m_reason);
    // from one bar to the other nothing tells the screen reader
    QAccessibleEvent told(m_stop.data(), QAccessible::Focus);
    QAccessible::updateAccessibility(&told);
}

// A key may swap a list for another, or take away the link it was on.
void KeyboardPath::afterPick()
{
    const auto *window = qobject_cast<QQuickWindow *>(QGuiApplication::focusWindow());
    const QList<Part> all = parts();
    for (const Part &part : all) {
        if (part.bar || part.window != window)
            continue;
        const QQuickItem *stop = current(window);
        if (!stop || !stop->isVisible() || !stop->isEnabled())
            enter(part, true);
        return;
    }
}

void KeyboardPath::arrive()
{
    if (++m_looks >= ArrivalLooks)
        m_arrival.stop();
    const QList<Part> all = parts();
    for (const Part &part : all) {
        if (part.bar || !firstStop(part.window, true))
            continue;
        m_arrival.stop();
        // a page that chose its own field keeps it
        QQuickItem *chosen = part.window->contentItem()->scopedFocusItem();
        while (chosen && chosen->isFocusScope() && chosen->scopedFocusItem())
            chosen = chosen->scopedFocusItem();
        const bool ready = chosen && chosen->activeFocusOnTab() && chosen->isVisible() && chosen->isEnabled();
        // after a click only a text field gets the focus, to type in at once
        if (ready && (m_cameByKey || chosen->flags().testFlag(QQuickItem::ItemAcceptsInputMethod))) {
            part.window->requestActivate();
            chosen->forceActiveFocus(m_cameByKey ? Qt::TabFocusReason : Qt::OtherFocusReason);
        } else if (m_cameByKey) {
            enter(part, true);
        }
        return;
    }
}
