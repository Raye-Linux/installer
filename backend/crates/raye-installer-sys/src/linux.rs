use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::path::Path;
use std::process::{Command, Stdio};

use raye_installer_core::config::{DevicePath, FirmwareMode};
use raye_installer_core::disk::{DiskInfo, FilesystemKind, PartitionInfo, TableKind};
use raye_installer_core::error::{InstallerError, Result};
use raye_installer_core::preflight::{
    evaluate_cpuinfo, PreflightFinding, PreflightFindingKind, PreflightReport,
};
use serde::Deserialize;
use zeroize::Zeroizing;

use crate::traits::{CommandOutput, CommandSpec, SystemBoundary};

/// Hard cap on stdout/stderr read from child processes (4 MiB) to avoid OOM on live ISO.
const MAX_CMD_OUTPUT_BYTES: usize = 4 * 1024 * 1024;
/// Hard cap on `/proc/cpuinfo` reads (matching `raye-cpu-check`).
const MAX_PROC_READ_BYTES: usize = 4 * 1024 * 1024;

/// Production Linux implementation of [`SystemBoundary`].
#[derive(Debug, Default, Clone)]
pub struct LinuxSystem;

impl LinuxSystem {
    #[must_use]
    pub const fn new() -> Self {
        Self
    }

    fn read_bounded_stream<R: Read>(mut reader: R, max_bytes: usize) -> std::io::Result<String> {
        let mut buf = Vec::new();
        reader
            .by_ref()
            .take(u64::try_from(max_bytes).unwrap_or(u64::MAX))
            .read_to_end(&mut buf)?;
        Ok(String::from_utf8_lossy(&buf).into_owned())
    }

    fn detect_firmware(&self) -> FirmwareMode {
        if Path::new("/sys/firmware/efi").is_dir() {
            FirmwareMode::Uefi
        } else {
            FirmwareMode::Bios
        }
    }

    fn parse_memtotal_mib(meminfo: &str) -> u64 {
        for line in meminfo.lines() {
            if let Some(rest) = line.strip_prefix("MemTotal:") {
                if let Some(kb_str) = rest.split_whitespace().next() {
                    if let Ok(kb) = kb_str.parse::<u64>() {
                        return kb / 1024;
                    }
                }
            }
        }
        0
    }

    fn detect_ac_power(&self) -> Option<bool> {
        let entries = fs::read_dir("/sys/class/power_supply").ok()?;
        let mut saw_mains = false;
        for entry in entries.flatten() {
            let p = entry.path();
            if let Ok(kind) = fs::read_to_string(p.join("type")) {
                if kind.trim() == "Mains" {
                    saw_mains = true;
                    if let Ok(online) = fs::read_to_string(p.join("online")) {
                        if online.trim() == "1" {
                            return Some(true);
                        }
                    }
                }
            }
        }
        if saw_mains {
            Some(false)
        } else {
            None
        }
    }

    fn probe_ld_so_help(&self) -> Option<String> {
        for candidate in ["/lib64/ld-linux-x86-64.so.2", "ld.so"] {
            let cmd = CommandSpec::new(candidate, vec!["--help".to_owned()]);
            if let Ok(out) = self.run_command_status(&cmd) {
                if !out.stdout.is_empty() {
                    return Some(out.stdout);
                }
            }
        }
        None
    }
}

#[derive(Debug, Deserialize)]
struct LsblkRoot {
    #[serde(default)]
    blockdevices: Vec<LsblkDevice>,
}

#[derive(Debug, Deserialize)]
struct LsblkDevice {
    path: Option<String>,
    #[serde(rename = "type")]
    dev_type: Option<String>,
    model: Option<String>,
    size: Option<u64>,
    #[serde(rename = "log-sec")]
    log_sec: Option<u64>,
    pttype: Option<String>,
    fstype: Option<String>,
    parttype: Option<String>,
    label: Option<String>,
    rm: Option<bool>,
    mountpoints: Option<Vec<Option<String>>>,
    start: Option<u64>,
    #[serde(default)]
    children: Vec<LsblkDevice>,
}

fn is_virtual_block_device(path: &str) -> bool {
    path.starts_with("/dev/zram")
        || path.starts_with("/dev/loop")
        || path.starts_with("/dev/ram")
        || path.starts_with("/dev/fd")
        || path.starts_with("/dev/sr")
}

