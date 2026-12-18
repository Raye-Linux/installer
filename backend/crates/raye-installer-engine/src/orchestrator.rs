use raye_installer_core::config::InstallSpec;
use raye_installer_core::disk::DiskPlan;
use raye_installer_core::error::{InstallerError, Result};
use raye_installer_core::state::{
    CancellationToken, InstallStage, InstallerPhase, ProgressEvent, StateMachine,
};
use raye_installer_sys::traits::SystemBoundary;
use serde::{Deserialize, Serialize};

use crate::rollback::RollbackStack;
use crate::steps::{
    stage_configure_base_system, stage_configure_desktop, stage_configure_recovery_and_tpm,
    stage_configure_user_and_locale, stage_finalize_and_unmount, stage_install_bootloader,
    stage_mount_filesystems, stage_partition_disk, stage_preflight, stage_setup_encryption,
    stage_unpack_rootfs, stage_verify_partition_table, ExecutionContext,
};

/// Summary returned after a clean, verified installation transaction completes.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct InstallReport {
    pub plan: DiskPlan,
    pub stages_completed: Vec<InstallStage>,
    pub amd64v3_enabled: bool,
    pub tpm2_bound: bool,
    pub recovery_key_written: bool,
}

/// Transactional installation orchestrator.
///
/// Guarantees:
/// - Enforces strict FSM transitions.
/// - Checks cooperative cancellation before every stage.
/// - Executes deterministic LIFO rollback on any stage error or cancellation.
/// - Never panics and never logs secret payloads.
#[derive(Debug)]
pub struct InstallOrchestrator<'a> {
    sys: &'a dyn SystemBoundary,
    fsm: StateMachine,
}

impl<'a> InstallOrchestrator<'a> {
    #[must_use]
    pub fn new(sys: &'a dyn SystemBoundary) -> Self {
        Self {
            sys,
            fsm: StateMachine::new(),
        }
    }

    #[must_use]
    pub const fn phase(&self) -> InstallerPhase {
        self.fsm.phase()
    }

    #[must_use]
    pub fn phase_history(&self) -> &[InstallerPhase] {
        self.fsm.history()
    }

