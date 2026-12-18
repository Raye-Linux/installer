use raye_installer_core::config::{DevicePath, EncryptionConfig, FirmwareMode, InstallSpec};
use raye_installer_core::disk::{
    plan_disk, verify_written_table, DiskInfo, DiskPlan, FilesystemKind, PartitionOp, TableKind,
};
use raye_installer_core::error::{InstallerError, Result};
use raye_installer_core::preflight::MIN_MEMORY_MIB;
use raye_installer_core::secret::{RecoveryKey, SecretString};
use raye_installer_sys::traits::{CommandSpec, SystemBoundary};
use zeroize::Zeroizing;

use crate::rollback::{RollbackAction, RollbackStack};

pub const LUKS_MAPPER_NAME: &str = "raye_crypt";
pub const LUKS_MAPPER_PATH: &str = "/dev/mapper/raye_crypt";
pub const BTRFS_MOUNT_OPTIONS: &str = "noatime,compress=zstd:1,discard=async,space_cache=v2";
const TPM_DEVICE_PATH: &str = "/dev/tpmrm0";
const CRYPTTAB_HEADER: &str = "# Encrypted disks Raye opens at startup (see crypttab(5)).\n\
# Written by the Raye installer.\n";
pub const APT_AMD64V3_CONF_REL: &str = "etc/apt/apt.conf.d/99enable-amd64v3";
pub const APT_AMD64V3_CONF_CONTENT: &str = "// Written by the Raye Linux installer on x86-64-v3 compatible CPUs.\n\
APT::Architecture-Variants \"amd64v3\";\n";
const PCR_CONFIGS: [&str; 2] = [
    r#"{"pcr_bank":"sha256","pcr_ids":"7"}"#,
    r#"{"pcr_bank":"sha1","pcr_ids":"7"}"#,
];

/// Mutable execution context carried across ordered pipeline stages.
#[derive(Debug)]
pub struct ExecutionContext {
    pub before_disk: Option<DiskInfo>,
    pub plan: Option<DiskPlan>,
    pub effective_root_device: Option<DevicePath>,
    pub amd64v3_enabled: bool,
    pub tpm2_bound: bool,
    pub recovery_key_written: bool,
}

impl Default for ExecutionContext {
    fn default() -> Self {
        Self::new()
    }
}

impl ExecutionContext {
    #[must_use]
    pub const fn new() -> Self {
        Self {
            before_disk: None,
            plan: None,
            effective_root_device: None,
            amd64v3_enabled: false,
            tpm2_bound: false,
            recovery_key_written: false,
        }
    }
}

pub fn stage_preflight(
    sys: &dyn SystemBoundary,
    spec: &InstallSpec,
    ctx: &mut ExecutionContext,
) -> Result<()> {
    spec.validate()?;

    let preflight = sys.probe_preflight()?;
    preflight.validate_for_install(spec.allow_old_cpu, MIN_MEMORY_MIB)?;

    if !sys.path_exists(&spec.rootfs_image) {
        return Err(InstallerError::PreflightBlocked {
            reasons: vec![format!("rootfs image '{}' not found", spec.rootfs_image)],
        });
    }

    let disks = sys.probe_disks()?;
    let plan = plan_disk(
        &disks,
        &preflight.findings,
        spec.firmware,
        &spec.target,
        spec.encryption.is_encrypted(),
    )?;

    let before_disk = disks
        .into_iter()
        .find(|d| d.path == plan.disk)
        .ok_or_else(|| {
            InstallerError::VerificationFailed {
                detail: "target disk vanished immediately after planning".to_owned(),
            }
        })?;

    ctx.effective_root_device = Some(plan.root_partition.clone());
    ctx.amd64v3_enabled = preflight.amd64v3_supported;
    ctx.before_disk = Some(before_disk);
    ctx.plan = Some(plan);
    Ok(())
}

