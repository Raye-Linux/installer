use raye_installer_core::config::{
    DesktopChoice, DevicePath, EncryptionConfig, FirmwareMode, Hostname, InstallSpec,
    KeyboardLayout, Locale, UserAccountSpec, Username,
};
use raye_installer_core::disk::{
    DiskInfo, FilesystemKind, InstallMode, InstallTargetRequest, PartitionInfo, TableKind, GIB,
    LINUX_TYPE,
};
use raye_installer_core::error::{InstallerError, RefusalCode};
use raye_installer_core::preflight::{
    CpuCheckReport, CpuVerdict, PreflightFinding, PreflightFindingKind, PreflightReport,
};
use raye_installer_core::secret::SecretString;
use raye_installer_core::state::{CancellationToken, InstallStage, InstallerPhase};
use raye_installer_engine::orchestrator::InstallOrchestrator;
use raye_installer_sys::fake::FakeSystem;
use raye_installer_sys::traits::SystemBoundary;

fn base_spec(sys: &FakeSystem, firmware: FirmwareMode) -> InstallSpec {
    let disks = sys.probe_disks().unwrap_or_default();
    let disk = disks
        .iter()
        .find(|d| !d.is_live_media)
        .cloned()
        .unwrap_or_else(|| unreachable!());

    InstallSpec {
        firmware,
        target: InstallTargetRequest {
            disk: disk.path.clone(),
            expected_fingerprint: disk.fingerprint(),
            mode: InstallMode::Erase,
        },
        hostname: Hostname::parse("raye-bios-node").unwrap_or_else(|_| unreachable!()),
        locale: Locale::parse("en_US.UTF-8").unwrap_or_else(|_| unreachable!()),
        timezone: "UTC".to_owned(),
        keyboard: KeyboardLayout::new("us", None).unwrap_or_else(|_| unreachable!()),
        user: UserAccountSpec {
            username: Username::parse("rayeuser").unwrap_or_else(|_| unreachable!()),
            full_name: "Raye User".to_owned(),
            password: SecretString::new("user-password-123".to_owned()),
            autologin: false,
        },
        encryption: EncryptionConfig::Disabled,
        desktop: DesktopChoice::PlasmaStandard,
        rootfs_image: "/cdrom/casper/filesystem.squashfs".to_owned(),
        target_mount_root: "/target".to_owned(),
        allow_old_cpu: false,
    }
}

#[test]
fn bios_gpt_install_uses_i386_pc_grub_and_plasma_standard_package(
) -> Result<(), Box<dyn std::error::Error>> {
    let sys = FakeSystem::realistic_uefi_fixture();
    let spec = base_spec(&sys, FirmwareMode::Bios);
    let cancel = CancellationToken::new();
    let mut orchestrator = InstallOrchestrator::new(&sys);

    let report = orchestrator.run(&spec, &cancel, |_| {})?;
    assert_eq!(orchestrator.phase(), InstallerPhase::Completed);
    assert!(report.plan.esp_partition.is_none());
    assert!(report.plan.bios_boot_partition.is_some());
    assert!(!report.recovery_key_written);
    assert!(!report.tpm2_bound);

    let cmds = sys.recorded_commands()?;
    assert!(cmds
        .iter()
        .any(|c| c.program == "chroot" && c.args.iter().any(|a| a == "--target=i386-pc")));
    assert!(cmds
        .iter()
        .any(|c| c.program == "chroot" && c.args.iter().any(|a| a == "raye-plasma-standard")));
    Ok(())
}