    /// Executes the full Raye Linux installation pipeline atomically with rollback.
    pub fn run<F>(
        &mut self,
        spec: &InstallSpec,
        cancel: &CancellationToken,
        mut on_progress: F,
    ) -> Result<InstallReport>
    where
        F: FnMut(ProgressEvent),
    {
        self.fsm.transition_to(InstallerPhase::Installing)?;

        let mut ctx = ExecutionContext::new();
        let mut rollback = RollbackStack::new();
        let mut completed = Vec::with_capacity(InstallStage::ALL.len());

        for stage in InstallStage::ALL {
            if cancel.is_cancelled() {
                let _ = self.fsm.transition_to(InstallerPhase::RollingBack);
                on_progress(ProgressEvent {
                    phase: InstallerPhase::RollingBack,
                    stage: Some(stage),
                    percent: stage.progress_percent(),
                    message: format!("Cancellation requested before {stage:?}; rolling back"),
                });
                let report = rollback.execute_all(self.sys);
                let _ = self.fsm.transition_to(InstallerPhase::Cancelled);
                on_progress(ProgressEvent {
                    phase: InstallerPhase::Cancelled,
                    stage: Some(stage),
                    percent: stage.progress_percent(),
                    message: "Installation cancelled and cleaned up".to_owned(),
                });
                return Err(InstallerError::Cancelled {
                    stage,
                    rollback: report,
                });
            }

            on_progress(ProgressEvent {
                phase: InstallerPhase::Installing,
                stage: Some(stage),
                percent: stage.progress_percent(),
                message: format!("Executing stage {stage:?}"),
            });

            let outcome = match stage {
                InstallStage::Preflight => stage_preflight(self.sys, spec, &mut ctx),
                InstallStage::PartitionDisk => stage_partition_disk(self.sys, &ctx),
                InstallStage::VerifyPartitionTable => stage_verify_partition_table(self.sys, &ctx),
                InstallStage::SetupEncryption => {
                    stage_setup_encryption(self.sys, spec, &mut ctx, &mut rollback)
                }
                InstallStage::MountFilesystems => {
                    stage_mount_filesystems(self.sys, spec, &ctx, &mut rollback)
                }
                InstallStage::UnpackRootfs => stage_unpack_rootfs(self.sys, spec),
                InstallStage::ConfigureBaseSystem => {
                    stage_configure_base_system(self.sys, spec, &ctx)
                }
                InstallStage::ConfigureUserAndLocale => {
                    stage_configure_user_and_locale(self.sys, spec)
                }
                InstallStage::ConfigureRecoveryAndTpm => {
                    stage_configure_recovery_and_tpm(self.sys, spec, &mut ctx)
                }
                InstallStage::InstallBootloader => stage_install_bootloader(self.sys, spec, &ctx),
                InstallStage::ConfigureDesktop => stage_configure_desktop(self.sys, spec),
                InstallStage::FinalizeAndUnmount => {
                    stage_finalize_and_unmount(self.sys, &mut rollback)
                }
            };

            match outcome {
                Ok(()) => {
                    completed.push(stage);
                }
                Err(err) => {
                    let _ = self.fsm.transition_to(InstallerPhase::RollingBack);
                    on_progress(ProgressEvent {
                        phase: InstallerPhase::RollingBack,
                        stage: Some(stage),
                        percent: stage.progress_percent(),
                        message: format!("Stage {stage:?} failed; executing LIFO rollback"),
                    });
                    let rb_report = rollback.execute_all(self.sys);
                    let _ = self.fsm.transition_to(InstallerPhase::Failed);
                    on_progress(ProgressEvent {
                        phase: InstallerPhase::Failed,
                        stage: Some(stage),
                        percent: stage.progress_percent(),
                        message: format!("Installation failed at {stage:?}"),
                    });
                    return Err(InstallerError::StepFailed {
                        stage,
                        source: Box::new(err),
                        rollback: rb_report,
                    });
                }
            }
        }

        self.fsm.transition_to(InstallerPhase::Completed)?;
        on_progress(ProgressEvent {
            phase: InstallerPhase::Completed,
            stage: Some(InstallStage::FinalizeAndUnmount),
            percent: 100,
            message: "Raye Linux installation completed successfully".to_owned(),
        });

        let plan = ctx.plan.ok_or_else(|| InstallerError::VerificationFailed {
            detail: "plan unexpectedly missing at completion".to_owned(),
        })?;

        Ok(InstallReport {
            plan,
            stages_completed: completed,
            amd64v3_enabled: ctx.amd64v3_enabled,
            tpm2_bound: ctx.tpm2_bound,
            recovery_key_written: ctx.recovery_key_written,
        })
    }
}

#[cfg(test)]
mod tests {
    use raye_installer_core::config::{
        DesktopChoice, DevicePath, EncryptionConfig, FirmwareMode, Hostname, InstallSpec,
        KeyboardLayout, Locale, UserAccountSpec, Username,
    };
    use raye_installer_core::disk::{InstallMode, InstallTargetRequest};
    use raye_installer_core::secret::SecretString;
    use raye_installer_sys::fake::FakeSystem;

    use super::*;

    fn sample_spec(sys: &FakeSystem, encrypted: bool) -> InstallSpec {
        let disks = sys.probe_disks().unwrap_or_default();
        let disk = disks
            .iter()
            .find(|d| !d.is_live_media)
            .cloned()
            .unwrap_or_else(|| unreachable!());

        InstallSpec {
            firmware: FirmwareMode::Uefi,
            target: InstallTargetRequest {
                disk: disk.path.clone(),
                expected_fingerprint: disk.fingerprint(),
                mode: InstallMode::Erase,
            },
            hostname: Hostname::parse("raye-box").unwrap_or_else(|_| unreachable!()),
            locale: Locale::parse("fr_FR.UTF-8").unwrap_or_else(|_| unreachable!()),
            timezone: "Europe/Paris".to_owned(),
            keyboard: KeyboardLayout::new("fr", Some("oss".to_owned()))
                .unwrap_or_else(|_| unreachable!()),
            user: UserAccountSpec {
                username: Username::parse("techoraye").unwrap_or_else(|_| unreachable!()),
                full_name: "Raye Architect".to_owned(),
                password: SecretString::new("s3cur3-user-pass".to_owned()),
                autologin: false,
            },
            encryption: if encrypted {
                EncryptionConfig::Luks2 {
                    passphrase: SecretString::new("luks2-master-passphrase".to_owned()),
                    bind_tpm2: true,
                }
            } else {
                EncryptionConfig::Disabled
            },
            desktop: DesktopChoice::Hyprland,
            rootfs_image: "/cdrom/casper/filesystem.squashfs".to_owned(),
            target_mount_root: "/target".to_owned(),
            allow_old_cpu: false,
        }
    }