pub fn stage_partition_disk(sys: &dyn SystemBoundary, ctx: &ExecutionContext) -> Result<()> {
    let plan = require_plan(ctx)?;

    for op in &plan.operations {
        match op {
            PartitionOp::CreateTable { table } => {
                let flag = match table {
                    TableKind::Gpt => "--wipe-gpt",
                    TableKind::Dos => "--wipe-dos",
                    TableKind::None | TableKind::Unreadable => "--wipe-none",
                };
                sys.run_command(&CommandSpec::new(
                    "sfdisk",
                    vec![flag.to_owned(), plan.disk.as_str().to_owned()],
                ))?;
            }
            PartitionOp::ResizePartition {
                number,
                new_end_sector,
                filesystem,
            } => {
                let part_path = plan.disk.partition_path(*number)?;
                match filesystem {
                    FilesystemKind::Ntfs => {
                        sys.run_command(&CommandSpec::new(
                            "ntfsresize",
                            vec![
                                "--no-progress-bar".to_owned(),
                                "--size".to_owned(),
                                new_end_sector.to_string(),
                                part_path.as_str().to_owned(),
                            ],
                        ))?;
                    }
                    FilesystemKind::Ext2 | FilesystemKind::Ext3 | FilesystemKind::Ext4 => {
                        sys.run_command(&CommandSpec::new(
                            "resize2fs",
                            vec![part_path.as_str().to_owned(), new_end_sector.to_string()],
                        ))?;
                    }
                    _ => {}
                }
                sys.run_command(&CommandSpec::new(
                    "sfdisk",
                    vec![
                        "--resize".to_owned(),
                        number.to_string(),
                        new_end_sector.to_string(),
                        plan.disk.as_str().to_owned(),
                    ],
                ))?;
            }
            PartitionOp::DeletePartition { number } => {
                sys.run_command(&CommandSpec::new(
                    "sfdisk",
                    vec![
                        "--delete".to_owned(),
                        plan.disk.as_str().to_owned(),
                        number.to_string(),
                    ],
                ))?;
            }
            PartitionOp::CreatePartition {
                number,
                start_sector,
                end_sector,
                part_type,
                ..
            } => {
                sys.run_command(&CommandSpec::new(
                    "sfdisk",
                    vec![
                        "--append".to_owned(),
                        format!("{number}:{start_sector}:{end_sector}:{part_type}"),
                        plan.disk.as_str().to_owned(),
                    ],
                ))?;
            }
            PartitionOp::FormatPartition {
                path,
                filesystem,
                label,
            } => {
                format_filesystem(sys, path, filesystem, label)?;
            }
            PartitionOp::ReuseEsp { .. } => {}
        }
    }

    sys.run_command(&CommandSpec::new("udevadm", vec!["settle".to_owned()]))?;
    Ok(())
}

fn format_filesystem(
    sys: &dyn SystemBoundary,
    path: &DevicePath,
    filesystem: &FilesystemKind,
    label: &str,
) -> Result<()> {
    match filesystem {
        FilesystemKind::Vfat => {
            sys.run_command(&CommandSpec::new(
                "mkfs.vfat",
                vec![
                    "-F".to_owned(),
                    "32".to_owned(),
                    "-n".to_owned(),
                    label.to_owned(),
                    path.as_str().to_owned(),
                ],
            ))?;
        }
        FilesystemKind::Ext4 => {
            sys.run_command(&CommandSpec::new(
                "mkfs.ext4",
                vec![
                    "-F".to_owned(),
                    "-L".to_owned(),
                    label.to_owned(),
                    path.as_str().to_owned(),
                ],
            ))?;
        }
        FilesystemKind::Btrfs => {
            sys.run_command(&CommandSpec::new(
                "mkfs.btrfs",
                vec![
                    "-f".to_owned(),
                    "-L".to_owned(),
                    label.to_owned(),
                    path.as_str().to_owned(),
                ],
            ))?;
        }
        _ => {}
    }
    Ok(())
}