#[test]
fn old_cpu_is_blocked_unless_explicitly_acknowledged_and_low_ram_is_always_blocked() {
    let sys = FakeSystem::realistic_uefi_fixture();
    let old_cpu_report = PreflightReport {
        cpu: CpuCheckReport {
            level: Some(1),
            verdict: CpuVerdict::Old,
            missing: vec!["popcnt".to_owned(), "sse4_2".to_owned()],
        },
        amd64v3_supported: false,
        memory_mib: 4096,
        firmware: FirmwareMode::Uefi,
        on_ac_power: Some(true),
        findings: Vec::new(),
    };
    assert!(sys.set_preflight(old_cpu_report.clone()).is_ok());

    let mut spec = base_spec(&sys, FirmwareMode::Uefi);
    let cancel = CancellationToken::new();

    // Without allow_old_cpu -> blocked in Preflight.
    let mut orch1 = InstallOrchestrator::new(&sys);
    let res1 = orch1.run(&spec, &cancel, |_| {});
    assert!(matches!(
        res1,
        Err(InstallerError::StepFailed {
            stage: InstallStage::Preflight,
            ..
        })
    ));

    // With allow_old_cpu = true -> succeeds.
    spec.allow_old_cpu = true;
    let mut orch2 = InstallOrchestrator::new(&sys);
    assert!(orch2.run(&spec, &cancel, |_| {}).is_ok());

    // A PC sold with 2 GB reports less, and installs.
    let mut two_gb = old_cpu_report.clone();
    two_gb.memory_mib = 1900;
    let fresh = FakeSystem::realistic_uefi_fixture();
    assert!(fresh.set_preflight(two_gb).is_ok());
    assert!(InstallOrchestrator::new(&fresh).run(&spec, &cancel, |_| {}).is_ok());

    // Low RAM -> always blocked even with allow_old_cpu.
    let mut low_ram = old_cpu_report;
    low_ram.memory_mib = 1024;
    assert!(sys.set_preflight(low_ram).is_ok());
    let mut orch3 = InstallOrchestrator::new(&sys);
    assert!(matches!(
        orch3.run(&spec, &cancel, |_| {}),
        Err(InstallerError::StepFailed {
            stage: InstallStage::Preflight,
            ..
        })
    ));
}

#[test]
fn hibernated_linux_swap_and_non_shrinkable_xfs_block_shrink_cleanly() {
    let sys = FakeSystem::realistic_uefi_fixture();
    let sector = 512u64;
    let disk_path = DevicePath::parse("/dev/sda").unwrap_or_else(|_| unreachable!());
    let p1_path = DevicePath::parse("/dev/sda1").unwrap_or_else(|_| unreachable!());
    let p2_path = DevicePath::parse("/dev/sda2").unwrap_or_else(|_| unreachable!());

    let disk = DiskInfo {
        path: disk_path.clone(),
        model: "Dual-boot Linux SSD".to_owned(),
        size_bytes: 200 * GIB,
        sector_size: sector,
        table: TableKind::Gpt,
        is_live_media: false,
        is_removable: false,
        partitions: vec![
            PartitionInfo {
                number: 1,
                path: p1_path.clone(),
                start_sector: 2048,
                end_sector: 2048 + (160 * GIB / sector) - 1,
                part_type: LINUX_TYPE.to_owned(),
                filesystem: FilesystemKind::Xfs,
                min_fs_bytes: Some(20 * GIB),
                label: Some("fedora".to_owned()),
            },
            PartitionInfo {
                number: 2,
                path: p2_path.clone(),
                start_sector: 2048 + (160 * GIB / sector),
                end_sector: 2048 + (168 * GIB / sector) - 1,
                part_type: "0657FD6D-A4AB-43C4-84E5-0933C84B4F4F".to_owned(),
                filesystem: FilesystemKind::Swap,
                min_fs_bytes: None,
                label: Some("swap".to_owned()),
            },
        ],
    };

    let fp = disk.fingerprint();
    assert!(sys.set_disks(vec![disk]).is_ok());
    assert!(sys
        .set_preflight(PreflightReport {
            cpu: CpuCheckReport {
                level: Some(3),
                verdict: CpuVerdict::Ok,
                missing: Vec::new(),
            },
            amd64v3_supported: true,
            memory_mib: 8192,
            firmware: FirmwareMode::Uefi,
            on_ac_power: Some(true),
            findings: vec![PreflightFinding {
                kind: PreflightFindingKind::LinuxHibernated,
                device: p2_path,
                detail: "hibernation image present".to_owned(),
            }],
        })
        .is_ok());

    let mut spec = base_spec(&sys, FirmwareMode::Uefi);
    spec.target = InstallTargetRequest {
        disk: disk_path,
        expected_fingerprint: fp,
        mode: InstallMode::Shrink {
            partition_number: 1,
            new_size_bytes: 100 * GIB,
        },
    };

    let cancel = CancellationToken::new();
    let mut orch = InstallOrchestrator::new(&sys);
    let err = orch.run(&spec, &cancel, |_| {});
    assert!(matches!(
        err,
        Err(InstallerError::StepFailed {
            stage: InstallStage::Preflight,
            ref source,
            ..
        }) if matches!(
            source.as_ref(),
            InstallerError::Refused {
                code: RefusalCode::ShrinkBlocked,
                ..
            }
        )
    ));
}