fn parse_partition_number(path: &str, fallback: u32) -> u32 {
    let digits_rev: String = path
        .chars()
        .rev()
        .take_while(char::is_ascii_digit)
        .collect();
    if digits_rev.is_empty() {
        return fallback;
    }
    let digits: String = digits_rev.chars().rev().collect();
    digits.parse::<u32>().ok().filter(|&n| n > 0).unwrap_or(fallback)
}

fn parse_lsblk_disks(json: &str) -> Result<Vec<DiskInfo>> {
    let parsed: LsblkRoot = serde_json::from_str(json)
        .map_err(|e| InstallerError::parse("lsblk --json", e.to_string()))?;

    let mut disks = Vec::new();
    for dev in parsed.blockdevices {
        if dev.dev_type.as_deref() != Some("disk") {
            continue;
        }
        let Some(path_str) = dev.path.as_deref() else {
            continue;
        };
        if is_virtual_block_device(path_str) {
            continue;
        }
        let Ok(disk_path) = DevicePath::parse(path_str) else {
            continue;
        };
        let sector_size = dev.log_sec.unwrap_or(512).max(512);
        let mut partitions = Vec::new();
        let mut fallback_cursor: u64 = 2048;

        for (idx, child) in dev.children.iter().enumerate() {
            if child.dev_type.as_deref() != Some("part") {
                continue;
            }
            let Some(cpath_str) = child.path.as_deref() else {
                continue;
            };
            let Ok(cpath) = DevicePath::parse(cpath_str) else {
                continue;
            };
            let fallback_num = u32::try_from(idx.saturating_add(1)).unwrap_or(u32::MAX);
            let number = parse_partition_number(cpath_str, fallback_num);
            let start_sector = child.start.unwrap_or(fallback_cursor);
            let part_sectors = child.size.unwrap_or(0) / sector_size;
            let end_sector = start_sector.saturating_add(part_sectors.saturating_sub(1));
            partitions.push(PartitionInfo {
                number,
                path: cpath,
                start_sector,
                end_sector,
                part_type: child.parttype.clone().unwrap_or_default(),
                filesystem: parse_fs_kind(child.fstype.as_deref()),
                min_fs_bytes: None,
                label: child.label.clone(),
            });
            fallback_cursor = end_sector.saturating_add(1);
        }

        disks.push(DiskInfo {
            path: disk_path,
            model: dev.model.clone().unwrap_or_else(|| "Unknown".to_owned()),
            size_bytes: dev.size.unwrap_or(0),
            sector_size,
            table: parse_table_kind(dev.pttype.as_deref()),
            is_live_media: device_hosts_live_media(&dev),
            is_removable: dev.rm.unwrap_or(false),
            partitions,
        });
    }

    Ok(disks)
}

fn parse_table_kind(pttype: Option<&str>) -> TableKind {
    match pttype.map(|s| s.to_ascii_lowercase()).as_deref() {
        Some("gpt") => TableKind::Gpt,
        Some("dos" | "mbr") => TableKind::Dos,
        None | Some("") => TableKind::None,
        Some(_) => TableKind::Unreadable,
    }
}

fn parse_fs_kind(fstype: Option<&str>) -> FilesystemKind {
    match fstype.map(|s| s.to_ascii_lowercase()).as_deref() {
        Some("ext2") => FilesystemKind::Ext2,
        Some("ext3") => FilesystemKind::Ext3,
        Some("ext4") => FilesystemKind::Ext4,
        Some("btrfs") => FilesystemKind::Btrfs,
        Some("ntfs") => FilesystemKind::Ntfs,
        Some("vfat" | "fat32" | "fat16") => FilesystemKind::Vfat,
        Some("xfs") => FilesystemKind::Xfs,
        Some("swap" | "swsuspend") => FilesystemKind::Swap,
        Some("crypto_luks") => FilesystemKind::Luks,
        Some("lvm2_member") => FilesystemKind::Lvm2,
        Some("bitlocker") => FilesystemKind::BitLocker,
        None | Some("") => FilesystemKind::Unformatted,
        Some(other) => FilesystemKind::Other(other.to_owned()),
    }
}