pub fn stage_verify_partition_table(sys: &dyn SystemBoundary, ctx: &ExecutionContext) -> Result<()> {
    let plan = require_plan(ctx)?;
    let before = ctx.before_disk.as_ref().ok_or_else(|| {
        InstallerError::VerificationFailed {
            detail: "missing pre-write disk snapshot".to_owned(),
        }
    })?;
    let disks_after = sys.probe_disks()?;
    let after = disks_after
        .iter()
        .find(|d| d.path == plan.disk)
        .ok_or_else(|| InstallerError::VerificationFailed {
            detail: format!("disk '{}' disappeared after partitioning", plan.disk.as_str()),
        })?;
    verify_written_table(before, after, plan)
}

pub fn stage_setup_encryption(
    sys: &dyn SystemBoundary,
    spec: &InstallSpec,
    ctx: &mut ExecutionContext,
    rollback: &mut RollbackStack,
) -> Result<()> {
    let plan = require_plan(ctx)?;
    let EncryptionConfig::Luks2 { passphrase, .. } = &spec.encryption else {
        return Ok(());
    };

    sys.run_command(
        &CommandSpec::new(
            "cryptsetup",
            vec![
                "luksFormat".to_owned(),
                "--type".to_owned(),
                "luks2".to_owned(),
                "--batch-mode".to_owned(),
                "--key-file".to_owned(),
                "-".to_owned(),
                plan.root_partition.as_str().to_owned(),
            ],
        )
        .with_stdin_secret(passphrase.clone()),
    )?;

    sys.run_command(
        &CommandSpec::new(
            "cryptsetup",
            vec![
                "open".to_owned(),
                "--key-file".to_owned(),
                "-".to_owned(),
                plan.root_partition.as_str().to_owned(),
                LUKS_MAPPER_NAME.to_owned(),
            ],
        )
        .with_stdin_secret(passphrase.clone()),
    )?;

    // Register LUKS close immediately so any subsequent error leaves no dangling mapper.
    rollback.push(RollbackAction::CloseLuks {
        mapper_name: LUKS_MAPPER_NAME.to_owned(),
    });

    let mapper_dev = DevicePath::parse(LUKS_MAPPER_PATH)?;
    format_filesystem(sys, &mapper_dev, &FilesystemKind::Btrfs, "RAYE_ROOT")?;
    ctx.effective_root_device = Some(mapper_dev);
    Ok(())
}

pub fn stage_mount_filesystems(
    sys: &dyn SystemBoundary,
    spec: &InstallSpec,
    ctx: &ExecutionContext,
    rollback: &mut RollbackStack,
) -> Result<()> {
    let plan = require_plan(ctx)?;
    let root_dev = ctx.effective_root_device.as_ref().ok_or_else(|| {
        InstallerError::VerificationFailed {
            detail: "effective root device not initialized".to_owned(),
        }
    })?;
    let target = spec.target_mount_root.trim_end_matches('/');

    sys.create_dir_all(target)?;
    rollback.push(RollbackAction::RemoveDir {
        path: target.to_owned(),
    });

    sys.run_command(&CommandSpec::new(
        "mount",
        vec![
            "-t".to_owned(),
            "btrfs".to_owned(),
            "-o".to_owned(),
            BTRFS_MOUNT_OPTIONS.to_owned(),
            root_dev.as_str().to_owned(),
            target.to_owned(),
        ],
    ))?;
    rollback.push(RollbackAction::Unmount {
        mountpoint: target.to_owned(),
    });

    let boot_mp = format!("{target}/boot");
    sys.create_dir_all(&boot_mp)?;
    sys.run_command(&CommandSpec::new(
        "mount",
        vec![plan.boot_partition.as_str().to_owned(), boot_mp.clone()],
    ))?;
    rollback.push(RollbackAction::Unmount {
        mountpoint: boot_mp,
    });

    if let Some(ref esp) = plan.esp_partition {
        let efi_mp = format!("{target}/boot/efi");
        sys.create_dir_all(&efi_mp)?;
        sys.run_command(&CommandSpec::new(
            "mount",
            vec![esp.as_str().to_owned(), efi_mp.clone()],
        ))?;
        rollback.push(RollbackAction::Unmount { mountpoint: efi_mp });
    }

    for pseudo in ["dev", "proc", "sys", "run"] {
        let mp = format!("{target}/{pseudo}");
        sys.create_dir_all(&mp)?;
        sys.run_command(&CommandSpec::new(
            "mount",
            vec!["--bind".to_owned(), format!("/{pseudo}"), mp.clone()],
        ))?;
        rollback.push(RollbackAction::Unmount { mountpoint: mp });
    }

    Ok(())
}