#[test]
fn partial_rollback_failure_is_captured_without_panicking_or_skipping_cleanup(
) -> Result<(), Box<dyn std::error::Error>> {
    let sys = FakeSystem::realistic_uefi_fixture();
    sys.inject_command_failure("unsquashfs")?;
    sys.inject_command_failure("umount /target/proc")?;

    let mut spec = base_spec(&sys, FirmwareMode::Uefi);
    spec.encryption = EncryptionConfig::Luks2 {
        passphrase: SecretString::new("strong-luks-pass".to_owned()),
        bind_tpm2: false,
    };

    let cancel = CancellationToken::new();
    let mut orch = InstallOrchestrator::new(&sys);
    let err = orch.run(&spec, &cancel, |_| {});
    let Err(InstallerError::StepFailed {
        stage, rollback, ..
    }) = err
    else {
        return Err("expected StepFailed at UnpackRootfs".into());
    };

    assert_eq!(stage, InstallStage::UnpackRootfs);
    assert!(!rollback.is_clean());
    assert_eq!(rollback.attempted, 9);
    assert_eq!(rollback.succeeded, 8);
    assert_eq!(rollback.failures.len(), 1);
    assert!(rollback
        .failures
        .first()
        .is_some_and(|f| f.action.contains("/target/proc")));
    Ok(())
}

#[test]
fn amd64v3_apt_config_written_only_on_v3_compatible_cpus() -> Result<(), Box<dyn std::error::Error>>
{
    // 1) x86-64-v3 CPU -> writes /target/etc/apt/apt.conf.d/99enable-amd64v3
    let sys_v3 = FakeSystem::realistic_uefi_fixture();
    let spec_v3 = base_spec(&sys_v3, FirmwareMode::Uefi);
    let cancel = CancellationToken::new();
    let mut orch_v3 = InstallOrchestrator::new(&sys_v3);
    let report_v3 = orch_v3.run(&spec_v3, &cancel, |_| {})?;
    assert!(report_v3.amd64v3_enabled);

    let conf = sys_v3
        .recorded_file("/target/etc/apt/apt.conf.d/99enable-amd64v3")?
        .ok_or("expected 99enable-amd64v3 on v3 CPU")?;
    let conf_text = String::from_utf8_lossy(&conf.content);
    assert!(conf_text.contains("APT::Architecture-Variants \"amd64v3\";"));

    let fstab = sys_v3
        .recorded_file("/target/etc/fstab")?
        .ok_or("expected /target/etc/fstab")?;
    let fstab_text = String::from_utf8_lossy(&fstab.content);
    assert!(
        fstab_text.contains("btrfs defaults,noatime,compress=zstd:1,discard=async,space_cache=v2 0 0"),
        "unexpected fstab: {fstab_text}"
    );
    let cmds = sys_v3.recorded_commands()?;
    assert!(
        cmds.iter().any(|c| {
            c.program == "mount"
                && c.args
                    .windows(2)
                    .any(|w| w == ["-o", "noatime,compress=zstd:1,discard=async,space_cache=v2"])
        }),
        "expected Btrfs mount command with tuned mount options"
    );

    // 2) Legacy x86-64-v2 CPU -> does NOT write 99enable-amd64v3 (keeps amd64 fallback safe)
    let sys_v2 = FakeSystem::realistic_uefi_fixture();
    sys_v2.set_preflight(PreflightReport {
        cpu: CpuCheckReport {
            level: Some(2),
            verdict: CpuVerdict::Ok,
            missing: Vec::new(),
        },
        amd64v3_supported: false,
        memory_mib: 8192,
        firmware: FirmwareMode::Uefi,
        on_ac_power: Some(true),
        findings: Vec::new(),
    })?;
    let spec_v2 = base_spec(&sys_v2, FirmwareMode::Uefi);
    let mut orch_v2 = InstallOrchestrator::new(&sys_v2);
    let report_v2 = orch_v2.run(&spec_v2, &cancel, |_| {})?;
    assert!(!report_v2.amd64v3_enabled);
    assert!(sys_v2
        .recorded_file("/target/etc/apt/apt.conf.d/99enable-amd64v3")?
        .is_none());
    Ok(())
}
