// SPDX-License-Identifier: GPL-3.0-or-later
#include "installerdaemonbridge.h"

#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonParseError>

namespace {

constexpr int kMaxStdoutBufferBytes = 2 * 1024 * 1024;
constexpr char kDefaultDaemonPath[] = "/usr/libexec/raye-installer-daemon";

QString parseFilesystemKind(const QJsonValue &val)
{
    if (val.isString()) {
        return val.toString();
    }
    if (val.isObject()) {
        const QJsonObject obj = val.toObject();
        if (obj.contains(QStringLiteral("other"))) {
            return obj.value(QStringLiteral("other")).toString();
        }
    }
    return QStringLiteral("unknown");
}

qint64 partitionSizeBytes(qint64 startSector, qint64 endSector, qint64 sectorSize)
{
    if (sectorSize <= 0 || endSector < startSector) {
        return 0;
    }
    return (endSector - startSector + 1) * sectorSize;
}

} // namespace

InstallerDaemonBridge::InstallerDaemonBridge(QObject *parent)
    : QObject(parent)
    , m_daemonPath(qEnvironmentVariable("RAYE_INSTALLER_DAEMON", QString::fromLatin1(kDefaultDaemonPath)))
{
    m_daemonAvailable = checkBinaryAvailable(m_daemonPath);
}

InstallerDaemonBridge::~InstallerDaemonBridge()
{
    stopDaemon();
}

bool InstallerDaemonBridge::daemonAvailable() const
{
    return m_daemonAvailable;
}

bool InstallerDaemonBridge::amd64v3Supported() const
{
    return m_amd64v3Supported;
}

int InstallerDaemonBridge::cpuLevel() const
{
    return m_cpuLevel;
}

bool InstallerDaemonBridge::uefiMode() const
{
    return m_uefiMode;
}

QVariantList InstallerDaemonBridge::probedDisks() const
{
    return m_probedDisks;
}

QString InstallerDaemonBridge::preflightVerdict() const
{
    return m_preflightVerdict;
}

QString InstallerDaemonBridge::installStageMessage() const
{
    return m_installStageMessage;
}

QString InstallerDaemonBridge::installStage() const
{
    return m_installStage;
}

QString InstallerDaemonBridge::installPhase() const
{
    return m_installPhase;
}

int InstallerDaemonBridge::installProgress() const
{
    return m_installProgress;
}

qint64 InstallerDaemonBridge::memoryMib() const
{
    return m_memoryMib;
}

bool InstallerDaemonBridge::onAcPower() const
{
    return m_onAcPower;
}

bool InstallerDaemonBridge::probing() const
{
    return m_probing;
}

bool InstallerDaemonBridge::installing() const
{
    return m_installing;
}

bool InstallerDaemonBridge::dryRun() const
{
    return m_dryRun;
}

void InstallerDaemonBridge::setDryRun(bool enabled)
{
    if (m_dryRun == enabled) {
        return;
    }
    stopDaemon();
    m_dryRun = enabled;
    emit dryRunChanged();
}

QString InstallerDaemonBridge::lastError() const
{
    return m_lastError;
}

QString InstallerDaemonBridge::lastErrorCode() const
{
    return m_lastErrorCode;
}

QString InstallerDaemonBridge::daemonPath() const
{
    return m_daemonPath;
}

void InstallerDaemonBridge::setDaemonPath(const QString &path)
{
    if (m_daemonPath == path) {
        refreshAvailability();
        return;
    }
    stopDaemon();
    m_daemonPath = path;
    refreshAvailability();
}

void InstallerDaemonBridge::refreshAvailability()
{
    const bool available = checkBinaryAvailable(m_daemonPath);
    if (available != m_daemonAvailable) {
        m_daemonAvailable = available;
        emit daemonAvailableChanged();
    }
}

bool InstallerDaemonBridge::checkBinaryAvailable(const QString &path) const
{
    if (path.isEmpty()) {
        return false;
    }
    const QFileInfo info(path);
    return info.exists() && info.isFile() && info.isExecutable();
}

