// SPDX-License-Identifier: GPL-3.0-or-later
#include "installerdaemonbridge.h"

#include <QFile>
#include <QFileInfo>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QTest>
#include <QVariantList>
#include <QVariantMap>

namespace {

QString writeExecutableScript(const QTemporaryDir &dir, const QString &name, const QByteArray &content)
{
    const QString path = dir.filePath(name);
    QFile f(path);
    if (!f.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        return {};
    }
    f.write(content);
    f.close();
    f.setPermissions(QFileDevice::ReadOwner | QFileDevice::WriteOwner | QFileDevice::ExeOwner
                     | QFileDevice::ReadGroup | QFileDevice::ExeGroup);
    return path;
}

} // namespace

class TestInstallerBridge : public QObject
{
    Q_OBJECT

private slots:
    void missingDaemonDegradesGracefully()
    {
        InstallerDaemonBridge bridge;
        bridge.setDaemonPath(QStringLiteral("/nonexistent/raye-installer-daemon"));
        QVERIFY(!bridge.daemonAvailable());
        QCOMPARE(bridge.cpuLevel(), -1);
        QVERIFY(!bridge.amd64v3Supported());
        QVERIFY(!bridge.uefiMode());
        QVERIFY(bridge.probedDisks().isEmpty());
        QVERIFY(bridge.preflightVerdict().isEmpty());
        QVERIFY(bridge.installStageMessage().isEmpty());

        QSignalSpy finishedSpy(&bridge, &InstallerDaemonBridge::probeFinished);
        bridge.probe();
        QCOMPARE(finishedSpy.count(), 1);
        QCOMPARE(finishedSpy.at(0).at(0).toBool(), false);
        QVERIFY(!bridge.probing());
    }

    void probeParsesHardwareAndGptPartitions()
    {
        QTemporaryDir tmp;
        QVERIFY(tmp.isValid());

        const QByteArray script = R"(#!/usr/bin/env python3
import json, sys
for raw in sys.stdin:
    req = json.loads(raw)
    if req.get("cmd") == "probe":
        resp = {
            "type": "response",
            "id": req.get("id"),
            "status": "ok-probe",
            "data": {
                "preflight": {
                    "cpu": {"level": 3, "verdict": "ok", "missing": []},
                    "amd64v3_supported": True,
                    "memory_mib": 16384,
                    "firmware": "uefi",
                    "on_ac_power": True,
                    "findings": []
                },
                "disks": [
                    {
                        "info": {
                            "path": "/dev/nvme0n1",
                            "model": "Samsung 990 PRO 1TB",
                            "size_bytes": 1000204886016,
                            "sector_size": 512,
                            "table": "gpt",
                            "is_live_media": False,
                            "is_removable": False,
                            "partitions": [
                                {
                                    "number": 1,
                                    "path": "/dev/nvme0n1p1",
                                    "start_sector": 2048,
                                    "end_sector": 2099199,
                                    "part_type": "C12A7328-F81F-11D2-BA4B-00A0C93EC93B",
                                    "filesystem": "vfat",
                                    "min_fs_bytes": None,
                                    "label": "EFI"
                                },
                                {
                                    "number": 2,
                                    "path": "/dev/nvme0n1p2",
                                    "start_sector": 2099200,
                                    "end_sector": 1953523711,
                                    "part_type": "0FC63DAF-8483-4772-8E79-3D69D8477DE4",
                                    "filesystem": "btrfs",
                                    "min_fs_bytes": None,
                                    "label": "RAYE_ROOT"
                                }
                            ]
                        },
                        "fingerprint": "deadbeef1234"
                    }
                ]
            }
        }
        print(json.dumps(resp), flush=True)
)";
        const QString fakePath = writeExecutableScript(tmp, QStringLiteral("fake-daemon.py"), script);
        QVERIFY(!fakePath.isEmpty());

        InstallerDaemonBridge bridge;
        bridge.setDaemonPath(fakePath);
        QVERIFY(bridge.daemonAvailable());

        QSignalSpy doneSpy(&bridge, &InstallerDaemonBridge::probeFinished);
        bridge.probe();
        QVERIFY(doneSpy.wait(5000));
        QCOMPARE(doneSpy.at(0).at(0).toBool(), true);

        QCOMPARE(bridge.amd64v3Supported(), true);
        QCOMPARE(bridge.cpuLevel(), 3);
        QCOMPARE(bridge.uefiMode(), true);
        QCOMPARE(bridge.preflightVerdict(), QStringLiteral("ok"));
        QCOMPARE(bridge.memoryMib(), 16384);
        QCOMPARE(bridge.onAcPower(), true);

        const QVariantList disks = bridge.probedDisks();
        QCOMPARE(disks.size(), 1);
        const QVariantMap disk = disks.at(0).toMap();
        QCOMPARE(disk.value(QStringLiteral("path")).toString(), QStringLiteral("/dev/nvme0n1"));
        QCOMPARE(disk.value(QStringLiteral("model")).toString(), QStringLiteral("Samsung 990 PRO 1TB"));
        QCOMPARE(disk.value(QStringLiteral("table")).toString(), QStringLiteral("gpt"));
        QCOMPARE(disk.value(QStringLiteral("fingerprint")).toString(), QStringLiteral("deadbeef1234"));

