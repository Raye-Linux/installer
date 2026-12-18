use std::collections::BTreeSet;

use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::config::{DevicePath, FirmwareMode};
use crate::error::{InstallerError, RefusalCode, Result};
use crate::preflight::{PreflightFinding, PreflightFindingKind};

pub const MIB: u64 = 1024 * 1024;
pub const GIB: u64 = 1024 * 1024 * 1024;

/// Minimum root space Raye requires (25 GiB).
pub const RAYE_MINIMUM: u64 = 25 * GIB;
/// Standard EFI System Partition size when Raye creates one (1 GiB).
pub const ESP_SIZE: u64 = GIB;
/// Minimum acceptable existing ESP size (64 MiB; Windows creates ~95 MiB).
pub const ESP_MINIMUM: u64 = 64 * MIB;
/// Dedicated ext4 `/boot` partition size (2 GiB; GRUB cannot write `recordfail` to btrfs).
pub const BOOT_SIZE: u64 = 2 * GIB;
/// BIOS boot partition size on GPT disks booted in legacy BIOS mode (2 MiB).
pub const BIOS_BOOT_SIZE: u64 = 2 * MIB;
/// Total minimum space needed for `/boot` + `/` regardless of encryption toggle.
pub const RAYE_NEEDS: u64 = RAYE_MINIMUM + BOOT_SIZE;
/// Safety headroom left for Windows when shrinking NTFS.
pub const WINDOWS_ROOM: u64 = 10 * GIB;
/// Safety headroom left for another Linux when shrinking ext2/3/4/btrfs.
pub const LINUX_ROOM: u64 = 10 * GIB;
/// Safety margin retained during "Replace and keep my files" copy phase.
pub const KEEP_MARGIN: u64 = 2 * GIB;
/// Partition alignment boundary (1 MiB).
pub const ALIGN_BYTES: u64 = MIB;

/// MBR constraints.
pub const DOS_SLOTS: usize = 4;
pub const DOS_LIMIT_SECTORS: u64 = 1u64 << 32;

/// Partition type GUIDs / MBR type IDs.
pub const ESP_TYPE: &str = "C12A7328-F81F-11D2-BA4B-00A0C93EC93B";
pub const BIOS_BOOT_TYPE: &str = "21686148-6449-6E6F-744E-656564454649";
pub const LINUX_TYPE: &str = "0FC63DAF-8483-4772-8E79-3D69D8477DE4";
pub const MS_RESERVED_TYPE: &str = "E3C9E316-0B5C-4DB8-817D-F92DF00215AE";
pub const MS_RECOVERY_TYPE: &str = "DE94BBA4-06D1-4D40-A16A-BFD50179D6AC";

const PROTECTED_TYPES: &[&str] = &[
    ESP_TYPE,
    MS_RESERVED_TYPE,
    MS_RECOVERY_TYPE,
    BIOS_BOOT_TYPE,
    "EF",
    "27",
];

const DOS_EXTENDED_TYPES: &[&str] = &["5", "F", "85", "05", "0F"];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum TableKind {
    Gpt,
    Dos,
    /// Disk has no partition table (genuinely empty / zeroed).
    None,
    /// Partition table could not be read — never treated as empty!
    Unreadable,
}

#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum FilesystemKind {
    Ext2,
    Ext3,
    Ext4,
    Btrfs,
    Ntfs,
    Vfat,
    Xfs,
    Swap,
    Luks,
    Lvm2,
    BitLocker,
    Unformatted,
    Other(String),
}

impl FilesystemKind {
    #[must_use]
    pub fn is_linux_resizable(&self) -> bool {
        matches!(self, Self::Ext2 | Self::Ext3 | Self::Ext4 | Self::Btrfs)
    }

    #[must_use]
    pub fn is_resizable(&self) -> bool {
        self.is_linux_resizable() || matches!(self, Self::Ntfs)
    }

    #[must_use]
    pub fn never_shrunk_reason(&self) -> Option<&'static str> {
        match self {
            Self::Xfs => Some("xfs cannot be shrunk"),
            Self::Luks => Some("encrypted LUKS volumes cannot be shrunk automatically"),
            Self::Lvm2 => Some("LVM2 physical volumes cannot be shrunk automatically"),
            Self::BitLocker => Some("BitLocker volumes cannot be shrunk"),
            _ => None,
        }
    }
}

/// Cryptographic SHA-256 fingerprint of a disk's partition table.
///
/// Prevents TOCTOU races between probing the disk and applying destructive writes.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(transparent)]
pub struct DiskFingerprint(String);

impl DiskFingerprint {
    #[must_use]
    pub fn as_str(&self) -> &str {
        self.0.as_str()
    }

