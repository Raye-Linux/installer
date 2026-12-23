use std::collections::BTreeSet;

use serde::{Deserialize, Serialize};

use crate::config::{DevicePath, FirmwareMode};
use crate::error::{InstallerError, Result};

/// A PC sold with 2 GB: the firmware and the graphics keep up to 300 MiB of it.
pub const MIN_MEMORY_MIB: u64 = 1650;

/// x86-64 psABI microarchitecture feature levels as named in `/proc/cpuinfo`.
const CPU_LEVELS: [&[&str]; 4] = [
    &["lm", "cmov", "cx8", "fpu", "fxsr", "mmx", "sse", "sse2"],
    &["cx16", "lahf_lm", "popcnt", "pni", "sse4_1", "sse4_2", "ssse3"],
    &["abm", "avx", "avx2", "bmi1", "bmi2", "f16c", "fma", "movbe", "xsave"],
    &["avx512bw", "avx512cd", "avx512dq", "avx512f", "avx512vl"],
];

/// Compatibility verdict matching `raye-cpu-check`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum CpuVerdict {
    /// x86-64-v2 or newer: runs Raye and all modern apps/games.
    Ok,
    /// x86-64-v1: runs Raye base OS, but some apps/games needing SSE4.2/POPCNT will not start.
    Old,
    /// Below x86-64-v1: cannot run Raye Linux.
    TooOld,
    /// `/proc/cpuinfo` unreadable or listed no CPU flags.
    Unknown,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CpuCheckReport {
    pub level: Option<u8>,
    pub verdict: CpuVerdict,
    pub missing: Vec<String>,
}

impl CpuCheckReport {
    /// True when every core meets the x86-64-v3 psABI microarchitecture baseline
    /// (`avx`, `avx2`, `bmi1`, `bmi2`, `f16c`, `fma`, `movbe`, `xsave`, `abm`).
    #[must_use]
    pub fn supports_amd64v3(&self) -> bool {
        self.level.is_some_and(|l| l >= 3)
    }
}

/// Parses glibc `ld.so --help` / `/lib64/ld-linux-x86-64.so.2 --help` output to check
/// whether the runtime dynamic linker reports `x86-64-v3 (supported, searched)`.
#[must_use]
pub fn parse_ld_so_supports_v3(output: &str) -> bool {
    output.lines().any(|line| {
        let trimmed = line.trim();
        trimmed.starts_with("x86-64-v3")
            && trimmed.contains("supported")
            && trimmed.contains("searched")
    })
}

/// Evaluates `/proc/cpuinfo` contents using the intersection of flags across every core.
#[must_use]
pub fn evaluate_cpuinfo(cpuinfo: &str) -> CpuCheckReport {
    let mut common: Option<BTreeSet<&str>> = None;

    for line in cpuinfo.lines() {
        if let Some((key, value)) = line.split_once(':') {
            if key.trim() == "flags" {
                let flags: BTreeSet<&str> = value.split_whitespace().collect();
                common = Some(match common {
                    None => flags,
                    Some(prev) => prev.intersection(&flags).copied().collect(),
                });
            }
        }
    }

    let Some(flags) = common.filter(|set| !set.is_empty()) else {
        return CpuCheckReport {
            level: None,
            verdict: CpuVerdict::Unknown,
            missing: Vec::new(),
        };
    };

    let mut level: usize = 0;
    for wanted in CPU_LEVELS {
        if wanted.iter().all(|flag| flags.contains(flag)) {
            level = level.saturating_add(1);
        } else {
            break;
        }
    }

    let level_u8 = u8::try_from(level).unwrap_or(4);
    if level >= 2 {
        return CpuCheckReport {
            level: Some(level_u8),
            verdict: CpuVerdict::Ok,
            missing: Vec::new(),
        };
    }

    let missing = CPU_LEVELS
        .get(level)
        .map(|wanted| {
            let mut m: Vec<String> = wanted
                .iter()
                .filter(|flag| !flags.contains(**flag))
                .map(|flag| (*flag).to_owned())
                .collect();
            m.sort();
            m
        })
        .unwrap_or_default();

    let verdict = if level == 1 {
        CpuVerdict::Old
    } else {
        CpuVerdict::TooOld
    };

    CpuCheckReport {
        level: Some(level_u8),
        verdict,
        missing,
    }
}