fn device_hosts_live_media(dev: &LsblkDevice) -> bool {
    let check_mounts = |m: &Option<Vec<Option<String>>>| {
        m.as_ref().is_some_and(|list| {
            list.iter().flatten().any(|mp| {
                mp == "/cdrom" || mp.starts_with("/run/live") || mp == "/lib/live/mount/medium"
            })
        })
    };
    if check_mounts(&dev.mountpoints) {
        return true;
    }
    dev.children.iter().any(device_hosts_live_media)
}

impl SystemBoundary for LinuxSystem {
    fn probe_preflight(&self) -> Result<PreflightReport> {
        let cpuinfo = self
            .read_to_string_bounded("/proc/cpuinfo", MAX_PROC_READ_BYTES)
            .unwrap_or_default();
        let cpu = evaluate_cpuinfo(&cpuinfo);
        let ld_so_help = self.probe_ld_so_help();
        let amd64v3_supported =
            PreflightReport::compute_amd64v3_supported(&cpu, ld_so_help.as_deref());

        let meminfo = self
            .read_to_string_bounded("/proc/meminfo", 256 * 1024)
            .unwrap_or_default();
        let memory_mib = Self::parse_memtotal_mib(&meminfo);

        let firmware = self.detect_firmware();
        let on_ac_power = self.detect_ac_power();
        let mut findings = Vec::new();

        // Scan block devices for BitLocker, swsuspend, and NTFS health via ntfs-3g.probe.
        let lsblk = CommandSpec::new(
            "lsblk",
            vec![
                "-rnpo".to_owned(),
                "PATH,FSTYPE,PARTTYPE".to_owned(),
            ],
        );
        if let Ok(out) = self.run_command_status(&lsblk) {
            if out.success() {
                for line in out.stdout.lines() {
                    let mut parts = line.split_whitespace();
                    let Some(dev_str) = parts.next() else {
                        continue;
                    };
                    let Ok(dev_path) = DevicePath::parse(dev_str) else {
                        continue;
                    };
                    let fstype = parts.next().unwrap_or("");
                    match fstype {
                        "BitLocker" => findings.push(PreflightFinding {
                            kind: PreflightFindingKind::BitLocker,
                            device: dev_path,
                            detail: "BitLocker volume cannot be resized".to_owned(),
                        }),
                        "swsuspend" => findings.push(PreflightFinding {
                            kind: PreflightFindingKind::LinuxHibernated,
                            device: dev_path,
                            detail: "swap holds a Linux hibernation image".to_owned(),
                        }),
                        "ntfs" => {
                            let probe_cmd = CommandSpec::new(
                                "ntfs-3g.probe",
                                vec!["--readwrite".to_owned(), dev_path.as_str().to_owned()],
                            );
                            if let Ok(probe_out) = self.run_command_status(&probe_cmd) {
                                let code = probe_out.exit_code.unwrap_or(18);
                                if let Some(kind) = PreflightFindingKind::from_ntfs_probe_exit(code)
                                {
                                    findings.push(PreflightFinding {
                                        kind,
                                        device: dev_path,
                                        detail: format!("ntfs-3g.probe exited with code {code}"),
                                    });
                                }
                            }
                        }
                        _ => {}
                    }
                }
            }
        }

        Ok(PreflightReport {
            cpu,
            amd64v3_supported,
            memory_mib,
            firmware,
            on_ac_power,
            findings,
        })
    }