    #[must_use]
    pub fn from_raw_hex(hex: String) -> Self {
        Self(hex)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PartitionInfo {
    pub number: u32,
    pub path: DevicePath,
    pub start_sector: u64,
    pub end_sector: u64,
    /// Uppercase GPT type GUID or MBR type hex code.
    pub part_type: String,
    pub filesystem: FilesystemKind,
    /// Minimum bytes required by the filesystem according to `ntfsresize` / `resize2fs` / `btrfs`.
    pub min_fs_bytes: Option<u64>,
    pub label: Option<String>,
}

impl PartitionInfo {
    /// Partition length in bytes using checked arithmetic.
    pub fn size_bytes(&self, sector_size: u64) -> Result<u64> {
        let sectors = self
            .end_sector
            .checked_sub(self.start_sector)
            .and_then(|d| d.checked_add(1))
            .ok_or_else(|| {
                InstallerError::refused(
                    RefusalCode::ArithmeticOverflow,
                    format!("invalid sector range on partition {}", self.number),
                )
            })?;
        sectors.checked_mul(sector_size).ok_or_else(|| {
            InstallerError::refused(
                RefusalCode::ArithmeticOverflow,
                format!("byte size overflow on partition {}", self.number),
            )
        })
    }

    #[must_use]
    pub fn is_protected_system_partition(&self) -> bool {
        let upper = self.part_type.to_ascii_uppercase();
        PROTECTED_TYPES.contains(&upper.as_str())
    }

    #[must_use]
    pub fn is_esp(&self) -> bool {
        let upper = self.part_type.to_ascii_uppercase();
        (upper == ESP_TYPE || upper == "EF") && self.filesystem == FilesystemKind::Vfat
    }

    #[must_use]
    pub fn is_dos_extended(&self) -> bool {
        let upper = self.part_type.to_ascii_uppercase();
        DOS_EXTENDED_TYPES.contains(&upper.as_str())
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DiskInfo {
    pub path: DevicePath,
    pub model: String,
    pub size_bytes: u64,
    pub sector_size: u64,
    pub table: TableKind,
    pub is_live_media: bool,
    pub is_removable: bool,
    pub partitions: Vec<PartitionInfo>,
}

impl DiskInfo {
    #[must_use]
    pub fn total_sectors(&self) -> u64 {
        self.size_bytes.checked_div(self.sector_size).unwrap_or(0)
    }

    /// Computes a deterministic SHA-256 fingerprint of this disk's current layout.
    #[must_use]
    pub fn fingerprint(&self) -> DiskFingerprint {
        let mut hasher = Sha256::new();
        hasher.update(self.path.as_str().as_bytes());
        hasher.update(b"|");
        hasher.update(self.size_bytes.to_le_bytes());
        hasher.update(self.sector_size.to_le_bytes());
        let table_tag: u8 = match self.table {
            TableKind::Gpt => 1,
            TableKind::Dos => 2,
            TableKind::None => 3,
            TableKind::Unreadable => 4,
        };
        hasher.update([table_tag]);

        let mut sorted: Vec<&PartitionInfo> = self.partitions.iter().collect();
        sorted.sort_by_key(|p| p.number);
        for p in sorted {
            hasher.update(p.number.to_le_bytes());
            hasher.update(p.start_sector.to_le_bytes());
            hasher.update(p.end_sector.to_le_bytes());
            hasher.update(p.part_type.to_ascii_uppercase().as_bytes());
            hasher.update(b"|");
        }
        DiskFingerprint(hex::encode(hasher.finalize()))
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "mode", rename_all = "kebab-case")]
pub enum InstallMode {
    /// Wipe disk and create fresh GPT layout for Raye Linux.
    Erase,
    /// Install into a contiguous unallocated region.
    FreeSpace {
        start_sector: u64,
        end_sector: u64,
    },
    /// Shrink an existing NTFS or Linux partition and install in the freed space.
    Shrink {
        partition_number: u32,
        new_size_bytes: u64,
    },
    /// Replace an existing non-protected partition with Raye Linux.
    Replace { partition_number: u32 },
    /// Replace an existing OS while keeping user files (requires room for two copies first).
    KeepFiles {
        partition_number: u32,
        user_data_bytes: u64,
    },
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct InstallTargetRequest {
    pub disk: DevicePath,
    pub expected_fingerprint: DiskFingerprint,
    pub mode: InstallMode,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum PartitionRole {
    Esp,
    BiosBoot,
    Boot,
    Root,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "op", rename_all = "kebab-case")]
pub enum PartitionOp {
    CreateTable {
        table: TableKind,
    },
    ResizePartition {
        number: u32,
        new_end_sector: u64,
        filesystem: FilesystemKind,
    },
    DeletePartition {
        number: u32,
    },
    CreatePartition {
        number: u32,
        role: PartitionRole,
        start_sector: u64,
        end_sector: u64,
        part_type: String,
    },
    FormatPartition {
        path: DevicePath,
        filesystem: FilesystemKind,
        label: String,
    },
    ReuseEsp {
        path: DevicePath,
    },
}

/// Verified, immutable disk modification plan ready to hand to the execution engine.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DiskPlan {
    pub disk: DevicePath,
    pub expected_fingerprint: DiskFingerprint,
    pub firmware: FirmwareMode,
    pub wipes_entire_disk: bool,
    pub touched_partitions: BTreeSet<u32>,
    pub operations: Vec<PartitionOp>,
    pub esp_partition: Option<DevicePath>,
    pub bios_boot_partition: Option<DevicePath>,
    pub boot_partition: DevicePath,
    pub root_partition: DevicePath,
    pub encrypt_root: bool,
}

/// Checked sector alignment helpers.
pub fn align_up(sector: u64, align_sectors: u64) -> Result<u64> {
    if align_sectors == 0 {
        return Err(InstallerError::refused(
            RefusalCode::ArithmeticOverflow,
            "alignment cannot be zero",
        ));
    }
    sector
        .checked_add(align_sectors - 1)
        .map(|v| (v / align_sectors) * align_sectors)
        .ok_or_else(|| {
            InstallerError::refused(
                RefusalCode::ArithmeticOverflow,
                "sector align_up overflow",
            )
        })
}

pub fn align_down(sector: u64, align_sectors: u64) -> Result<u64> {
    if align_sectors == 0 {
        return Err(InstallerError::refused(
            RefusalCode::ArithmeticOverflow,
            "alignment cannot be zero",
        ));
    }
    Ok((sector / align_sectors) * align_sectors)
}

fn bytes_to_sectors_ceil(bytes: u64, sector_size: u64) -> Result<u64> {
    if sector_size == 0 {
        return Err(InstallerError::refused(
            RefusalCode::ArithmeticOverflow,
            "sector size cannot be zero",
        ));
    }
    bytes
        .checked_add(sector_size - 1)
        .map(|v| v / sector_size)
        .ok_or_else(|| {
            InstallerError::refused(
                RefusalCode::ArithmeticOverflow,
                "byte-to-sector conversion overflow",
            )
        })
}

/// Pure Raye disk planner: enforces every safety invariant without touching hardware.
pub fn plan_disk(
    disks: &[DiskInfo],
    preflight: &[PreflightFinding],
    firmware: FirmwareMode,
    req: &InstallTargetRequest,
    encrypt_root: bool,
) -> Result<DiskPlan> {
    let disk = disks
        .iter()
        .find(|d| d.path == req.disk)
        .ok_or_else(|| {
            InstallerError::refused(
                RefusalCode::DiskNotFound,
                format!("disk '{}' not present in probe", req.disk.as_str()),
            )
        })?;

    if disk.is_live_media {
        return Err(InstallerError::refused(
            RefusalCode::LiveMediaProtected,
            format!("refusing to target live boot media '{}'", disk.path.as_str()),
        ));
    }

    if disk.sector_size == 0 || !disk.sector_size.is_power_of_two() || disk.sector_size < 512 {
        return Err(InstallerError::refused(
            RefusalCode::TableUnreadable,
            format!("invalid logical sector size {} on '{}'", disk.sector_size, disk.path.as_str()),
        ));
    }

    if disk.table == TableKind::Unreadable {
        return Err(InstallerError::refused(
            RefusalCode::TableUnreadable,
            format!("partition table on '{}' could not be read", disk.path.as_str()),
        ));
    }

    let current_fp = disk.fingerprint();
    if current_fp != req.expected_fingerprint {
        return Err(InstallerError::refused(
            RefusalCode::DiskChanged,
            format!(
                "disk '{}' layout changed since probe (expected {}, got {})",
                disk.path.as_str(),
                req.expected_fingerprint.as_str(),
                current_fp.as_str()
            ),
        ));
    }

    // Refuse non-erase operations on disks containing a hibernated Linux swap partition.
    if !matches!(req.mode, InstallMode::Erase) {
        let has_hibernated_swap = preflight.iter().any(|f| {
            f.kind == PreflightFindingKind::LinuxHibernated
                && disk.partitions.iter().any(|p| p.path == f.device)
        });
        if has_hibernated_swap {
            return Err(InstallerError::refused(
                RefusalCode::ShrinkBlocked,
                format!(
                    "disk '{}' contains a hibernated Linux swap partition",
                    disk.path.as_str()
                ),
            ));
        }
    }

    match &req.mode {
        InstallMode::Erase => plan_erase(disk, firmware, current_fp, encrypt_root),
        InstallMode::FreeSpace {
            start_sector,
            end_sector,
        } => plan_in_region(
            disk,
            firmware,
            current_fp,
            *start_sector,
            *end_sector,
            BTreeSet::new(),
            Vec::new(),
            encrypt_root,
        ),
        InstallMode::Shrink {
            partition_number,
            new_size_bytes,
        } => plan_shrink(
            disk,
            preflight,
            firmware,
            current_fp,
            *partition_number,
            *new_size_bytes,
            encrypt_root,
        ),
        InstallMode::Replace { partition_number } => {
            plan_replace(disk, firmware, current_fp, *partition_number, encrypt_root)
        }
        InstallMode::KeepFiles {
            partition_number,
            user_data_bytes,
        } => plan_keep_files(
            disk,
            preflight,
            firmware,
            current_fp,
            *partition_number,
            *user_data_bytes,
            encrypt_root,
        ),
    }
}

fn plan_erase(
    disk: &DiskInfo,
    firmware: FirmwareMode,
    fingerprint: DiskFingerprint,
    encrypt_root: bool,
) -> Result<DiskPlan> {
    let align_sectors = bytes_to_sectors_ceil(ALIGN_BYTES, disk.sector_size)?;
    let total_sectors = disk.total_sectors();
    let gpt_backup_sectors = align_sectors; // conservative 1 MiB tail reserve
    let usable_end = total_sectors
        .checked_sub(gpt_backup_sectors)
        .and_then(|s| s.checked_sub(1))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::DiskTooSmall, "disk too small for GPT headers")
        })?;

    let boot_part_extra = match firmware {
        FirmwareMode::Uefi => ESP_SIZE,
        FirmwareMode::Bios => BIOS_BOOT_SIZE,
    };
    let required_bytes = RAYE_NEEDS
        .checked_add(boot_part_extra)
        .and_then(|v| v.checked_add(2 * ALIGN_BYTES))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "required size overflow")
        })?;

    if disk.size_bytes < required_bytes {
        return Err(InstallerError::refused(
            RefusalCode::DiskTooSmall,
            format!(
                "disk '{}' is {} bytes, requires at least {} bytes",
                disk.path.as_str(),
                disk.size_bytes,
                required_bytes
            ),
        ));
    }

    let mut ops = vec![PartitionOp::CreateTable {
        table: TableKind::Gpt,
    }];
    let mut cursor = align_sectors;

    let (esp_partition, bios_boot_partition) = match firmware {
        FirmwareMode::Uefi => {
            let esp_sectors = bytes_to_sectors_ceil(ESP_SIZE, disk.sector_size)?;
            let esp_end = cursor
                .checked_add(esp_sectors)
                .and_then(|v| v.checked_sub(1))
                .ok_or_else(|| {
                    InstallerError::refused(RefusalCode::ArithmeticOverflow, "ESP end overflow")
                })?;
            let esp_path = disk.path.partition_path(1)?;
            ops.push(PartitionOp::CreatePartition {
                number: 1,
                role: PartitionRole::Esp,
                start_sector: cursor,
                end_sector: esp_end,
                part_type: ESP_TYPE.to_owned(),
            });
            ops.push(PartitionOp::FormatPartition {
                path: esp_path.clone(),
                filesystem: FilesystemKind::Vfat,
                label: "RAYE_EFI".to_owned(),
            });
            cursor = align_up(
                esp_end.checked_add(1).ok_or_else(|| {
                    InstallerError::refused(RefusalCode::ArithmeticOverflow, "cursor overflow")
                })?,
                align_sectors,
            )?;
            (Some(esp_path), None)
        }
        FirmwareMode::Bios => {
            let bios_sectors = bytes_to_sectors_ceil(BIOS_BOOT_SIZE, disk.sector_size)?;
            let bios_end = cursor
                .checked_add(bios_sectors)
                .and_then(|v| v.checked_sub(1))
                .ok_or_else(|| {
                    InstallerError::refused(RefusalCode::ArithmeticOverflow, "BIOS end overflow")
                })?;
            let bios_path = disk.path.partition_path(1)?;
            ops.push(PartitionOp::CreatePartition {
                number: 1,
                role: PartitionRole::BiosBoot,
                start_sector: cursor,
                end_sector: bios_end,
                part_type: BIOS_BOOT_TYPE.to_owned(),
            });
            cursor = align_up(
                bios_end.checked_add(1).ok_or_else(|| {
                    InstallerError::refused(RefusalCode::ArithmeticOverflow, "cursor overflow")
                })?,
                align_sectors,
            )?;
            (None, Some(bios_path))
        }
    };

    let boot_sectors = bytes_to_sectors_ceil(BOOT_SIZE, disk.sector_size)?;
    let boot_end = cursor
        .checked_add(boot_sectors)
        .and_then(|v| v.checked_sub(1))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "boot end overflow")
        })?;
    let boot_path = disk.path.partition_path(2)?;
    ops.push(PartitionOp::CreatePartition {
        number: 2,
        role: PartitionRole::Boot,
        start_sector: cursor,
        end_sector: boot_end,
        part_type: LINUX_TYPE.to_owned(),
    });
    ops.push(PartitionOp::FormatPartition {
        path: boot_path.clone(),
        filesystem: FilesystemKind::Ext4,
        label: "RAYE_BOOT".to_owned(),
    });

    let root_start = align_up(
        boot_end.checked_add(1).ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "root start overflow")
        })?,
        align_sectors,
    )?;
    let root_end = align_down(usable_end, align_sectors)?
        .checked_sub(1)
        .unwrap_or(usable_end);
    if root_end <= root_start {
        return Err(InstallerError::refused(
            RefusalCode::DiskTooSmall,
            "not enough space left for root partition",
        ));
    }
    let root_bytes = root_end
        .checked_sub(root_start)
        .and_then(|s| s.checked_add(1))
        .and_then(|s| s.checked_mul(disk.sector_size))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "root size overflow")
        })?;
    if root_bytes < RAYE_MINIMUM {
        return Err(InstallerError::refused(
            RefusalCode::DiskTooSmall,
            format!(
                "root partition would be {} bytes, minimum is {} bytes",
                root_bytes, RAYE_MINIMUM
            ),
        ));
    }

    let root_path = disk.path.partition_path(3)?;
    ops.push(PartitionOp::CreatePartition {
        number: 3,
        role: PartitionRole::Root,
        start_sector: root_start,
        end_sector: root_end,
        part_type: LINUX_TYPE.to_owned(),
    });
    if !encrypt_root {
        ops.push(PartitionOp::FormatPartition {
            path: root_path.clone(),
            filesystem: FilesystemKind::Btrfs,
            label: "RAYE_ROOT".to_owned(),
        });
    }

    let mut touched = BTreeSet::new();
    touched.insert(1);
    touched.insert(2);
    touched.insert(3);

    Ok(DiskPlan {
        disk: disk.path.clone(),
        expected_fingerprint: fingerprint,
        firmware,
        wipes_entire_disk: true,
        touched_partitions: touched,
        operations: ops,
        esp_partition,
        bios_boot_partition,
        boot_partition: boot_path,
        root_partition: root_path,
        encrypt_root,
    })
}