bool InstallerDaemonBridge::ensureDaemonRunning()
{
    refreshAvailability();
    if (!m_daemonAvailable) {
        return false;
    }
    if (m_process && m_process->state() != QProcess::NotRunning) {
        return true;
    }

    stopDaemon();

    m_process = new QProcess(this);
    m_process->setProcessChannelMode(QProcess::SeparateChannels);
    connect(m_process, &QProcess::readyReadStandardOutput,
            this, &InstallerDaemonBridge::handleReadyReadStdout);
    connect(m_process, &QProcess::finished,
            this, &InstallerDaemonBridge::handleProcessFinished);
    connect(m_process, &QProcess::errorOccurred,
            this, &InstallerDaemonBridge::handleProcessError);

    QStringList args;
    if (m_dryRun) {
        args.append(QStringLiteral("--dry-run"));
    }
    args.append(QStringLiteral("serve"));

    m_process->start(m_daemonPath, args, QIODevice::ReadWrite);
    if (!m_process->waitForStarted(3000)) {
        const QString err = m_process->errorString();
        stopDaemon();
        setErrorState(QStringLiteral("daemon-start-failed"), err);
        return false;
    }
    return true;
}

void InstallerDaemonBridge::stopDaemon()
{
    if (!m_process) {
        return;
    }
    QProcess *proc = m_process;
    m_process = nullptr;
    m_stdoutBuffer.clear();

    proc->disconnect(this);
    if (proc->state() != QProcess::NotRunning) {
        proc->closeWriteChannel();
        if (!proc->waitForFinished(300)) {
            proc->terminate();
            if (!proc->waitForFinished(300)) {
                proc->kill();
                proc->waitForFinished(200);
            }
        }
    }
    proc->deleteLater();
}

bool InstallerDaemonBridge::sendJsonCommand(const QVariantMap &payload)
{
    if (!m_process || m_process->state() != QProcess::Running) {
        return false;
    }
    const QJsonDocument doc = QJsonDocument::fromVariant(payload);
    QByteArray line = doc.toJson(QJsonDocument::Compact);
    line.append('\n');
    const qint64 written = m_process->write(line);
    return written == line.size();
}

void InstallerDaemonBridge::probe()
{
    clearErrorState();
    if (!ensureDaemonRunning()) {
        emit probeFinished(false);
        return;
    }

    const QString reqId = QStringLiteral("probe-%1").arg(++m_requestSeq);
    m_pendingProbeId = reqId;
    if (!m_probing) {
        m_probing = true;
        emit probingChanged();
    }

    QVariantMap req;
    req.insert(QStringLiteral("id"), reqId);
    req.insert(QStringLiteral("cmd"), QStringLiteral("probe"));
    if (!sendJsonCommand(req)) {
        m_pendingProbeId.clear();
        m_probing = false;
        emit probingChanged();
        setErrorState(QStringLiteral("ipc-write-failed"),
                      QStringLiteral("Failed to write probe command to raye-installer-daemon"));
        emit probeFinished(false);
    }
}

void InstallerDaemonBridge::startInstall(const QVariantMap &spec)
{
    clearErrorState();
    if (!ensureDaemonRunning()) {
        emit installFinished(false, QVariantMap{});
        return;
    }

    const QString reqId = QStringLiteral("install-%1").arg(++m_requestSeq);
    m_pendingInstallId = reqId;
    m_installPhase = QStringLiteral("installing");
    m_installStage.clear();
    m_installProgress = 0;
    m_installStageMessage.clear();
    emit installProgressChanged();

    if (!m_installing) {
        m_installing = true;
        emit installingChanged();
    }

    QVariantMap req;
    req.insert(QStringLiteral("id"), reqId);
    req.insert(QStringLiteral("cmd"), QStringLiteral("install"));
    req.insert(QStringLiteral("spec"), spec);
    if (!sendJsonCommand(req)) {
        m_pendingInstallId.clear();
        m_installing = false;
        emit installingChanged();
        setErrorState(QStringLiteral("ipc-write-failed"),
                      QStringLiteral("Failed to write install command to raye-installer-daemon"));
        emit installFinished(false, QVariantMap{});
    }
}

void InstallerDaemonBridge::cancelInstall()
{
    if (!m_process || m_process->state() != QProcess::Running) {
        return;
    }
    QVariantMap req;
    req.insert(QStringLiteral("id"), QStringLiteral("cancel-%1").arg(++m_requestSeq));
    req.insert(QStringLiteral("cmd"), QStringLiteral("cancel"));
    sendJsonCommand(req);
}

void InstallerDaemonBridge::handleReadyReadStdout()
{
    if (!m_process) {
        return;
    }
    m_stdoutBuffer.append(m_process->readAllStandardOutput());
    if (m_stdoutBuffer.size() > kMaxStdoutBufferBytes) {
        m_stdoutBuffer.clear();
        setErrorState(QStringLiteral("ipc-buffer-overflow"),
                      QStringLiteral("Daemon stdout exceeded maximum NDJSON line buffer"));
        return;
    }

    int nl = -1;
    while ((nl = m_stdoutBuffer.indexOf('\n')) >= 0) {
        const QByteArray line = m_stdoutBuffer.left(nl).trimmed();
        m_stdoutBuffer.remove(0, nl + 1);
        if (!line.isEmpty()) {
            processNdjsonLine(line);
        }
    }
}

