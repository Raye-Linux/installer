// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <QByteArray>
#include <QObject>
#include <QProcess>
#include <QString>
#include <QVariantList>
#include <QVariantMap>

class InstallerDaemonBridge : public QObject
{
    Q_OBJECT

    Q_PROPERTY(bool daemonAvailable READ daemonAvailable NOTIFY daemonAvailableChanged)
    Q_PROPERTY(bool amd64v3Supported READ amd64v3Supported NOTIFY probeDataChanged)
    Q_PROPERTY(int cpuLevel READ cpuLevel NOTIFY probeDataChanged)
    Q_PROPERTY(bool uefiMode READ uefiMode NOTIFY probeDataChanged)
    Q_PROPERTY(QVariantList probedDisks READ probedDisks NOTIFY probeDataChanged)
    Q_PROPERTY(QString preflightVerdict READ preflightVerdict NOTIFY probeDataChanged)
    Q_PROPERTY(QString installStageMessage READ installStageMessage NOTIFY installProgressChanged)

    Q_PROPERTY(QString installStage READ installStage NOTIFY installProgressChanged)
    Q_PROPERTY(QString installPhase READ installPhase NOTIFY installProgressChanged)
    Q_PROPERTY(int installProgress READ installProgress NOTIFY installProgressChanged)
    Q_PROPERTY(qint64 memoryMib READ memoryMib NOTIFY probeDataChanged)
    Q_PROPERTY(bool onAcPower READ onAcPower NOTIFY probeDataChanged)
    Q_PROPERTY(bool probing READ probing NOTIFY probingChanged)
    Q_PROPERTY(bool installing READ installing NOTIFY installingChanged)
    Q_PROPERTY(bool dryRun READ dryRun WRITE setDryRun NOTIFY dryRunChanged)
    Q_PROPERTY(QString lastError READ lastError NOTIFY lastErrorChanged)
    Q_PROPERTY(QString lastErrorCode READ lastErrorCode NOTIFY lastErrorChanged)

public:
    explicit InstallerDaemonBridge(QObject *parent = nullptr);
    ~InstallerDaemonBridge() override;

    bool daemonAvailable() const;
    bool amd64v3Supported() const;
    int cpuLevel() const;
    bool uefiMode() const;
    QVariantList probedDisks() const;
    QString preflightVerdict() const;
    QString installStageMessage() const;

    QString installStage() const;
    QString installPhase() const;
    int installProgress() const;
    qint64 memoryMib() const;
    bool onAcPower() const;
    bool probing() const;
    bool installing() const;
    bool dryRun() const;
    void setDryRun(bool enabled);
    QString lastError() const;
    QString lastErrorCode() const;

    QString daemonPath() const;
    void setDaemonPath(const QString &path);

    Q_INVOKABLE void probe();
    Q_INVOKABLE void startInstall(const QVariantMap &spec);
    Q_INVOKABLE void cancelInstall();
    Q_INVOKABLE void refreshAvailability();

signals:
    void daemonAvailableChanged();
    void probeDataChanged();
    void installProgressChanged();
    void probingChanged();
    void installingChanged();
    void dryRunChanged();
    void lastErrorChanged();
    void probeFinished(bool ok);
    void installEvent(const QString &phase, const QString &stage, int progress, const QString &message);
    void installFinished(bool ok, const QVariantMap &report);

private slots:
    void handleReadyReadStdout();
    void handleProcessFinished(int exitCode, QProcess::ExitStatus status);
    void handleProcessError(QProcess::ProcessError error);

private:
    bool checkBinaryAvailable(const QString &path) const;
    bool ensureDaemonRunning();
    void stopDaemon();
    bool sendJsonCommand(const QVariantMap &payload);
    void processNdjsonLine(const QByteArray &line);
    void handleEventObject(const QVariantMap &eventObj);
    void handleProbeData(const QVariantMap &data);
    void setErrorState(const QString &code, const QString &message);
    void clearErrorState();

    QString m_daemonPath;
    QProcess *m_process = nullptr;
    QByteArray m_stdoutBuffer;
    quint64 m_requestSeq = 0;
    QString m_pendingProbeId;
    QString m_pendingInstallId;

    bool m_daemonAvailable = false;
    bool m_amd64v3Supported = false;
    int m_cpuLevel = -1;
    bool m_uefiMode = false;
    QVariantList m_probedDisks;
    QString m_preflightVerdict;
    QString m_installStageMessage;
    QString m_installStage;
    QString m_installPhase;
    int m_installProgress = 0;
    qint64 m_memoryMib = 0;
    bool m_onAcPower = true;
    bool m_probing = false;
    bool m_installing = false;
    bool m_dryRun = false;
    QString m_lastError;
    QString m_lastErrorCode;
};