fn find_existing_valid_esp(disk: &DiskInfo) -> Result<Option<DevicePath>> {
    for part in &disk.partitions {
        if part.is_esp() && part.size_bytes(disk.sector_size)? >= ESP_MINIMUM {
            return Ok(Some(part.path.clone()));
        }
    }
    Ok(None)
}

fn check_dos_constraints(
    disk: &DiskInfo,
    new_partitions_needed: usize,
    removed_partitions: usize,
    max_end_sector: u64,
) -> Result<()> {
    if disk.table != TableKind::Dos {
        return Ok(());
    }
    if disk.partitions.iter().any(PartitionInfo::is_dos_extended) {
        return Err(InstallerError::refused(
            RefusalCode::MbrExtendedUnsupported,
            "MBR disk contains an extended partition; only Erase mode is supported",
        ));
    }
    let remaining = disk.partitions.len().saturating_sub(removed_partitions);
    if remaining.saturating_add(new_partitions_needed) > DOS_SLOTS {
        return Err(InstallerError::refused(
            RefusalCode::MbrSlotLimit,
            format!(
                "MBR supports at most {DOS_SLOTS} primary partitions (existing {remaining} + needed {new_partitions_needed})"
            ),
        ));
    }
    if max_end_sector >= DOS_LIMIT_SECTORS {
        return Err(InstallerError::refused(
            RefusalCode::MbrSectorLimit,
            "partition exceeds MBR 32-bit sector limit (2 TiB)",
        ));
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn plan_in_region(
    disk: &DiskInfo,
    firmware: FirmwareMode,
    fingerprint: DiskFingerprint,
    start_sector: u64,
    end_sector: u64,
    mut touched: BTreeSet<u32>,
    mut ops: Vec<PartitionOp>,
    encrypt_root: bool,
) -> Result<DiskPlan> {
    if disk.table == TableKind::None {
        return Err(InstallerError::refused(
            RefusalCode::FirmwareMismatch,
            "disk has no partition table; use Erase mode to initialize GPT",
        ));
    }

    if end_sector <= start_sector || end_sector >= disk.total_sectors() {
        return Err(InstallerError::refused(
            RefusalCode::NotEnoughFreeSpace,
            "target sector range is out of bounds",
        ));
    }

    // Verify region does not overlap any untouched existing partition.
    for p in &disk.partitions {
        if !touched.contains(&p.number)
            && !(end_sector < p.start_sector || start_sector > p.end_sector)
        {
            return Err(InstallerError::refused(
                RefusalCode::NotEnoughFreeSpace,
                format!("region overlaps existing partition {}", p.number),
            ));
        }
    }

    let align_sectors = bytes_to_sectors_ceil(ALIGN_BYTES, disk.sector_size)?;
    let existing_esp = match firmware {
        FirmwareMode::Uefi => find_existing_valid_esp(disk)?,
        FirmwareMode::Bios => None,
    };
    let need_new_esp = firmware == FirmwareMode::Uefi && existing_esp.is_none();
    let need_bios_boot = firmware == FirmwareMode::Bios
        && disk.table == TableKind::Gpt
        && !disk
            .partitions
            .iter()
            .any(|p| p.part_type.eq_ignore_ascii_case(BIOS_BOOT_TYPE));

    let extra_partitions = usize::from(need_new_esp) + usize::from(need_bios_boot);
    let new_partitions_needed = 2usize.saturating_add(extra_partitions);
    let removed_count = ops
        .iter()
        .filter(|op| matches!(op, PartitionOp::DeletePartition { .. }))
        .count();
    check_dos_constraints(disk, new_partitions_needed, removed_count, end_sector)?;

    let mut next_num = disk
        .partitions
        .iter()
        .map(|p| p.number)
        .max()
        .unwrap_or(0)
        .checked_add(1)
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "partition number overflow")
        })?;

    let mut cursor = align_up(start_sector, align_sectors)?;
    let mut esp_partition = None;
    let mut bios_boot_partition = None;

    if let Some(esp_path) = existing_esp {
        ops.push(PartitionOp::ReuseEsp {
            path: esp_path.clone(),
        });
        esp_partition = Some(esp_path);
    } else if need_new_esp {
        let esp_sectors = bytes_to_sectors_ceil(ESP_SIZE, disk.sector_size)?;
        let esp_end = cursor
            .checked_add(esp_sectors)
            .and_then(|v| v.checked_sub(1))
            .ok_or_else(|| {
                InstallerError::refused(RefusalCode::ArithmeticOverflow, "ESP end overflow")
            })?;
        let path = disk.path.partition_path(next_num)?;
        touched.insert(next_num);
        ops.push(PartitionOp::CreatePartition {
            number: next_num,
            role: PartitionRole::Esp,
            start_sector: cursor,
            end_sector: esp_end,
            part_type: ESP_TYPE.to_owned(),
        });
        ops.push(PartitionOp::FormatPartition {
            path: path.clone(),
            filesystem: FilesystemKind::Vfat,
            label: "RAYE_EFI".to_owned(),
        });
        esp_partition = Some(path);
        next_num = next_num.checked_add(1).ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "partition number overflow")
        })?;
        cursor = align_up(
            esp_end.checked_add(1).ok_or_else(|| {
                InstallerError::refused(RefusalCode::ArithmeticOverflow, "cursor overflow")
            })?,
            align_sectors,
        )?;
    } else if need_bios_boot {
        let bios_sectors = bytes_to_sectors_ceil(BIOS_BOOT_SIZE, disk.sector_size)?;
        let bios_end = cursor
            .checked_add(bios_sectors)
            .and_then(|v| v.checked_sub(1))
            .ok_or_else(|| {
                InstallerError::refused(RefusalCode::ArithmeticOverflow, "BIOS end overflow")
            })?;
        let path = disk.path.partition_path(next_num)?;
        touched.insert(next_num);
        ops.push(PartitionOp::CreatePartition {
            number: next_num,
            role: PartitionRole::BiosBoot,
            start_sector: cursor,
            end_sector: bios_end,
            part_type: BIOS_BOOT_TYPE.to_owned(),
        });
        bios_boot_partition = Some(path);
        next_num = next_num.checked_add(1).ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "partition number overflow")
        })?;
        cursor = align_up(
            bios_end.checked_add(1).ok_or_else(|| {
                InstallerError::refused(RefusalCode::ArithmeticOverflow, "cursor overflow")
            })?,
            align_sectors,
        )?;
    }

    let boot_sectors = bytes_to_sectors_ceil(BOOT_SIZE, disk.sector_size)?;
    let boot_end = cursor
        .checked_add(boot_sectors)
        .and_then(|v| v.checked_sub(1))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "boot end overflow")
        })?;
    if boot_end >= end_sector {
        return Err(InstallerError::refused(
            RefusalCode::NotEnoughFreeSpace,
            "region too small to fit /boot and /",
        ));
    }
    let boot_path = disk.path.partition_path(next_num)?;
    touched.insert(next_num);
    ops.push(PartitionOp::CreatePartition {
        number: next_num,
        role: PartitionRole::Boot,
        start_sector: cursor,
        end_sector: boot_end,
        part_type: if disk.table == TableKind::Dos {
            "83".to_owned()
        } else {
            LINUX_TYPE.to_owned()
        },
    });
    ops.push(PartitionOp::FormatPartition {
        path: boot_path.clone(),
        filesystem: FilesystemKind::Ext4,
        label: "RAYE_BOOT".to_owned(),
    });
    next_num = next_num.checked_add(1).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "partition number overflow")
    })?;

    let root_start = align_up(
        boot_end.checked_add(1).ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "root start overflow")
        })?,
        align_sectors,
    )?;
    if end_sector <= root_start {
        return Err(InstallerError::refused(
            RefusalCode::NotEnoughFreeSpace,
            "not enough free space left for root partition",
        ));
    }
    let root_bytes = end_sector
        .checked_sub(root_start)
        .and_then(|s| s.checked_add(1))
        .and_then(|s| s.checked_mul(disk.sector_size))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "root size overflow")
        })?;
    if root_bytes < RAYE_MINIMUM {
        return Err(InstallerError::refused(
            RefusalCode::NotEnoughFreeSpace,
            format!(
                "free space yields {} bytes for root, minimum is {} bytes",
                root_bytes, RAYE_MINIMUM
            ),
        ));
    }

    let root_path = disk.path.partition_path(next_num)?;
    touched.insert(next_num);
    ops.push(PartitionOp::CreatePartition {
        number: next_num,
        role: PartitionRole::Root,
        start_sector: root_start,
        end_sector,
        part_type: if disk.table == TableKind::Dos {
            "83".to_owned()
        } else {
            LINUX_TYPE.to_owned()
        },
    });
    if !encrypt_root {
        ops.push(PartitionOp::FormatPartition {
            path: root_path.clone(),
            filesystem: FilesystemKind::Btrfs,
            label: "RAYE_ROOT".to_owned(),
        });
    }

    Ok(DiskPlan {
        disk: disk.path.clone(),
        expected_fingerprint: fingerprint,
        firmware,
        wipes_entire_disk: false,
        touched_partitions: touched,
        operations: ops,
        esp_partition,
        bios_boot_partition,
        boot_partition: boot_path,
        root_partition: root_path,
        encrypt_root,
    })
}