    #[test]
    fn full_encrypted_uefi_install_succeeds_and_never_leaks_secrets_to_argv(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let sys = FakeSystem::realistic_uefi_fixture();
        let spec = sample_spec(&sys, true);
        let cancel = CancellationToken::new();
        let mut events = Vec::new();
        let mut orchestrator = InstallOrchestrator::new(&sys);

        let report = orchestrator.run(&spec, &cancel, |ev| events.push(ev))?;

        assert_eq!(orchestrator.phase(), InstallerPhase::Completed);
        assert_eq!(report.stages_completed.len(), InstallStage::ALL.len());
        assert!(report.recovery_key_written);
        assert!(report.tpm2_bound);
        assert!(events.last().is_some_and(|e| e.percent == 100));

        // Verify recovery key was stored with mode 0600 as a secret file.
        let key_path = "/target/home/techoraye/.local/share/raye/recovery-key";
        let key_file = sys
            .recorded_file(key_path)?
            .ok_or("recovery key file must be written")?;
        assert_eq!(key_file.mode, 0o600);
        assert!(key_file.is_secret);

        // Verify no secret ever appeared in command argv!
        let cmds = sys.recorded_commands()?;
        for cmd in &cmds {
            for arg in &cmd.args {
                assert!(!arg.contains("luks2-master-passphrase"));
                assert!(!arg.contains("s3cur3-user-pass"));
            }
        }

        // Verify Hyprland package and SDDM session config were applied.
        assert!(cmds
            .iter()
            .any(|c| c.program == "chroot" && c.args.iter().any(|a| a == "raye-hyprland")));
        let sddm = sys
            .recorded_file("/target/etc/sddm.conf.d/10-raye-session.conf")?
            .ok_or("sddm config must be written")?;
        let sddm_str = String::from_utf8_lossy(&sddm.content);
        assert!(sddm_str.contains("DefaultSession=raye-hyprland"));
        Ok(())
    }

    #[test]
    fn failure_mid_pipeline_rolls_back_mounts_and_closes_luks_cleanly(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let sys = FakeSystem::realistic_uefi_fixture();
        // Inject failure during grub-install (after LUKS open + all mounts + unpack).
        sys.inject_command_failure("grub-install")?;

        let spec = sample_spec(&sys, true);
        let cancel = CancellationToken::new();
        let mut orchestrator = InstallOrchestrator::new(&sys);

        let err = orchestrator.run(&spec, &cancel, |_| {});
        let Err(InstallerError::StepFailed {
            stage, rollback, ..
        }) = err
        else {
            return Err("expected StepFailed at InstallBootloader".into());
        };

        assert_eq!(stage, InstallStage::InstallBootloader);
        assert_eq!(orchestrator.phase(), InstallerPhase::Failed);
        assert!(rollback.is_clean());
        // 4 bind mounts + efi + boot + root + rmdir /target + cryptsetup close = 9 actions.
        assert_eq!(rollback.attempted, 9);
        assert_eq!(rollback.succeeded, 9);

        // Ensure cryptsetup close ran AFTER unmounts!
        let cmds = sys.recorded_commands()?;
        let last_umount = cmds.iter().rposition(|c| c.program == "umount");
        let luks_close = cmds.iter().position(|c| {
            c.program == "cryptsetup" && c.args.first().map(String::as_str) == Some("close")
        });
        assert!(matches!((last_umount, luks_close), (Some(u), Some(c)) if u < c));
        Ok(())
    }