    fn probe_disks(&self) -> Result<Vec<DiskInfo>> {
        // Include NAME so util-linux lsblk emits nested `children` trees, and START for real LBA offsets.
        let cmd = CommandSpec::new(
            "lsblk",
            vec![
                "--json".to_owned(),
                "--bytes".to_owned(),
                "--paths".to_owned(),
                "-o".to_owned(),
                "NAME,PATH,TYPE,MODEL,SIZE,LOG-SEC,PTTYPE,FSTYPE,PARTTYPE,LABEL,RM,MOUNTPOINTS,START"
                    .to_owned(),
            ],
        );
        let out = self.run_command(&cmd)?;
        parse_lsblk_disks(&out.stdout)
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
        let mut cmd = Command::new(&spec.program);
        cmd.args(&spec.args)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        if spec.stdin_secret.is_some() {
            cmd.stdin(Stdio::piped());
        } else {
            cmd.stdin(Stdio::null());
        }

        let mut child = cmd.spawn().map_err(|e| InstallerError::SystemCommand {
            program: spec.program.clone(),
            code: None,
            stderr: format!("spawn failed: {e}"),
        })?;

        if let Some(ref secret) = spec.stdin_secret {
            if let Some(mut stdin) = child.stdin.take() {
                stdin
                    .write_all(secret.expose_secret().as_bytes())
                    .map_err(|e| {
                        InstallerError::io(&spec.program, "write stdin secret", e.to_string())
                    })?;
                // Drop closes stdin immediately so child sees EOF.
            }
        }

        let stdout = match child.stdout.take() {
            Some(s) => Self::read_bounded_stream(s, MAX_CMD_OUTPUT_BYTES)
                .map_err(|e| InstallerError::io(&spec.program, "read stdout", e.to_string()))?,
            None => String::new(),
        };
        let stderr = match child.stderr.take() {
            Some(s) => Self::read_bounded_stream(s, MAX_CMD_OUTPUT_BYTES)
                .map_err(|e| InstallerError::io(&spec.program, "read stderr", e.to_string()))?,
            None => String::new(),
        };

        let status = child.wait().map_err(|e| InstallerError::SystemCommand {
            program: spec.program.clone(),
            code: None,
            stderr: format!("wait failed: {e}"),
        })?;

        Ok(CommandOutput {
            exit_code: status.code(),
            stdout,
            stderr,
        })
    }

    fn write_file(&self, path: &str, content: &[u8], mode: u32) -> Result<()> {
        let target = Path::new(path);
        if let Some(parent) = target.parent() {
            fs::create_dir_all(parent)
                .map_err(|e| InstallerError::io(path, "create parent dirs", e.to_string()))?;
        }
        let tmp_path = format!("{path}.raye-tmp");
        let mut file = OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .mode(mode)
            .open(&tmp_path)
            .map_err(|e| InstallerError::io(&tmp_path, "open temp file", e.to_string()))?;
        file.write_all(content)
            .map_err(|e| InstallerError::io(&tmp_path, "write", e.to_string()))?;
        file.sync_all()
            .map_err(|e| InstallerError::io(&tmp_path, "sync", e.to_string()))?;
        fs::set_permissions(&tmp_path, fs::Permissions::from_mode(mode))
            .map_err(|e| InstallerError::io(&tmp_path, "chmod", e.to_string()))?;
        fs::rename(&tmp_path, target)
            .map_err(|e| InstallerError::io(path, "atomic rename", e.to_string()))?;
        Ok(())
    }

    fn write_secret_file(&self, path: &str, secret: &str, mode: u32) -> Result<()> {
        // Restrict permissions to owner-only at creation time before writing secret bytes.
        let safe_mode = mode & 0o600;
        let target = Path::new(path);
        if let Some(parent) = target.parent() {
            fs::create_dir_all(parent)
                .map_err(|e| InstallerError::io(path, "create parent dirs", e.to_string()))?;
        }
        let tmp_path = format!("{path}.raye-secret-tmp");
        let mut file = OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .mode(safe_mode)
            .open(&tmp_path)
            .map_err(|e| InstallerError::io(&tmp_path, "create secret temp", e.to_string()))?;
        let payload = Zeroizing::new(secret.as_bytes().to_vec());
        file.write_all(&payload)
            .map_err(|e| InstallerError::io(&tmp_path, "write secret", e.to_string()))?;
        file.sync_all()
            .map_err(|e| InstallerError::io(&tmp_path, "sync secret", e.to_string()))?;
        fs::rename(&tmp_path, target)
            .map_err(|e| InstallerError::io(path, "atomic secret rename", e.to_string()))?;
        Ok(())
    }

    fn read_to_string_bounded(&self, path: &str, max_bytes: usize) -> Result<String> {
        let file = File::open(path)
            .map_err(|e| InstallerError::io(path, "open", e.to_string()))?;
        Self::read_bounded_stream(file, max_bytes)
            .map_err(|e| InstallerError::io(path, "read bounded", e.to_string()))
    }