fn find_partition(disk: &DiskInfo, number: u32) -> Result<&PartitionInfo> {
    disk.partitions
        .iter()
        .find(|p| p.number == number)
        .ok_or_else(|| {
            InstallerError::refused(
                RefusalCode::PartitionNotFound,
                format!("partition {number} not found on '{}'", disk.path.as_str()),
            )
        })
}

fn ensure_shrinkable(part: &PartitionInfo, preflight: &[PreflightFinding]) -> Result<u64> {
    if part.is_protected_system_partition() {
        return Err(InstallerError::refused(
            RefusalCode::PartitionProtected,
            format!("partition {} is a protected system partition", part.number),
        ));
    }
    if let Some(reason) = part.filesystem.never_shrunk_reason() {
        return Err(InstallerError::refused(
            RefusalCode::FilesystemNotShrinkable,
            reason,
        ));
    }
    if !part.filesystem.is_resizable() {
        return Err(InstallerError::refused(
            RefusalCode::FilesystemNotShrinkable,
            format!("filesystem {:?} is not resizable", part.filesystem),
        ));
    }
    if let Some(blocker) = preflight
        .iter()
        .find(|f| f.device == part.path && f.kind.blocks_shrink())
    {
        return Err(InstallerError::refused(
            RefusalCode::ShrinkBlocked,
            format!(
                "preflight blocked shrink of '{}': {:?} ({})",
                part.path.as_str(),
                blocker.kind,
                blocker.detail
            ),
        ));
    }
    part.min_fs_bytes.ok_or_else(|| {
        InstallerError::refused(
            RefusalCode::ShrinkBlocked,
            format!(
                "minimum filesystem size unknown for '{}'; refusing unsafe shrink",
                part.path.as_str()
            ),
        )
    })
}

