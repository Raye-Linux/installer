use std::collections::{BTreeMap, BTreeSet};
use std::sync::Mutex;

use raye_installer_core::config::{DevicePath, FirmwareMode};
use raye_installer_core::disk::{
    DiskInfo, FilesystemKind, PartitionInfo, TableKind, ESP_TYPE, GIB, LINUX_TYPE,
};
use raye_installer_core::error::{InstallerError, Result};
use raye_installer_core::preflight::{CpuCheckReport, CpuVerdict, PreflightReport};

use crate::traits::{CommandOutput, CommandSpec, SystemBoundary};

/// Recorded command execution (secrets are NEVER stored in logs).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RecordedCommand {
    pub program: String,
    pub args: Vec<String>,
    pub had_stdin_secret: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RecordedFile {
    pub content: Vec<u8>,
    pub mode: u32,
    pub is_secret: bool,
}

#[derive(Debug)]
struct FakeState {
    preflight: PreflightReport,
    disks: Vec<DiskInfo>,
    commands: Vec<RecordedCommand>,
    files: BTreeMap<String, RecordedFile>,
    dirs: BTreeSet<String>,
    uuids: BTreeMap<String, String>,
    fail_on_command_contains: Vec<String>,
    fail_status_exit_code: BTreeMap<String, i32>,
    mutate_disk_on_next_probe: Option<Vec<DiskInfo>>,
    corrupt_untouched_partition_after_sfdisk: bool,
    entropy_counter: u8,
}

/// Deterministic, fault-injectable in-memory implementation of [`SystemBoundary`].
///
/// Enables fast, rootless, zero-hardware testing of the entire Raye installation
/// pipeline, TOCTOU guards, `check_written` verification, LUKS2/TPM2 flows, and
/// LIFO rollback error handling.
#[derive(Debug)]
pub struct FakeSystem {
    state: Mutex<FakeState>,
}

impl FakeSystem {
    /// Builds a realistic UEFI desktop fixture with a clean 128 GiB NVMe disk,
    /// x86-64-v3 CPU, 16 GiB RAM, and `/dev/tpmrm0` present.
    #[must_use]
    pub fn realistic_uefi_fixture() -> Self {
        let sector = 512u64;
        let size_bytes = 128 * GIB;
        let nvme = DevicePath::parse("/dev/nvme0n1").unwrap_or_else(|_| unreachable!());
        let live_usb = DevicePath::parse("/dev/sdb").unwrap_or_else(|_| unreachable!());

        let disks = vec![
            DiskInfo {
                path: nvme,
                model: "Raye Test NVMe 128G".to_owned(),
                size_bytes,
                sector_size: sector,
                table: TableKind::None,
                is_live_media: false,
                is_removable: false,
                partitions: Vec::new(),
            },
            DiskInfo {
                path: live_usb,
                model: "Raye Live USB 16G".to_owned(),
                size_bytes: 16 * GIB,
                sector_size: sector,
                table: TableKind::Gpt,
                is_live_media: true,
                is_removable: true,
                partitions: Vec::new(),
            },
        ];

        let mut dirs = BTreeSet::new();
        dirs.insert("/cdrom/casper".to_owned());

        let mut files = BTreeMap::new();
        files.insert(
            "/cdrom/casper/filesystem.squashfs".to_owned(),
            RecordedFile {
                content: b"mock-squashfs".to_vec(),
                mode: 0o644,
                is_secret: false,
            },
        );
        files.insert(
            "/dev/tpmrm0".to_owned(),
            RecordedFile {
                content: Vec::new(),
                mode: 0o600,
                is_secret: false,
            },
        );

        let preflight = PreflightReport {
            cpu: CpuCheckReport {
                level: Some(3),
                verdict: CpuVerdict::Ok,
                missing: Vec::new(),
            },
            amd64v3_supported: true,
            memory_mib: 16384,
            firmware: FirmwareMode::Uefi,
            on_ac_power: Some(true),
            findings: Vec::new(),
        };

        Self::from_parts(preflight, disks, files, dirs)
    }

    #[must_use]
    pub fn from_parts(
        preflight: PreflightReport,
        disks: Vec<DiskInfo>,
        files: BTreeMap<String, RecordedFile>,
        dirs: BTreeSet<String>,
    ) -> Self {
        Self {
            state: Mutex::new(FakeState {
                preflight,
                disks,
                commands: Vec::new(),
                files,
                dirs,
                uuids: BTreeMap::new(),
                fail_on_command_contains: Vec::new(),
                fail_status_exit_code: BTreeMap::new(),
                mutate_disk_on_next_probe: None,
                corrupt_untouched_partition_after_sfdisk: false,
                entropy_counter: 1,
            }),
        }
    }