void InstallerDaemonBridge::processNdjsonLine(const QByteArray &line)
{
    QJsonParseError parseError{};
    const QJsonDocument doc = QJsonDocument::fromJson(line, &parseError);
    if (parseError.error != QJsonParseError::NoError || !doc.isObject()) {
        return;
    }

    const QJsonObject obj = doc.object();
    const QString msgType = obj.value(QStringLiteral("type")).toString();
    const QString reqId = obj.value(QStringLiteral("id")).toString();

    if (msgType == QStringLiteral("event")) {
        const QJsonObject ev = obj.value(QStringLiteral("event")).toObject();
        handleEventObject(ev.toVariantMap());
        return;
    }

    if (msgType != QStringLiteral("response")) {
        return;
    }

    const QString status = obj.value(QStringLiteral("status")).toString();
    if (status == QStringLiteral("ok-probe")) {
        handleProbeData(obj.value(QStringLiteral("data")).toObject().toVariantMap());
        if (m_pendingProbeId == reqId || m_probing) {
            m_pendingProbeId.clear();
            if (m_probing) {
                m_probing = false;
                emit probingChanged();
            }
            emit probeFinished(true);
        }
        return;
    }

    if (status == QStringLiteral("ok-install")) {
        m_pendingInstallId.clear();
        m_installPhase = QStringLiteral("completed");
        m_installProgress = 100;
        emit installProgressChanged();
        if (m_installing) {
            m_installing = false;
            emit installingChanged();
        }
        emit installFinished(true, obj.value(QStringLiteral("report")).toObject().toVariantMap());
        return;
    }

    if (status == QStringLiteral("error")) {
        const QString code = obj.value(QStringLiteral("code")).toString();
        const QString message = obj.value(QStringLiteral("message")).toString();
        setErrorState(code, message);

        if (!m_pendingProbeId.isEmpty() && (reqId.isEmpty() || reqId == m_pendingProbeId)) {
            m_pendingProbeId.clear();
            if (m_probing) {
                m_probing = false;
                emit probingChanged();
            }
            emit probeFinished(false);
        }
        if (!m_pendingInstallId.isEmpty() && (reqId.isEmpty() || reqId == m_pendingInstallId)) {
            m_pendingInstallId.clear();
            m_installPhase = QStringLiteral("failed");
            emit installProgressChanged();
            if (m_installing) {
                m_installing = false;
                emit installingChanged();
            }
            emit installFinished(false, obj.toVariantMap());
        }
    }
}

void InstallerDaemonBridge::handleEventObject(const QVariantMap &eventObj)
{
    m_installPhase = eventObj.value(QStringLiteral("phase")).toString();
    m_installStage = eventObj.value(QStringLiteral("stage")).toString();
    m_installProgress = eventObj.value(QStringLiteral("percent")).toInt();
    m_installStageMessage = eventObj.value(QStringLiteral("message")).toString();

    emit installProgressChanged();
    emit installEvent(m_installPhase, m_installStage, m_installProgress, m_installStageMessage);
}

