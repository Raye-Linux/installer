// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QColor>
#include <QObject>
#include <QPointF>
#include <QPointer>
#include <QTimer>

class QQuickItem;
class QQuickWindow;

// The on-screen keyboard covers the lower part of the screen, the buttons
// of Setup included, and KWin can't ask Setup where its text fields are:
// it is an X11 window. While `active`, `wanted` says whether a text field
// is being filled in, on any page, and that page moves up when the
// keyboard would cover the field.
class KeyboardRoom : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool active READ active WRITE setActive NOTIFY activeChanged)
    // what shows under a page that moved up; white otherwise
    Q_PROPERTY(QColor background MEMBER m_background)
    Q_PROPERTY(bool wanted READ wanted NOTIFY wantedChanged)

public:
    explicit KeyboardRoom(QObject *parent = nullptr);
    ~KeyboardRoom() override;

    bool active() const { return m_active; }
    void setActive(bool active);
    bool wanted() const { return m_wanted; }

Q_SIGNALS:
    void activeChanged();
    void wantedChanged();
    // a press on the field in use: the keyboard may have been put away with
    // its own key, which nobody tells Setup
    void askedAgain();

protected:
    bool eventFilter(QObject *watched, QEvent *event) override;

private:
    void follow(QObject *focus);
    void released(const QPointF &at);
    void setWanted(bool wanted);
    void makeRoom();
    void giveBack();

    bool m_active = false;
    bool m_wanted = false;
    // between a press and its release nothing moves: the button under the
    // finger would miss its click
    bool m_down = false;
    QPointF m_pressed;
    QPointer<QQuickWindow> m_pressedIn;
    QColor m_background = Qt::black;
    QPointer<QQuickWindow> m_window;
    QPointer<QQuickItem> m_field;
    QPointer<QQuickItem> m_moved;
    QTimer m_settle;
    int m_looks = 0;
};