pub fn stage_unpack_rootfs(sys: &dyn SystemBoundary, spec: &InstallSpec) -> Result<()> {
    sys.run_command(&CommandSpec::new(
        "unsquashfs",
        vec![
            "-f".to_owned(),
            "-d".to_owned(),
            spec.target_mount_root.clone(),
            spec.rootfs_image.clone(),
        ],
    ))?;
    Ok(())
}

pub fn stage_configure_base_system(
    sys: &dyn SystemBoundary,
    spec: &InstallSpec,
    ctx: &ExecutionContext,
) -> Result<()> {
    let plan = require_plan(ctx)?;
    let root_dev = ctx.effective_root_device.as_ref().ok_or_else(|| {
        InstallerError::VerificationFailed {
            detail: "effective root device missing".to_owned(),
        }
    })?;
    let target = spec.target_mount_root.trim_end_matches('/');

    let root_uuid = sys.partition_uuid(root_dev)?;
    let boot_uuid = sys.partition_uuid(&plan.boot_partition)?;

    let mut fstab = String::from("# /etc/fstab: generated by Raye Linux installer\n");
    fstab.push_str(&format!(
        "UUID={root_uuid} / btrfs defaults,{BTRFS_MOUNT_OPTIONS} 0 0\n"
    ));
    fstab.push_str(&format!("UUID={boot_uuid} /boot ext4 defaults 0 2\n"));
    if let Some(ref esp) = plan.esp_partition {
        let esp_uuid = sys.partition_uuid(esp)?;
        fstab.push_str(&format!(
            "UUID={esp_uuid} /boot/efi vfat umask=0077 0 2\n"
        ));
    }
    sys.write_file(&format!("{target}/etc/fstab"), fstab.as_bytes(), 0o644)?;

    let mut crypttab = String::from(CRYPTTAB_HEADER);
    if spec.encryption.is_encrypted() {
        let luks_uuid = sys.partition_uuid(&plan.root_partition)?;
        crypttab.push_str(&format!(
            "{LUKS_MAPPER_NAME} UUID={luks_uuid} none luks,discard\n"
        ));
    }
    sys.write_file(&format!("{target}/etc/crypttab"), crypttab.as_bytes(), 0o644)?;

    let hostname_content = format!("{}\n", spec.hostname.as_str());
    sys.write_file(
        &format!("{target}/etc/hostname"),
        hostname_content.as_bytes(),
        0o644,
    )?;

    let hosts_content = format!(
        "127.0.0.1\tlocalhost\n127.0.1.1\t{}\n::1\tlocalhost ip6-localhost ip6-loopback\n",
        spec.hostname.as_str()
    );
    sys.write_file(&format!("{target}/etc/hosts"), hosts_content.as_bytes(), 0o644)?;

    if ctx.amd64v3_enabled {
        sys.write_file(
            &format!("{target}/{APT_AMD64V3_CONF_REL}"),
            APT_AMD64V3_CONF_CONTENT.as_bytes(),
            0o644,
        )?;
    }

    sys.run_command(&CommandSpec::new(
        "systemd-machine-id-setup",
        vec![format!("--root={target}")],
    ))?;

    sys.run_command(&CommandSpec::new(
        "chroot",
        vec![
            target.to_owned(),
            "ln".to_owned(),
            "-sf".to_owned(),
            format!("/usr/share/zoneinfo/{}", spec.timezone),
            "/etc/localtime".to_owned(),
        ],
    ))?;

    Ok(())
}