    #[test]
    fn tpm2_falls_back_from_sha256_to_sha1_when_sha256_bank_unavailable(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let sys = FakeSystem::realistic_uefi_fixture();
        sys.inject_status_exit_code("sha256", 1)?;

        let spec = sample_spec(&sys, true);
        let cancel = CancellationToken::new();
        let mut orchestrator = InstallOrchestrator::new(&sys);
        let report = orchestrator.run(&spec, &cancel, |_| {})?;
        assert!(report.tpm2_bound);
        Ok(())
    }

    #[test]
    fn cancellation_mid_install_triggers_clean_rollback_and_cancelled_phase(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let sys = FakeSystem::realistic_uefi_fixture();
        let spec = sample_spec(&sys, true);
        let cancel = CancellationToken::new();
        let cancel_clone = cancel.clone();
        let mut orchestrator = InstallOrchestrator::new(&sys);

        let err = orchestrator.run(&spec, &cancel, move |ev| {
            if ev.stage == Some(InstallStage::MountFilesystems) {
                cancel_clone.cancel();
            }
        });

        let Err(InstallerError::Cancelled { stage, rollback }) = err else {
            return Err("expected Cancelled before UnpackRootfs".into());
        };
        assert_eq!(stage, InstallStage::UnpackRootfs);
        assert_eq!(orchestrator.phase(), InstallerPhase::Cancelled);
        assert!(rollback.is_clean());
        assert_eq!(rollback.attempted, 9);
        Ok(())
    }

    #[test]
    fn post_write_verification_failure_aborts_before_mounting_or_formatting() {
        let sys = FakeSystem::realistic_uefi_fixture();
        // Set up an existing Windows GPT disk so we can test shrink + untouched ESP corruption.
        let sector = 512u64;
        let nvme = DevicePath::parse("/dev/nvme0n1").unwrap_or_else(|_| unreachable!());
        let p1 = DevicePath::parse("/dev/nvme0n1p1").unwrap_or_else(|_| unreachable!());
        let p2 = DevicePath::parse("/dev/nvme0n1p2").unwrap_or_else(|_| unreachable!());
        let disk = raye_installer_core::disk::DiskInfo {
            path: nvme.clone(),
            model: "Windows NVMe".to_owned(),
            size_bytes: 256 * raye_installer_core::disk::GIB,
            sector_size: sector,
            table: raye_installer_core::disk::TableKind::Gpt,
            is_live_media: false,
            is_removable: false,
            partitions: vec![
                raye_installer_core::disk::PartitionInfo {
                    number: 1,
                    path: p1,
                    start_sector: 2048,
                    end_sector: 2048 + (100 * raye_installer_core::disk::MIB / sector) - 1,
                    part_type: raye_installer_core::disk::ESP_TYPE.to_owned(),
                    filesystem: raye_installer_core::disk::FilesystemKind::Vfat,
                    min_fs_bytes: None,
                    label: Some("ESP".to_owned()),
                },
                raye_installer_core::disk::PartitionInfo {
                    number: 2,
                    path: p2,
                    start_sector: 2048 + (100 * raye_installer_core::disk::MIB / sector),
                    end_sector: (255 * raye_installer_core::disk::GIB / sector) - 1,
                    part_type: "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7".to_owned(),
                    filesystem: raye_installer_core::disk::FilesystemKind::Ntfs,
                    min_fs_bytes: Some(80 * raye_installer_core::disk::GIB),
                    label: Some("Windows".to_owned()),
                },
            ],
        };
        let fp = disk.fingerprint();
        assert!(sys.set_disks(vec![disk]).is_ok());
        assert!(sys.corrupt_untouched_partition_on_write(true).is_ok());

        let mut spec = sample_spec(&sys, false);
        spec.target = InstallTargetRequest {
            disk: nvme,
            expected_fingerprint: fp,
            mode: InstallMode::Shrink {
                partition_number: 2,
                new_size_bytes: 150 * raye_installer_core::disk::GIB,
            },
        };

        let cancel = CancellationToken::new();
        let mut orchestrator = InstallOrchestrator::new(&sys);
        let err = orchestrator.run(&spec, &cancel, |_| {});
        assert!(matches!(
            err,
            Err(InstallerError::StepFailed {
                stage: InstallStage::VerifyPartitionTable,
                ..
            })
        ));
    }
}
