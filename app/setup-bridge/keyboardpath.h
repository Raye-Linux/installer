// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QList>
#include <QObject>
#include <QPointer>
#include <QQmlParserStatus>
#include <QTimer>

#include <QQuickItem>
#include <QQuickWidget>

class QQuickWindow;
class QWidget;

// Tab through all of Setup. Its bars are widgets of one window and each page
// is a window of its own inside it: Tab went round the bars and never into
// the page, so nobody could choose a disk without a mouse.
//
// Put it in a bar; `step` says which page is there. A page reached with the
// keyboard gets the focus; after a click, only a text field the page chose.
class KeyboardPath : public QObject, public QQmlParserStatus
{
    Q_OBJECT
    Q_INTERFACES(QQmlParserStatus)
    Q_PROPERTY(int step READ step WRITE setStep NOTIFY stepChanged)

public:
    explicit KeyboardPath(QObject *parent = nullptr);

    int step() const { return m_step; }
    void setStep(int step);

    void classBegin() override {}
    void componentComplete() override;

Q_SIGNALS:
    void stepChanged();
    // Win+Alt+S: a Shortcut in a bar never hears a key
    void readerAsked();

protected:
    bool eventFilter(QObject *watched, QEvent *event) override;

private:
    // a part of Setup's window: a bar, or the page in front
    struct Part {
        QQuickWidget *bar = nullptr;
        QQuickWindow *window = nullptr;
        int top = 0;
    };

    QWidget *setupWindow() const;
    QList<Part> parts() const;
    bool move(QObject *watched, bool forward);
    void enter(const Part &part, bool forward);
    void handOver();
    void arrive();
    void afterPick();

    int m_step = -1;
    bool m_byKey = false;
    bool m_cameByKey = false; // to the page in front
    int m_looks = 0;
    QTimer m_arrival;
    QTimer m_pick;
    // the bar that waits for the focus, and the button in it
    QPointer<QQuickWidget> m_bar;
    QPointer<QQuickItem> m_stop;
    Qt::FocusReason m_reason = Qt::TabFocusReason;
    int m_waits = 0;
    QTimer m_hand;
};