pub fn stage_configure_user_and_locale(
    sys: &dyn SystemBoundary,
    spec: &InstallSpec,
) -> Result<()> {
    let target = spec.target_mount_root.trim_end_matches('/');

    let locale_conf = format!("LANG={}\n", spec.locale.as_str());
    sys.write_file(
        &format!("{target}/etc/locale.conf"),
        locale_conf.as_bytes(),
        0o644,
    )?;

    let kbd_conf = format!(
        "XKBLAYOUT=\"{}\"\nXKBVARIANT=\"{}\"\n",
        spec.keyboard.layout,
        spec.keyboard.variant.as_deref().unwrap_or("")
    );
    sys.write_file(
        &format!("{target}/etc/default/keyboard"),
        kbd_conf.as_bytes(),
        0o644,
    )?;

    sys.run_command(&CommandSpec::new(
        "chroot",
        vec![
            target.to_owned(),
            "useradd".to_owned(),
            "-m".to_owned(),
            "-G".to_owned(),
            "sudo,adm,audio,video,plugdev,netdev".to_owned(),
            "-s".to_owned(),
            "/bin/bash".to_owned(),
            "-c".to_owned(),
            spec.user.full_name.clone(),
            spec.user.username.as_str().to_owned(),
        ],
    ))?;

    // Pipe "username:password\n" via stdin using a Zeroizing buffer (never in argv!).
    let chpasswd_line = Zeroizing::new(format!(
        "{}:{}\n",
        spec.user.username.as_str(),
        spec.user.password.expose_secret()
    ));
    sys.run_command(
        &CommandSpec::new(
            "chroot",
            vec![target.to_owned(), "chpasswd".to_owned()],
        )
        .with_stdin_secret(SecretString::new((*chpasswd_line).clone())),
    )?;

    Ok(())
}

pub fn stage_configure_recovery_and_tpm(
    sys: &dyn SystemBoundary,
    spec: &InstallSpec,
    ctx: &mut ExecutionContext,
) -> Result<()> {
    let root_partition = require_plan(ctx)?.root_partition.clone();
    let EncryptionConfig::Luks2 {
        passphrase,
        bind_tpm2,
    } = &spec.encryption
    else {
        return Ok(());
    };

    let entropy = sys.generate_entropy_32()?;
    let recovery_key = RecoveryKey::from_entropy(&entropy)?;

    // Feed existing passphrase + newline + new recovery key via stdin.
    let key_exchange = Zeroizing::new(format!(
        "{}\n{}\n",
        passphrase.expose_secret(),
        recovery_key.expose_secret()
    ));
    sys.run_command(
        &CommandSpec::new(
            "cryptsetup",
            vec![
                "luksAddKey".to_owned(),
                "--batch-mode".to_owned(),
                root_partition.as_str().to_owned(),
            ],
        )
        .with_stdin_secret(SecretString::new((*key_exchange).clone())),
    )?;

    let target = spec.target_mount_root.trim_end_matches('/');
    let key_path = format!(
        "{target}/home/{}/.local/share/raye/recovery-key",
        spec.user.username.as_str()
    );
    sys.write_secret_file(&key_path, recovery_key.expose_secret(), 0o600)?;
    ctx.recovery_key_written = true;

    if *bind_tpm2 && sys.path_exists(TPM_DEVICE_PATH) {
        for pcr_json in PCR_CONFIGS {
            let cmd = CommandSpec::new(
                "clevis",
                vec![
                    "luks".to_owned(),
                    "bind".to_owned(),
                    "-f".to_owned(),
                    "-d".to_owned(),
                    root_partition.as_str().to_owned(),
                    "tpm2".to_owned(),
                    pcr_json.to_owned(),
                ],
            )
            .with_stdin_secret(passphrase.clone());
            let out = sys.run_command_status(&cmd)?;
            if out.success() {
                ctx.tpm2_bound = true;
                break;
            }
        }
    }

    Ok(())
}