fn plan_shrink(
    disk: &DiskInfo,
    preflight: &[PreflightFinding],
    firmware: FirmwareMode,
    fingerprint: DiskFingerprint,
    partition_number: u32,
    new_size_bytes: u64,
    encrypt_root: bool,
) -> Result<DiskPlan> {
    let part = find_partition(disk, partition_number)?;
    let min_fs = ensure_shrinkable(part, preflight)?;
    let current_bytes = part.size_bytes(disk.sector_size)?;
    let room = if part.filesystem == FilesystemKind::Ntfs {
        WINDOWS_ROOM
    } else {
        LINUX_ROOM
    };
    let min_allowed = min_fs.checked_add(room).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "min shrink size overflow")
    })?;

    if new_size_bytes < min_allowed {
        return Err(InstallerError::refused(
            RefusalCode::ShrinkBelowMinimum,
            format!(
                "requested size {new_size_bytes} bytes is below safe minimum {min_allowed} bytes"
            ),
        ));
    }
    if new_size_bytes >= current_bytes {
        return Err(InstallerError::refused(
            RefusalCode::NotEnoughFreeSpace,
            "shrink target must be smaller than current partition size",
        ));
    }

    let freed_bytes = current_bytes.checked_sub(new_size_bytes).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "freed bytes underflow")
    })?;
    if freed_bytes < RAYE_NEEDS {
        return Err(InstallerError::refused(
            RefusalCode::NotEnoughFreeSpace,
            format!("shrink frees {freed_bytes} bytes, Raye needs at least {RAYE_NEEDS} bytes"),
        ));
    }

    let new_sectors = bytes_to_sectors_ceil(new_size_bytes, disk.sector_size)?;
    let new_end = part
        .start_sector
        .checked_add(new_sectors)
        .and_then(|v| v.checked_sub(1))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "new_end overflow")
        })?;
    let free_start = new_end.checked_add(1).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "free_start overflow")
    })?;

    let mut touched = BTreeSet::new();
    touched.insert(part.number);
    let ops = vec![PartitionOp::ResizePartition {
        number: part.number,
        new_end_sector: new_end,
        filesystem: part.filesystem.clone(),
    }];

    plan_in_region(
        disk,
        firmware,
        fingerprint,
        free_start,
        part.end_sector,
        touched,
        ops,
        encrypt_root,
    )
}