    fn lock_state(&self) -> Result<std::sync::MutexGuard<'_, FakeState>> {
        self.state.lock().map_err(|_| {
            InstallerError::io("FakeSystem", "lock", "internal mutex poisoned")
        })
    }

    pub fn inject_command_failure(&self, needle: impl Into<String>) -> Result<()> {
        let mut st = self.lock_state()?;
        st.fail_on_command_contains.push(needle.into());
        Ok(())
    }

    pub fn inject_status_exit_code(&self, needle: impl Into<String>, code: i32) -> Result<()> {
        let mut st = self.lock_state()?;
        st.fail_status_exit_code.insert(needle.into(), code);
        Ok(())
    }

    pub fn set_preflight(&self, report: PreflightReport) -> Result<()> {
        let mut st = self.lock_state()?;
        st.preflight = report;
        Ok(())
    }

    pub fn set_disks(&self, disks: Vec<DiskInfo>) -> Result<()> {
        let mut st = self.lock_state()?;
        st.disks = disks;
        Ok(())
    }

    pub fn remove_file(&self, path: &str) -> Result<()> {
        let mut st = self.lock_state()?;
        st.files.remove(path);
        Ok(())
    }

    pub fn corrupt_untouched_partition_on_write(&self, enable: bool) -> Result<()> {
        let mut st = self.lock_state()?;
        st.corrupt_untouched_partition_after_sfdisk = enable;
        Ok(())
    }

    pub fn recorded_commands(&self) -> Result<Vec<RecordedCommand>> {
        let st = self.lock_state()?;
        Ok(st.commands.clone())
    }

    pub fn recorded_file(&self, path: &str) -> Result<Option<RecordedFile>> {
        let st = self.lock_state()?;
        Ok(st.files.get(path).cloned())
    }

    /// Simulates the disk partition table mutation when `raye-sfdisk-apply` / `sfdisk` executes
    /// so `verify_written_table` validates realistic post-write disk state.
    fn simulate_partition_update(st: &mut FakeState, spec: &CommandSpec) {
        if spec.program != "sfdisk" {
            return;
        }
        let Some(disk_arg) = spec.args.last() else {
            return;
        };
        let Some(disk) = st.disks.iter_mut().find(|d| d.path.as_str() == disk_arg) else {
            return;
        };

        if st.corrupt_untouched_partition_after_sfdisk {
            if let Some(first) = disk.partitions.first_mut() {
                first.start_sector = first.start_sector.saturating_add(4096);
            }
            return;
        }

        if spec.args.iter().any(|a| a == "--wipe-gpt") {
            disk.table = TableKind::Gpt;
            let p1 = disk.path.partition_path(1).ok();
            let p2 = disk.path.partition_path(2).ok();
            let p3 = disk.path.partition_path(3).ok();
            if let (Some(p1), Some(p2), Some(p3)) = (p1, p2, p3) {
                disk.partitions = vec![
                    PartitionInfo {
                        number: 1,
                        path: p1,
                        start_sector: 2048,
                        end_sector: 2_099_199,
                        part_type: ESP_TYPE.to_owned(),
                        filesystem: FilesystemKind::Vfat,
                        min_fs_bytes: None,
                        label: Some("RAYE_EFI".to_owned()),
                    },
                    PartitionInfo {
                        number: 2,
                        path: p2,
                        start_sector: 2_099_200,
                        end_sector: 6_293_503,
                        part_type: LINUX_TYPE.to_owned(),
                        filesystem: FilesystemKind::Ext4,
                        min_fs_bytes: None,
                        label: Some("RAYE_BOOT".to_owned()),
                    },
                    PartitionInfo {
                        number: 3,
                        path: p3,
                        start_sector: 6_293_504,
                        end_sector: disk.total_sectors().saturating_sub(2049),
                        part_type: LINUX_TYPE.to_owned(),
                        filesystem: FilesystemKind::Btrfs,
                        min_fs_bytes: None,
                        label: Some("RAYE_ROOT".to_owned()),
                    },
                ];
            }
        }
    }
}

impl SystemBoundary for FakeSystem {
    fn probe_preflight(&self) -> Result<PreflightReport> {
        let st = self.lock_state()?;
        Ok(st.preflight.clone())
    }