pub fn stage_install_bootloader(
    sys: &dyn SystemBoundary,
    spec: &InstallSpec,
    ctx: &ExecutionContext,
) -> Result<()> {
    let plan = require_plan(ctx)?;
    let target = spec.target_mount_root.trim_end_matches('/');

    sys.run_command(&CommandSpec::new(
        "chroot",
        vec![
            target.to_owned(),
            "update-initramfs".to_owned(),
            "-u".to_owned(),
            "-k".to_owned(),
            "all".to_owned(),
        ],
    ))?;

    match spec.firmware {
        FirmwareMode::Uefi => {
            sys.run_command(&CommandSpec::new(
                "chroot",
                vec![
                    target.to_owned(),
                    "grub-install".to_owned(),
                    "--target=x86_64-efi".to_owned(),
                    "--efi-directory=/boot/efi".to_owned(),
                    "--bootloader-id=raye".to_owned(),
                    "--recheck".to_owned(),
                ],
            ))?;
        }
        FirmwareMode::Bios => {
            sys.run_command(&CommandSpec::new(
                "chroot",
                vec![
                    target.to_owned(),
                    "grub-install".to_owned(),
                    "--target=i386-pc".to_owned(),
                    "--recheck".to_owned(),
                    plan.disk.as_str().to_owned(),
                ],
            ))?;
        }
    }

    sys.run_command(&CommandSpec::new(
        "chroot",
        vec![target.to_owned(), "update-grub".to_owned()],
    ))?;

    Ok(())
}

pub fn stage_configure_desktop(sys: &dyn SystemBoundary, spec: &InstallSpec) -> Result<()> {
    let target = spec.target_mount_root.trim_end_matches('/');

    if let Some(pkg) = spec.desktop.extra_package() {
        sys.run_command(&CommandSpec::new(
            "chroot",
            vec![
                target.to_owned(),
                "apt-get".to_owned(),
                "install".to_owned(),
                "-y".to_owned(),
                pkg.to_owned(),
            ],
        ))?;
    }

    let sddm_conf = if spec.user.autologin {
        format!(
            "[Autologin]\nUser={}\nSession={}\n",
            spec.user.username.as_str(),
            spec.desktop.wayland_session()
        )
    } else {
        format!("[General]\nDefaultSession={}\n", spec.desktop.wayland_session())
    };
    sys.write_file(
        &format!("{target}/etc/sddm.conf.d/10-raye-session.conf"),
        sddm_conf.as_bytes(),
        0o644,
    )?;

    Ok(())
}

pub fn stage_finalize_and_unmount(
    sys: &dyn SystemBoundary,
    rollback: &mut RollbackStack,
) -> Result<()> {
    sys.run_command(&CommandSpec::new("sync", Vec::new()))?;
    let report = rollback.execute_all(sys);
    if !report.is_clean() {
        let details: Vec<String> = report
            .failures
            .iter()
            .map(|f| format!("{}: {}", f.action, f.detail))
            .collect();
        return Err(InstallerError::io(
            "target",
            "final unmount/close",
            details.join("; "),
        ));
    }
    Ok(())
}

fn require_plan(ctx: &ExecutionContext) -> Result<&DiskPlan> {
    ctx.plan.as_ref().ok_or_else(|| {
        InstallerError::VerificationFailed {
            detail: "disk plan missing from execution context".to_owned(),
        }
    })
}