fn plan_replace(
    disk: &DiskInfo,
    firmware: FirmwareMode,
    fingerprint: DiskFingerprint,
    partition_number: u32,
    encrypt_root: bool,
) -> Result<DiskPlan> {
    let part = find_partition(disk, partition_number)?;
    if part.is_protected_system_partition() {
        return Err(InstallerError::refused(
            RefusalCode::PartitionProtected,
            format!("cannot replace protected partition {}", part.number),
        ));
    }
    let mut touched = BTreeSet::new();
    touched.insert(part.number);
    let ops = vec![PartitionOp::DeletePartition {
        number: part.number,
    }];
    plan_in_region(
        disk,
        firmware,
        fingerprint,
        part.start_sector,
        part.end_sector,
        touched,
        ops,
        encrypt_root,
    )
}

/// "Replace and keep my files" safety rule: never delete anything before it is copied.
/// The partition must have room for two copies of the user's files + KEEP_MARGIN + RAYE_NEEDS.
fn plan_keep_files(
    disk: &DiskInfo,
    preflight: &[PreflightFinding],
    firmware: FirmwareMode,
    fingerprint: DiskFingerprint,
    partition_number: u32,
    user_data_bytes: u64,
    encrypt_root: bool,
) -> Result<DiskPlan> {
    let part = find_partition(disk, partition_number)?;
    let min_fs = ensure_shrinkable(part, preflight)?;
    let current_bytes = part.size_bytes(disk.sector_size)?;

    let temp_old_size = min_fs.checked_add(KEEP_MARGIN).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "keep temp size overflow")
    })?;
    let raye_with_copy = RAYE_NEEDS.checked_add(user_data_bytes).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "keep copy size overflow")
    })?;
    let total_needed = temp_old_size.checked_add(raye_with_copy).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "keep total size overflow")
    })?;

    if current_bytes < total_needed {
        return Err(InstallerError::refused(
            RefusalCode::KeepInsufficientSpace,
            format!(
                "keep-files requires {total_needed} bytes for two-copy safety, partition has {current_bytes} bytes"
            ),
        ));
    }

    let temp_sectors = bytes_to_sectors_ceil(temp_old_size, disk.sector_size)?;
    let new_end = part
        .start_sector
        .checked_add(temp_sectors)
        .and_then(|v| v.checked_sub(1))
        .ok_or_else(|| {
            InstallerError::refused(RefusalCode::ArithmeticOverflow, "keep new_end overflow")
        })?;
    let free_start = new_end.checked_add(1).ok_or_else(|| {
        InstallerError::refused(RefusalCode::ArithmeticOverflow, "keep free_start overflow")
    })?;

    let mut touched = BTreeSet::new();
    touched.insert(part.number);
    let ops = vec![PartitionOp::ResizePartition {
        number: part.number,
        new_end_sector: new_end,
        filesystem: part.filesystem.clone(),
    }];

    plan_in_region(
        disk,
        firmware,
        fingerprint,
        free_start,
        part.end_sector,
        touched,
        ops,
        encrypt_root,
    )
}