/// Read-only disk/OS preflight findings matching `raye-preflight`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum PreflightFindingKind {
    BitLocker,
    Hibernated,
    NtfsDirty,
    NtfsCheck,
    NtfsBusy,
    NtfsUnknown,
    SharedEfi,
    LinuxHibernated,
    LinuxCheck,
    BtrfsMulti,
    LinuxUnknown,
}

impl PreflightFindingKind {
    /// Whether this finding blocks shrinking the affected partition (or disk for swap hibernation).
    #[must_use]
    pub const fn blocks_shrink(self) -> bool {
        !matches!(self, Self::SharedEfi)
    }

    /// Maps `ntfs-3g.probe --readwrite` exit codes to Raye preflight findings.
    #[must_use]
    pub const fn from_ntfs_probe_exit(code: i32) -> Option<Self> {
        match code {
            0 => None,
            13 | 17 => Some(Self::NtfsCheck),
            14 => Some(Self::Hibernated),
            15 => Some(Self::NtfsDirty),
            16 => Some(Self::NtfsBusy),
            _ => Some(Self::NtfsUnknown),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PreflightFinding {
    pub kind: PreflightFindingKind,
    pub device: DevicePath,
    pub detail: String,
}

/// Complete read-only system preflight report.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PreflightReport {
    pub cpu: CpuCheckReport,
    #[serde(default)]
    pub amd64v3_supported: bool,
    pub memory_mib: u64,
    pub firmware: FirmwareMode,
    pub on_ac_power: Option<bool>,
    pub findings: Vec<PreflightFinding>,
}

impl PreflightReport {
    /// Combines `/proc/cpuinfo` x86-64 level with optional `ld.so --help` corroboration.
    ///
    /// Legacy `amd64` fallback is always preserved unless every core meets x86-64-v3
    /// and `ld.so` (when probed) confirms `x86-64-v3 (supported, searched)`.
    #[must_use]
    pub fn compute_amd64v3_supported(cpu: &CpuCheckReport, ld_so_help: Option<&str>) -> bool {
        if !cpu.supports_amd64v3() {
            return false;
        }
        match ld_so_help {
            Some(text) if !text.trim().is_empty() => parse_ld_so_supports_v3(text),
            _ => true,
        }
    }
    /// Verifies hard machine prerequisites before allowing installation to start.
    pub fn validate_for_install(&self, allow_old_cpu: bool, min_memory_mib: u64) -> Result<()> {
        let mut reasons = Vec::new();

        match self.cpu.verdict {
            CpuVerdict::Ok | CpuVerdict::Unknown => {}
            CpuVerdict::Old if allow_old_cpu => {}
            CpuVerdict::Old => {
                reasons.push(format!(
                    "CPU is x86-64-v1 (missing: {}); explicit acknowledgement required",
                    self.cpu.missing.join(", ")
                ));
            }
            CpuVerdict::TooOld => {
                reasons.push(format!(
                    "CPU does not meet x86-64 baseline (missing: {})",
                    self.cpu.missing.join(", ")
                ));
            }
        }

        if self.memory_mib < min_memory_mib {
            reasons.push(format!(
                "insufficient RAM: {} MiB available, {} MiB required",
                self.memory_mib, min_memory_mib
            ));
        }

        if !reasons.is_empty() {
            return Err(InstallerError::PreflightBlocked { reasons });
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cpu_check_intersects_flags_across_all_cores() {
        let cpuinfo = "\
processor\t: 0
flags\t\t: lm cmov cx8 fpu fxsr mmx sse sse2 cx16 lahf_lm popcnt pni sse4_1 sse4_2 ssse3

processor\t: 1
flags\t\t: lm cmov cx8 fpu fxsr mmx sse sse2 cx16 lahf_lm pni sse4_1 ssse3
";
        let report = evaluate_cpuinfo(cpuinfo);
        assert_eq!(report.level, Some(1));
        assert_eq!(report.verdict, CpuVerdict::Old);
        assert_eq!(report.missing, vec!["popcnt", "sse4_2"]);
    }

    #[test]
    fn cpu_check_handles_level_2_and_unreadable_input() {
        let v2 = "flags : lm cmov cx8 fpu fxsr mmx sse sse2 cx16 lahf_lm popcnt pni sse4_1 sse4_2 ssse3\n";
        let ok = evaluate_cpuinfo(v2);
        assert_eq!(ok.level, Some(2));
        assert_eq!(ok.verdict, CpuVerdict::Ok);
        assert!(ok.missing.is_empty());

        let unknown = evaluate_cpuinfo("");
        assert_eq!(unknown.level, None);
        assert_eq!(unknown.verdict, CpuVerdict::Unknown);
    }

    #[test]
    fn ntfs_probe_exit_codes_map_deterministically() {
        assert_eq!(PreflightFindingKind::from_ntfs_probe_exit(0), None);
        assert_eq!(
            PreflightFindingKind::from_ntfs_probe_exit(13),
            Some(PreflightFindingKind::NtfsCheck)
        );
        assert_eq!(
            PreflightFindingKind::from_ntfs_probe_exit(14),
            Some(PreflightFindingKind::Hibernated)
        );
        assert_eq!(
            PreflightFindingKind::from_ntfs_probe_exit(15),
            Some(PreflightFindingKind::NtfsDirty)
        );
        assert_eq!(
            PreflightFindingKind::from_ntfs_probe_exit(16),
            Some(PreflightFindingKind::NtfsBusy)
        );
        assert_eq!(
            PreflightFindingKind::from_ntfs_probe_exit(17),
            Some(PreflightFindingKind::NtfsCheck)
        );
        assert_eq!(
            PreflightFindingKind::from_ntfs_probe_exit(127),
            Some(PreflightFindingKind::NtfsUnknown)
        );
    }

    #[test]
    fn amd64v3_detection_combines_cpuinfo_level_and_ld_so_help() {
        let v3_flags = "flags : lm cmov cx8 fpu fxsr mmx sse sse2 cx16 lahf_lm popcnt pni sse4_1 sse4_2 ssse3 abm avx avx2 bmi1 bmi2 f16c fma movbe xsave\n";
        let v2_flags = "flags : lm cmov cx8 fpu fxsr mmx sse sse2 cx16 lahf_lm popcnt pni sse4_1 sse4_2 ssse3\n";
        let v3_cpu = evaluate_cpuinfo(v3_flags);
        let v2_cpu = evaluate_cpuinfo(v2_flags);

        let ld_ok = "Subdirectories of glibc-hwcaps directories, in priority order:\n  x86-64-v4\n  x86-64-v3 (supported, searched)\n  x86-64-v2 (supported, searched)\n";
        let ld_v2_only = "  x86-64-v3\n  x86-64-v2 (supported, searched)\n";

        assert!(parse_ld_so_supports_v3(ld_ok));
        assert!(!parse_ld_so_supports_v3(ld_v2_only));
        assert!(PreflightReport::compute_amd64v3_supported(&v3_cpu, Some(ld_ok)));
        assert!(!PreflightReport::compute_amd64v3_supported(&v2_cpu, Some(ld_ok)));
        assert!(!PreflightReport::compute_amd64v3_supported(&v3_cpu, Some(ld_v2_only)));
    }
}