        const QVariantList parts = disk.value(QStringLiteral("partitions")).toList();
        QCOMPARE(parts.size(), 2);
        QCOMPARE(parts.at(0).toMap().value(QStringLiteral("filesystem")).toString(), QStringLiteral("vfat"));
        QCOMPARE(parts.at(0).toMap().value(QStringLiteral("label")).toString(), QStringLiteral("EFI"));
        QCOMPARE(parts.at(1).toMap().value(QStringLiteral("filesystem")).toString(), QStringLiteral("btrfs"));
        QCOMPARE(parts.at(1).toMap().value(QStringLiteral("label")).toString(), QStringLiteral("RAYE_ROOT"));
    }

    void installStreamsProgressEventsAndCompletes()
    {
        QTemporaryDir tmp;
        QVERIFY(tmp.isValid());

        const QByteArray script = R"(#!/usr/bin/env python3
import json, sys
for raw in sys.stdin:
    req = json.loads(raw)
    if req.get("cmd") == "install":
        rid = req.get("id")
        events = [
            ("installing", "partition-disk", 15, "Partitioning target disk"),
            ("installing", "unpack-rootfs", 68, "Unpacking Raye Linux system image"),
            ("installing", "install-bootloader", 93, "Installing GRUB bootloader"),
        ]
        for phase, stage, pct, msg in events:
            print(json.dumps({
                "type": "event",
                "id": rid,
                "event": {"phase": phase, "stage": stage, "percent": pct, "message": msg}
            }), flush=True)
        print(json.dumps({
            "type": "response",
            "id": rid,
            "status": "ok-install",
            "report": {"recovery_key_written": True, "tpm2_bound": False}
        }), flush=True)
)";
        const QString fakePath = writeExecutableScript(tmp, QStringLiteral("fake-install.py"), script);
        QVERIFY(!fakePath.isEmpty());

        InstallerDaemonBridge bridge;
        bridge.setDaemonPath(fakePath);
        QVERIFY(bridge.daemonAvailable());

        QSignalSpy eventSpy(&bridge, &InstallerDaemonBridge::installEvent);
        QSignalSpy finishedSpy(&bridge, &InstallerDaemonBridge::installFinished);

        bridge.startInstall(QVariantMap{{QStringLiteral("hostname"), QStringLiteral("raye-test")}});
        QVERIFY(finishedSpy.wait(5000));

        QCOMPARE(eventSpy.count(), 3);
        QCOMPARE(eventSpy.at(0).at(1).toString(), QStringLiteral("partition-disk"));
        QCOMPARE(eventSpy.at(1).at(3).toString(), QStringLiteral("Unpacking Raye Linux system image"));
        QCOMPARE(bridge.installStageMessage(), QStringLiteral("Installing GRUB bootloader"));
        QCOMPARE(bridge.installProgress(), 100);
        QCOMPARE(bridge.installPhase(), QStringLiteral("completed"));
        QCOMPARE(finishedSpy.at(0).at(0).toBool(), true);
        QCOMPARE(finishedSpy.at(0).at(1).toMap().value(QStringLiteral("recovery_key_written")).toBool(), true);
    }

    void realDaemonDryRunProbeAndInstallRoundTrip()
    {
        const QString daemonBin = QStringLiteral(RAYE_RELEASE_DAEMON_PATH);
        if (!QFileInfo::exists(daemonBin)) {
            QSKIP("Compiled release raye-installer-daemon not present yet");
        }

        InstallerDaemonBridge bridge;
        bridge.setDryRun(true);
        bridge.setDaemonPath(daemonBin);
        QVERIFY(bridge.daemonAvailable());

        QSignalSpy probeSpy(&bridge, &InstallerDaemonBridge::probeFinished);
        bridge.probe();
        QVERIFY(probeSpy.wait(5000));
        QCOMPARE(probeSpy.at(0).at(0).toBool(), true);
        QCOMPARE(bridge.amd64v3Supported(), true);
        QCOMPARE(bridge.cpuLevel(), 3);
        QCOMPARE(bridge.uefiMode(), true);
        QCOMPARE(bridge.preflightVerdict(), QStringLiteral("ok"));
        QVERIFY(bridge.probedDisks().size() >= 1);

        QVariantMap targetDisk;
        for (const QVariant &v : bridge.probedDisks()) {
            const QVariantMap d = v.toMap();
            if (!d.value(QStringLiteral("isLiveMedia")).toBool()) {
                targetDisk = d;
                break;
            }
        }
        QVERIFY(!targetDisk.isEmpty());

        QVariantMap spec;
        spec.insert(QStringLiteral("firmware"), QStringLiteral("uefi"));
        spec.insert(QStringLiteral("target"), QVariantMap{
            {QStringLiteral("disk"), targetDisk.value(QStringLiteral("path"))},
            {QStringLiteral("expected_fingerprint"), targetDisk.value(QStringLiteral("fingerprint"))},
            {QStringLiteral("mode"), QVariantMap{{QStringLiteral("mode"), QStringLiteral("erase")}}},
        });
        spec.insert(QStringLiteral("hostname"), QStringLiteral("raye-bridge-test"));
        spec.insert(QStringLiteral("locale"), QStringLiteral("en_US.UTF-8"));
        spec.insert(QStringLiteral("timezone"), QStringLiteral("UTC"));
        spec.insert(QStringLiteral("keyboard"), QVariantMap{
            {QStringLiteral("layout"), QStringLiteral("us")},
            {QStringLiteral("variant"), QVariant()},
        });
        spec.insert(QStringLiteral("user"), QVariantMap{
            {QStringLiteral("username"), QStringLiteral("alice")},
            {QStringLiteral("full_name"), QStringLiteral("Alice Raye")},
            {QStringLiteral("password"), QStringLiteral("test-passphrase-123")},
            {QStringLiteral("autologin"), true},
        });
        spec.insert(QStringLiteral("encryption"), QVariantMap{
            {QStringLiteral("mode"), QStringLiteral("disabled")},
        });
        spec.insert(QStringLiteral("desktop"), QStringLiteral("plasma"));

        QSignalSpy eventSpy(&bridge, &InstallerDaemonBridge::installEvent);
        QSignalSpy installSpy(&bridge, &InstallerDaemonBridge::installFinished);
        bridge.startInstall(spec);
        QVERIFY(installSpy.wait(10000));
        QCOMPARE(installSpy.at(0).at(0).toBool(), true);
        QVERIFY(eventSpy.count() >= 12);
        QVERIFY(!bridge.installStageMessage().isEmpty());
        QCOMPARE(bridge.installProgress(), 100);
        QVERIFY(bridge.lastError().isEmpty());

        // Verify clean structured error propagation on stale disk fingerprint
        QVariantMap badSpec = spec;
        QVariantMap badTarget = targetDisk;
        badSpec.insert(QStringLiteral("target"), QVariantMap{
            {QStringLiteral("disk"), badTarget.value(QStringLiteral("path"))},
            {QStringLiteral("expected_fingerprint"), QStringLiteral("0000000000000000stale")},
            {QStringLiteral("mode"), QVariantMap{{QStringLiteral("mode"), QStringLiteral("erase")}}},
        });
        QSignalSpy errSpy(&bridge, &InstallerDaemonBridge::installFinished);
        bridge.startInstall(badSpec);
        QVERIFY(errSpy.wait(5000));
        QCOMPARE(errSpy.at(0).at(0).toBool(), false);
        QCOMPARE(bridge.installPhase(), QStringLiteral("failed"));
        QVERIFY(!bridge.lastErrorCode().isEmpty());
        QVERIFY(!bridge.lastError().isEmpty());
    }

    void installFailurePropagatesStructuredErrorFromDaemon()
    {
        QTemporaryDir tmp;
        QVERIFY(tmp.isValid());

        const QByteArray script = R"(#!/usr/bin/env python3
import json, sys
for raw in sys.stdin:
    req = json.loads(raw)
    if req.get("cmd") == "install":
        rid = req.get("id")
        print(json.dumps({
            "type": "event",
            "id": rid,
            "event": {"phase": "installing", "stage": "mount-filesystems", "percent": 34, "message": "Mounting Btrfs target"}
        }), flush=True)
        print(json.dumps({
            "type": "response",
            "id": rid,
            "status": "error",
            "code": "step-failed",
            "message": "mount failed: target busy"
        }), flush=True)
)";
        const QString fakePath = writeExecutableScript(tmp, QStringLiteral("fake-fail.py"), script);
        QVERIFY(!fakePath.isEmpty());

        InstallerDaemonBridge bridge;
        bridge.setDaemonPath(fakePath);
        QVERIFY(bridge.daemonAvailable());

        QSignalSpy finishedSpy(&bridge, &InstallerDaemonBridge::installFinished);
        bridge.startInstall(QVariantMap{{QStringLiteral("hostname"), QStringLiteral("raye-fail")}});
        QVERIFY(finishedSpy.wait(5000));
        QCOMPARE(finishedSpy.at(0).at(0).toBool(), false);
        QCOMPARE(bridge.installPhase(), QStringLiteral("failed"));
        QCOMPARE(bridge.installStageMessage(), QStringLiteral("Mounting Btrfs target"));
        QCOMPARE(bridge.lastErrorCode(), QStringLiteral("step-failed"));
        QCOMPARE(bridge.lastError(), QStringLiteral("mount failed: target busy"));
    }
};

QTEST_MAIN(TestInstallerBridge)
#include "tst_installer_bridge.moc"