/// Post-write safety check (`check_written`): every partition NOT named in `plan.touched_partitions`
/// must read back identically after partitioning.
pub fn verify_written_table(before: &DiskInfo, after: &DiskInfo, plan: &DiskPlan) -> Result<()> {
    if before.path != after.path {
        return Err(InstallerError::VerificationFailed {
            detail: format!(
                "verification disk mismatch: expected '{}', got '{}'",
                before.path.as_str(),
                after.path.as_str()
            ),
        });
    }

    if plan.wipes_entire_disk {
        // Verify expected boot + root partitions now exist on the fresh table.
        for expected in [&plan.boot_partition, &plan.root_partition] {
            if !after.partitions.iter().any(|p| &p.path == expected) {
                return Err(InstallerError::VerificationFailed {
                    detail: format!("expected new partition '{}' missing after write", expected.as_str()),
                });
            }
        }
        return Ok(());
    }

    for prev in &before.partitions {
        if plan.touched_partitions.contains(&prev.number) {
            continue;
        }
        let Some(curr) = after.partitions.iter().find(|p| p.number == prev.number) else {
            return Err(InstallerError::VerificationFailed {
                detail: format!(
                    "untouched partition {} ('{}') disappeared after write",
                    prev.number,
                    prev.path.as_str()
                ),
            });
        };
        if curr.start_sector != prev.start_sector
            || curr.end_sector != prev.end_sector
            || !curr.part_type.eq_ignore_ascii_case(&prev.part_type)
        {
            return Err(InstallerError::VerificationFailed {
                detail: format!(
                    "untouched partition {} mutated unexpectedly (before: {}..{} {}, after: {}..{} {})",
                    prev.number,
                    prev.start_sector,
                    prev.end_sector,
                    prev.part_type,
                    curr.start_sector,
                    curr.end_sector,
                    curr.part_type
                ),
            });
        }
    }

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dev(s: &str) -> DevicePath {
        DevicePath::parse(s).unwrap_or_else(|_| unreachable!())
    }

    fn sample_windows_gpt_disk() -> DiskInfo {
        let sector = 512u64;
        let size_bytes = 256 * GIB;
        DiskInfo {
            path: dev("/dev/nvme0n1"),
            model: "Test NVMe 256G".to_owned(),
            size_bytes,
            sector_size: sector,
            table: TableKind::Gpt,
            is_live_media: false,
            is_removable: false,
            partitions: vec![
                PartitionInfo {
                    number: 1,
                    path: dev("/dev/nvme0n1p1"),
                    start_sector: 2048,
                    end_sector: 2048 + (100 * MIB / sector) - 1,
                    part_type: ESP_TYPE.to_owned(),
                    filesystem: FilesystemKind::Vfat,
                    min_fs_bytes: None,
                    label: Some("SYSTEM".to_owned()),
                },
                PartitionInfo {
                    number: 2,
                    path: dev("/dev/nvme0n1p2"),
                    start_sector: 2048 + (100 * MIB / sector),
                    end_sector: (255 * GIB / sector) - 1,
                    part_type: "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7".to_owned(),
                    filesystem: FilesystemKind::Ntfs,
                    min_fs_bytes: Some(80 * GIB),
                    label: Some("Windows".to_owned()),
                },
            ],
        }
    }

    #[test]
    fn refuses_live_media_and_unreadable_table_and_stale_fingerprint() {
        let mut live = sample_windows_gpt_disk();
        live.is_live_media = true;
        let fp = live.fingerprint();
        let req = InstallTargetRequest {
            disk: live.path.clone(),
            expected_fingerprint: fp,
            mode: InstallMode::Erase,
        };
        let err = plan_disk(&[live], &[], FirmwareMode::Uefi, &req, false);
        assert!(matches!(
            err,
            Err(InstallerError::Refused {
                code: RefusalCode::LiveMediaProtected,
                ..
            })
        ));

        let mut unreadable = sample_windows_gpt_disk();
        unreadable.table = TableKind::Unreadable;
        let req2 = InstallTargetRequest {
            disk: unreadable.path.clone(),
            expected_fingerprint: unreadable.fingerprint(),
            mode: InstallMode::Erase,
        };
        assert!(matches!(
            plan_disk(&[unreadable], &[], FirmwareMode::Uefi, &req2, false),
            Err(InstallerError::Refused {
                code: RefusalCode::TableUnreadable,
                ..
            })
        ));

        let disk = sample_windows_gpt_disk();
        let stale_req = InstallTargetRequest {
            disk: disk.path.clone(),
            expected_fingerprint: DiskFingerprint::from_raw_hex("deadbeef".to_owned()),
            mode: InstallMode::Erase,
        };
        assert!(matches!(
            plan_disk(&[disk], &[], FirmwareMode::Uefi, &stale_req, false),
            Err(InstallerError::Refused {
                code: RefusalCode::DiskChanged,
                ..
            })
        ));
    }

    #[test]
    fn shrink_windows_reuses_existing_esp_and_blocks_hibernation(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let disk = sample_windows_gpt_disk();
        let req = InstallTargetRequest {
            disk: disk.path.clone(),
            expected_fingerprint: disk.fingerprint(),
            mode: InstallMode::Shrink {
                partition_number: 2,
                new_size_bytes: 150 * GIB,
            },
        };

        // Hibernated NTFS finding must block shrink.
        let finding = PreflightFinding {
            kind: PreflightFindingKind::Hibernated,
            device: dev("/dev/nvme0n1p2"),
            detail: "Windows Fast Startup enabled".to_owned(),
        };
        assert!(matches!(
            plan_disk(std::slice::from_ref(&disk), &[finding], FirmwareMode::Uefi, &req, true),
            Err(InstallerError::Refused {
                code: RefusalCode::ShrinkBlocked,
                ..
            })
        ));

        // Clean NTFS succeeds, reuses existing ESP (p1), creates boot (p3) + root (p4).
        let plan = plan_disk(&[disk], &[], FirmwareMode::Uefi, &req, true)?;
        assert!(!plan.wipes_entire_disk);
        assert_eq!(plan.esp_partition, Some(dev("/dev/nvme0n1p1")));
        assert_eq!(plan.boot_partition, dev("/dev/nvme0n1p3"));
        assert_eq!(plan.root_partition, dev("/dev/nvme0n1p4"));
        assert!(!plan.touched_partitions.contains(&1));
        assert!(plan.touched_partitions.contains(&2));
        Ok(())
    }

    #[test]
    fn verify_written_table_catches_unexpected_mutation_of_untouched_partition(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let before = sample_windows_gpt_disk();
        let req = InstallTargetRequest {
            disk: before.path.clone(),
            expected_fingerprint: before.fingerprint(),
            mode: InstallMode::Shrink {
                partition_number: 2,
                new_size_bytes: 150 * GIB,
            },
        };
        let plan = plan_disk(std::slice::from_ref(&before), &[], FirmwareMode::Uefi, &req, false)?;

        let mut after_mutated = before.clone();
        if let Some(esp) = after_mutated.partitions.first_mut() {
            esp.start_sector = 4096; // Mutated untouched ESP!
        }
        assert!(matches!(
            verify_written_table(&before, &after_mutated, &plan),
            Err(InstallerError::VerificationFailed { .. })
        ));
        Ok(())
    }

    #[test]
    fn keep_files_enforces_two_copy_safety_rule() {
        let disk = sample_windows_gpt_disk();
        // Partition 2 is ~254.9 GiB, min_fs = 80 GiB, KEEP_MARGIN = 2 GiB, RAYE_NEEDS = 27 GiB.
        // Requiring 200 GiB of user files exceeds 254.9 GiB -> refused!
        let too_big = InstallTargetRequest {
            disk: disk.path.clone(),
            expected_fingerprint: disk.fingerprint(),
            mode: InstallMode::KeepFiles {
                partition_number: 2,
                user_data_bytes: 200 * GIB,
            },
        };
        assert!(matches!(
            plan_disk(std::slice::from_ref(&disk), &[], FirmwareMode::Uefi, &too_big, false),
            Err(InstallerError::Refused {
                code: RefusalCode::KeepInsufficientSpace,
                ..
            })
        ));

        // 50 GiB of user files fits safely (80 + 2 + 27 + 50 = 159 GiB < 254.9 GiB).
        let fits = InstallTargetRequest {
            disk: disk.path.clone(),
            expected_fingerprint: disk.fingerprint(),
            mode: InstallMode::KeepFiles {
                partition_number: 2,
                user_data_bytes: 50 * GIB,
            },
        };
        assert!(plan_disk(&[disk], &[], FirmwareMode::Uefi, &fits, false).is_ok());
    }

    #[test]
    fn mbr_rejects_extended_partitions_and_slot_overflow() {
        let sector = 512u64;
        let mut dos_disk = DiskInfo {
            path: dev("/dev/sda"),
            model: "Legacy BIOS HDD".to_owned(),
            size_bytes: 200 * GIB,
            sector_size: sector,
            table: TableKind::Dos,
            is_live_media: false,
            is_removable: false,
            partitions: vec![
                PartitionInfo {
                    number: 1,
                    path: dev("/dev/sda1"),
                    start_sector: 2048,
                    end_sector: 2048 + (40 * GIB / sector) - 1,
                    part_type: "07".to_owned(),
                    filesystem: FilesystemKind::Ntfs,
                    min_fs_bytes: Some(20 * GIB),
                    label: None,
                },
                PartitionInfo {
                    number: 2,
                    path: dev("/dev/sda2"),
                    start_sector: 2048 + (40 * GIB / sector),
                    end_sector: 2048 + (80 * GIB / sector) - 1,
                    part_type: "83".to_owned(),
                    filesystem: FilesystemKind::Ext4,
                    min_fs_bytes: Some(10 * GIB),
                    label: None,
                },
                PartitionInfo {
                    number: 3,
                    path: dev("/dev/sda3"),
                    start_sector: 2048 + (80 * GIB / sector),
                    end_sector: 2048 + (120 * GIB / sector) - 1,
                    part_type: "83".to_owned(),
                    filesystem: FilesystemKind::Ext4,
                    min_fs_bytes: Some(10 * GIB),
                    label: None,
                },
            ],
        };

        // Installing in free space needs 2 new partitions (boot + root) -> 3 + 2 = 5 > 4 slots!
        let req = InstallTargetRequest {
            disk: dos_disk.path.clone(),
            expected_fingerprint: dos_disk.fingerprint(),
            mode: InstallMode::FreeSpace {
                start_sector: 2048 + (120 * GIB / sector),
                end_sector: (199 * GIB / sector) - 1,
            },
        };
        assert!(matches!(
            plan_disk(std::slice::from_ref(&dos_disk), &[], FirmwareMode::Bios, &req, false),
            Err(InstallerError::Refused {
                code: RefusalCode::MbrSlotLimit,
                ..
            })
        ));

        // Extended partition on MBR must also be refused for non-Erase.
        dos_disk.partitions.pop();
        if let Some(p2) = dos_disk.partitions.get_mut(1) {
            p2.part_type = "0F".to_owned();
        }
        let req_ext = InstallTargetRequest {
            disk: dos_disk.path.clone(),
            expected_fingerprint: dos_disk.fingerprint(),
            mode: InstallMode::FreeSpace {
                start_sector: 2048 + (120 * GIB / sector),
                end_sector: (199 * GIB / sector) - 1,
            },
        };
        assert!(matches!(
            plan_disk(&[dos_disk], &[], FirmwareMode::Bios, &req_ext, false),
            Err(InstallerError::Refused {
                code: RefusalCode::MbrExtendedUnsupported,
                ..
            })
        ));
    }
}