    fn probe_disks(&self) -> Result<Vec<DiskInfo>> {
        let mut st = self.lock_state()?;
        if let Some(mutated) = st.mutate_disk_on_next_probe.take() {
            st.disks = mutated;
        }
        Ok(st.disks.clone())
    }

    fn run_command(&self, spec: &CommandSpec) -> Result<CommandOutput> {
        let out = self.run_command_status(spec)?;
        if !out.success() {
            return Err(InstallerError::SystemCommand {
                program: spec.program.clone(),
                code: out.exit_code,
                stderr: out.stderr,
            });
        }
        Ok(out)
    }

    fn run_command_status(&self, spec: &CommandSpec) -> Result<CommandOutput> {
        let mut st = self.lock_state()?;
        let rendered = format!("{} {}", spec.program, spec.args.join(" "));
        st.commands.push(RecordedCommand {
            program: spec.program.clone(),
            args: spec.args.clone(),
            had_stdin_secret: spec.stdin_secret.is_some(),
        });

        for (needle, &code) in &st.fail_status_exit_code {
            if rendered.contains(needle.as_str()) {
                return Ok(CommandOutput {
                    exit_code: Some(code),
                    stdout: String::new(),
                    stderr: format!("injected status {code} on '{needle}'"),
                });
            }
        }

        if let Some(needle) = st
            .fail_on_command_contains
            .iter()
            .find(|n| rendered.contains(n.as_str()))
            .cloned()
        {
            return Ok(CommandOutput {
                exit_code: Some(1),
                stdout: String::new(),
                stderr: format!("injected failure matching '{needle}'"),
            });
        }

        Self::simulate_partition_update(&mut st, spec);

        Ok(CommandOutput {
            exit_code: Some(0),
            stdout: String::new(),
            stderr: String::new(),
        })
    }

    fn write_file(&self, path: &str, content: &[u8], mode: u32) -> Result<()> {
        let mut st = self.lock_state()?;
        st.files.insert(
            path.to_owned(),
            RecordedFile {
                content: content.to_vec(),
                mode,
                is_secret: false,
            },
        );
        Ok(())
    }

    fn write_secret_file(&self, path: &str, secret: &str, mode: u32) -> Result<()> {
        let mut st = self.lock_state()?;
        st.files.insert(
            path.to_owned(),
            RecordedFile {
                content: secret.as_bytes().to_vec(),
                mode: mode & 0o600,
                is_secret: true,
            },
        );
        Ok(())
    }

    fn read_to_string_bounded(&self, path: &str, max_bytes: usize) -> Result<String> {
        let st = self.lock_state()?;
        let file = st
            .files
            .get(path)
            .ok_or_else(|| InstallerError::io(path, "read", "not found"))?;
        let slice = file
            .content
            .get(..file.content.len().min(max_bytes))
            .unwrap_or(&[]);
        Ok(String::from_utf8_lossy(slice).into_owned())
    }

    fn create_dir_all(&self, path: &str) -> Result<()> {
        let mut st = self.lock_state()?;
        st.dirs.insert(path.to_owned());
        Ok(())
    }

    fn remove_dir(&self, path: &str) -> Result<()> {
        let mut st = self.lock_state()?;
        st.dirs.remove(path);
        Ok(())
    }

    fn path_exists(&self, path: &str) -> bool {
        self.lock_state()
            .map(|st| st.files.contains_key(path) || st.dirs.contains(path))
            .unwrap_or(false)
    }

    fn partition_uuid(&self, device: &DevicePath) -> Result<String> {
        let st = self.lock_state()?;
        if let Some(uuid) = st.uuids.get(device.as_str()) {
            return Ok(uuid.clone());
        }
        // Deterministic mock UUID derived from device path.
        let clean: String = device
            .as_str()
            .chars()
            .filter(char::is_ascii_alphanumeric)
            .collect();
        Ok(format!("raye-uuid-{clean}"))
    }

    fn generate_entropy_32(&self) -> Result<[u8; 32]> {
        let mut st = self.lock_state()?;
        let seed = st.entropy_counter;
        st.entropy_counter = st.entropy_counter.wrapping_add(1);
        let mut out = [0u8; 32];
        for (idx, slot) in out.iter_mut().enumerate() {
            let offset = u8::try_from(idx).unwrap_or(0);
            *slot = seed.wrapping_mul(31).wrapping_add(offset);
        }
        Ok(out)
    }
}