    fn create_dir_all(&self, path: &str) -> Result<()> {
        fs::create_dir_all(path)
            .map_err(|e| InstallerError::io(path, "create_dir_all", e.to_string()))
    }

    fn remove_dir(&self, path: &str) -> Result<()> {
        fs::remove_dir(path).map_err(|e| InstallerError::io(path, "remove_dir", e.to_string()))
    }

    fn path_exists(&self, path: &str) -> bool {
        Path::new(path).exists()
    }

    fn partition_uuid(&self, device: &DevicePath) -> Result<String> {
        let cmd = CommandSpec::new(
            "blkid",
            vec![
                "-s".to_owned(),
                "UUID".to_owned(),
                "-o".to_owned(),
                "value".to_owned(),
                device.as_str().to_owned(),
            ],
        );
        let out = self.run_command(&cmd)?;
        let uuid = out.stdout.trim().to_owned();
        if uuid.is_empty() {
            return Err(InstallerError::parse(
                "blkid UUID",
                format!("empty UUID returned for '{}'", device.as_str()),
            ));
        }
        Ok(uuid)
    }

    fn generate_entropy_32(&self) -> Result<[u8; 32]> {
        let mut buf = [0u8; 32];
        getrandom::getrandom(&mut buf).map_err(|e| InstallerError::Entropy {
            detail: e.to_string(),
        })?;
        Ok(buf)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn memtotal_parser_extracts_mib_without_panicking() {
        let sample = "MemTotal:       16384000 kB\nMemFree:         8192000 kB\n";
        assert_eq!(LinuxSystem::parse_memtotal_mib(sample), 16000);
        assert_eq!(LinuxSystem::parse_memtotal_mib("garbage"), 0);
    }

    #[test]
    fn write_secret_file_enforces_0600_mode_and_bounded_read(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("recovery-key");
        let path_str = path.to_string_lossy().into_owned();
        let sys = LinuxSystem::new();

        // Even if caller asks for 0o644, write_secret_file masks to <= 0o600.
        sys.write_secret_file(&path_str, "ABCD-EFGH", 0o644)?;
        let meta = fs::metadata(&path)?;
        assert_eq!(meta.permissions().mode() & 0o777, 0o600);

        let read_back = sys.read_to_string_bounded(&path_str, 4)?;
        assert_eq!(read_back, "ABCD");
        Ok(())
    }

    #[test]
    fn lsblk_parser_filters_zram_and_reads_nested_partitions_with_real_start_sectors(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let sample = r#"{
          "blockdevices": [
            {
              "name": "/dev/zram0", "path": "/dev/zram0", "type": "disk",
              "model": null, "size": 8589934592, "log-sec": 4096,
              "pttype": null, "fstype": "swap", "rm": false, "mountpoints": ["[SWAP]"], "start": null
            },
            {
              "name": "/dev/nvme0n1", "path": "/dev/nvme0n1", "type": "disk",
              "model": "TEAM TM8FPK002T", "size": 2048408248320, "log-sec": 512,
              "pttype": "gpt", "rm": false, "mountpoints": [], "start": null,
              "children": [
                {
                  "name": "/dev/nvme0n1p1", "path": "/dev/nvme0n1p1", "type": "part",
                  "size": 1073741824, "log-sec": 512, "fstype": "vfat",
                  "parttype": "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "label": "EFI", "start": 2048
                },
                {
                  "name": "/dev/nvme0n1p3", "path": "/dev/nvme0n1p3", "type": "part",
                  "size": 2045184573440, "log-sec": 512, "fstype": "btrfs",
                  "parttype": "0fc63daf-8483-4772-8e79-3d69d8477de4", "label": "raye", "start": 6293504
                }
              ]
            }
          ]
        }"#;
        let disks = parse_lsblk_disks(sample)?;
        assert_eq!(disks.len(), 1);
        let nvme = disks.first().ok_or("expected nvme0n1")?;
        assert_eq!(nvme.path.as_str(), "/dev/nvme0n1");
        assert_eq!(nvme.partitions.len(), 2);
        assert_eq!(nvme.partitions.first().map(|p| (p.number, p.start_sector)), Some((1, 2048)));
        assert_eq!(nvme.partitions.get(1).map(|p| (p.number, p.start_sector)), Some((3, 6293504)));
        Ok(())
    }
}
