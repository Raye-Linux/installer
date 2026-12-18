use raye_installer_core::config::DevicePath;
use raye_installer_core::disk::DiskInfo;
use raye_installer_core::error::Result;
use raye_installer_core::preflight::PreflightReport;
use raye_installer_core::secret::SecretString;

/// Explicit argv-based command specification.
///
/// By construction, the backend never passes commands through a shell (`/bin/sh -c`),
/// preventing shell metacharacter injection. Sensitive inputs (passphrases, passwords)
/// are carried in `stdin_secret` and piped via stdin instead of argv (which is visible
/// in `/proc/<pid>/cmdline`).
#[derive(Debug, Clone)]
pub struct CommandSpec {
    pub program: String,
    pub args: Vec<String>,
    pub stdin_secret: Option<SecretString>,
}

impl CommandSpec {
    #[must_use]
    pub fn new(program: impl Into<String>, args: Vec<String>) -> Self {
        Self {
            program: program.into(),
            args,
            stdin_secret: None,
        }
    }

    #[must_use]
    pub fn with_stdin_secret(mut self, secret: SecretString) -> Self {
        self.stdin_secret = Some(secret);
        self
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CommandOutput {
    pub exit_code: Option<i32>,
    pub stdout: String,
    pub stderr: String,
}

impl CommandOutput {
    #[must_use]
    pub const fn success(&self) -> bool {
        matches!(self.exit_code, Some(0))
    }
}

/// Abstract OS/hardware boundary isolating all side effects from domain logic.
pub trait SystemBoundary: std::fmt::Debug + Send + Sync {
    /// Collects read-only hardware & OS preflight diagnostics.
    fn probe_preflight(&self) -> Result<PreflightReport>;

    /// Probes all block devices and their current partition tables.
    fn probe_disks(&self) -> Result<Vec<DiskInfo>>;

    /// Executes an argv command and fails explicitly if the exit code is non-zero.
    fn run_command(&self, spec: &CommandSpec) -> Result<CommandOutput>;

    /// Executes an argv command and returns its exit code without treating non-zero as error.
    fn run_command_status(&self, spec: &CommandSpec) -> Result<CommandOutput>;

    /// Writes a non-secret file with explicit POSIX mode bits (atomically where supported).
    fn write_file(&self, path: &str, content: &[u8], mode: u32) -> Result<()>;

    /// Creates a secret file with restrictive permissions (e.g. `0o600`) BEFORE writing bytes.
    fn write_secret_file(&self, path: &str, secret: &str, mode: u32) -> Result<()>;

    /// Reads a UTF-8 file with an explicit upper byte bound to prevent memory exhaustion.
    fn read_to_string_bounded(&self, path: &str, max_bytes: usize) -> Result<String>;

    /// Creates a directory and any missing parents.
    fn create_dir_all(&self, path: &str) -> Result<()>;

    /// Removes an empty directory (used during mountpoint cleanup/rollback).
    fn remove_dir(&self, path: &str) -> Result<()>;

    /// Checks whether a filesystem path exists.
    fn path_exists(&self, path: &str) -> bool;

    /// Looks up the filesystem UUID of a partition or mapper device (e.g. via `blkid`).
    fn partition_uuid(&self, device: &DevicePath) -> Result<String>;

    /// Draws 32 cryptographically secure random bytes from the OS CSPRNG.
    fn generate_entropy_32(&self) -> Result<[u8; 32]>;
}