void InstallerDaemonBridge::handleProbeData(const QVariantMap &data)
{
    const QJsonObject root = QJsonObject::fromVariantMap(data);
    const QJsonObject preflight = root.value(QStringLiteral("preflight")).toObject();
    const QJsonObject cpu = preflight.value(QStringLiteral("cpu")).toObject();

    m_cpuLevel = cpu.contains(QStringLiteral("level"))
        ? cpu.value(QStringLiteral("level")).toInt(-1)
        : -1;
    m_preflightVerdict = cpu.value(QStringLiteral("verdict")).toString();
    m_amd64v3Supported = preflight.value(QStringLiteral("amd64v3_supported")).toBool(false);
    m_uefiMode = preflight.value(QStringLiteral("firmware")).toString().compare(
                     QStringLiteral("uefi"), Qt::CaseInsensitive) == 0;
    m_memoryMib = preflight.value(QStringLiteral("memory_mib")).toVariant().toLongLong();
    m_onAcPower = preflight.value(QStringLiteral("on_ac_power")).toBool(true);

    QVariantList parsedDisks;
    const QJsonArray disksArr = root.value(QStringLiteral("disks")).toArray();
    parsedDisks.reserve(disksArr.size());

    for (const QJsonValue &entryVal : disksArr) {
        const QJsonObject entry = entryVal.toObject();
        const QJsonObject info = entry.value(QStringLiteral("info")).toObject();
        const qint64 sectorSize = info.value(QStringLiteral("sector_size")).toVariant().toLongLong();

        QVariantList parsedParts;
        const QJsonArray partsArr = info.value(QStringLiteral("partitions")).toArray();
        parsedParts.reserve(partsArr.size());
        for (const QJsonValue &partVal : partsArr) {
            const QJsonObject part = partVal.toObject();
            const qint64 startSector = part.value(QStringLiteral("start_sector")).toVariant().toLongLong();
            const qint64 endSector = part.value(QStringLiteral("end_sector")).toVariant().toLongLong();

            QVariantMap partMap;
            partMap.insert(QStringLiteral("number"), part.value(QStringLiteral("number")).toInt());
            partMap.insert(QStringLiteral("path"), part.value(QStringLiteral("path")).toString());
            partMap.insert(QStringLiteral("startSector"), startSector);
            partMap.insert(QStringLiteral("endSector"), endSector);
            partMap.insert(QStringLiteral("sizeBytes"), partitionSizeBytes(startSector, endSector, sectorSize));
            partMap.insert(QStringLiteral("partType"), part.value(QStringLiteral("part_type")).toString());
            partMap.insert(QStringLiteral("filesystem"),
                           parseFilesystemKind(part.value(QStringLiteral("filesystem"))));
            partMap.insert(QStringLiteral("label"), part.value(QStringLiteral("label")).toString());
            parsedParts.append(partMap);
        }

        QVariantMap diskMap;
        diskMap.insert(QStringLiteral("path"), info.value(QStringLiteral("path")).toString());
        diskMap.insert(QStringLiteral("model"), info.value(QStringLiteral("model")).toString());
        diskMap.insert(QStringLiteral("sizeBytes"), info.value(QStringLiteral("size_bytes")).toVariant().toLongLong());
        diskMap.insert(QStringLiteral("sectorSize"), sectorSize);
        diskMap.insert(QStringLiteral("table"), info.value(QStringLiteral("table")).toString());
        diskMap.insert(QStringLiteral("isLiveMedia"), info.value(QStringLiteral("is_live_media")).toBool(false));
        diskMap.insert(QStringLiteral("isRemovable"), info.value(QStringLiteral("is_removable")).toBool(false));
        diskMap.insert(QStringLiteral("fingerprint"), entry.value(QStringLiteral("fingerprint")).toString());
        diskMap.insert(QStringLiteral("partitions"), parsedParts);
        parsedDisks.append(diskMap);
    }

    m_probedDisks = parsedDisks;
    emit probeDataChanged();
}

void InstallerDaemonBridge::handleProcessFinished(int exitCode, QProcess::ExitStatus status)
{
    if (m_process) {
        // Flush any remaining trailing line without newline.
        handleReadyReadStdout();
        if (!m_stdoutBuffer.trimmed().isEmpty()) {
            const QByteArray trailing = m_stdoutBuffer.trimmed();
            m_stdoutBuffer.clear();
            processNdjsonLine(trailing);
        }
    }

    const bool abnormal = (status != QProcess::NormalExit || exitCode != 0);
    if (abnormal && m_lastError.isEmpty()) {
        setErrorState(QStringLiteral("daemon-exited"),
                      QStringLiteral("raye-installer-daemon exited unexpectedly (code %1)").arg(exitCode));
    }

    if (m_probing) {
        m_pendingProbeId.clear();
        m_probing = false;
        emit probingChanged();
        emit probeFinished(false);
    }
    if (m_installing) {
        m_pendingInstallId.clear();
        m_installing = false;
        emit installingChanged();
        emit installFinished(false, QVariantMap{});
    }
}

void InstallerDaemonBridge::handleProcessError(QProcess::ProcessError error)
{
    if (error == QProcess::FailedToStart) {
        setErrorState(QStringLiteral("daemon-failed-to-start"),
                      m_process ? m_process->errorString() : QStringLiteral("Failed to start daemon"));
    }
}

void InstallerDaemonBridge::setErrorState(const QString &code, const QString &message)
{
    if (m_lastErrorCode == code && m_lastError == message) {
        return;
    }
    m_lastErrorCode = code;
    m_lastError = message;
    emit lastErrorChanged();
}

void InstallerDaemonBridge::clearErrorState()
{
    if (m_lastErrorCode.isEmpty() && m_lastError.isEmpty()) {
        return;
    }
    m_lastErrorCode.clear();
    m_lastError.clear();
    emit lastErrorChanged();
}
