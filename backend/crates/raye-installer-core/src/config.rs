use serde::{Deserialize, Serialize};

use crate::disk::InstallTargetRequest;
use crate::error::{InstallerError, Result};
use crate::secret::SecretString;

const RESERVED_USERNAMES: &[&str] = &[
    "root",
    "daemon",
    "bin",
    "sys",
    "sync",
    "games",
    "man",
    "lp",
    "mail",
    "news",
    "uucp",
    "proxy",
    "www-data",
    "backup",
    "list",
    "irc",
    "nobody",
    "systemd-network",
    "systemd-resolve",
    "messagebus",
    "syslog",
    "_apt",
    "live",
    "raye-live",
];

/// Validated POSIX username matching Raye's `^[a-z_][a-z0-9_.-]{0,31}$`.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct Username(String);

impl Username {
    pub fn parse(raw: impl Into<String>) -> Result<Self> {
        let s = raw.into();
        if s.is_empty() || s.len() > 32 {
            return Err(InstallerError::validation(
                "username",
                "must be between 1 and 32 ASCII characters",
            ));
        }
        let mut chars = s.chars();
        let first = chars
            .next()
            .ok_or_else(|| InstallerError::validation("username", "cannot be empty"))?;
        if !(first.is_ascii_lowercase() || first == '_') {
            return Err(InstallerError::validation(
                "username",
                "must start with a lowercase ASCII letter or '_'",
            ));
        }
        if !chars.all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, '_' | '.' | '-'))
        {
            return Err(InstallerError::validation(
                "username",
                "may only contain lowercase ASCII letters, digits, '_', '.', or '-'",
            ));
        }
        if s == "." || s == ".." || RESERVED_USERNAMES.contains(&s.as_str()) {
            return Err(InstallerError::validation(
                "username",
                format!("'{s}' is reserved by the system"),
            ));
        }
        Ok(Self(s))
    }

    #[must_use]
    pub fn as_str(&self) -> &str {
        self.0.as_str()
    }
}

impl TryFrom<String> for Username {
    type Error = InstallerError;

    fn try_from(value: String) -> Result<Self> {
        Self::parse(value)
    }
}

impl From<Username> for String {
    fn from(value: Username) -> Self {
        value.0
    }
}

/// Validated RFC-1123 single-label hostname.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct Hostname(String);

impl Hostname {
    pub fn parse(raw: impl Into<String>) -> Result<Self> {
        let s = raw.into();
        if s.is_empty() || s.len() > 63 {
            return Err(InstallerError::validation(
                "hostname",
                "must be between 1 and 63 characters",
            ));
        }
        if s.starts_with('-') || s.ends_with('-') {
            return Err(InstallerError::validation(
                "hostname",
                "cannot start or end with '-'",
            ));
        }
        if !s
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
        {
            return Err(InstallerError::validation(
                "hostname",
                "must contain only lowercase ASCII letters, digits, and '-'",
            ));
        }
        Ok(Self(s))
    }

    #[must_use]
    pub fn as_str(&self) -> &str {
        self.0.as_str()
    }
}

impl TryFrom<String> for Hostname {
    type Error = InstallerError;

    fn try_from(value: String) -> Result<Self> {
        Self::parse(value)
    }
}

impl From<Hostname> for String {
    fn from(value: Hostname) -> Self {
        value.0
    }
}

/// Validated system locale identifier (e.g. `en_US.UTF-8`, `fr_FR.UTF-8`).
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct Locale(String);

impl Locale {
    pub fn parse(raw: impl Into<String>) -> Result<Self> {
        let s = raw.into();
        if s.len() < 2 || s.len() > 32 {
            return Err(InstallerError::validation(
                "locale",
                "must be between 2 and 32 characters",
            ));
        }
        if !s
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-' | '.' | '@'))
            || s.contains("..")
        {
            return Err(InstallerError::validation(
                "locale",
                "contains invalid characters",
            ));
        }
        Ok(Self(s))
    }

    #[must_use]
    pub fn as_str(&self) -> &str {
        self.0.as_str()
    }
}

impl TryFrom<String> for Locale {
    type Error = InstallerError;

    fn try_from(value: String) -> Result<Self> {
        Self::parse(value)
    }
}

impl From<Locale> for String {
    fn from(value: Locale) -> Self {
        value.0
    }
}

/// Validated XKB keyboard layout + optional variant.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct KeyboardLayout {
    pub layout: String,
    #[serde(default)]
    pub variant: Option<String>,
}

impl KeyboardLayout {
    pub fn new(layout: impl Into<String>, variant: Option<String>) -> Result<Self> {
        let layout = layout.into();
        if !is_safe_xkb_token(&layout) {
            return Err(InstallerError::validation(
                "keyboard.layout",
                "must be 1..=32 ASCII alphanumeric, '_' or '-' characters",
            ));
        }
        if let Some(ref v) = variant {
            if !v.is_empty() && !is_safe_xkb_token(v) {
                return Err(InstallerError::validation(
                    "keyboard.variant",
                    "contains invalid characters",
                ));
            }
        }
        Ok(Self {
            layout,
            variant: variant.filter(|v| !v.is_empty()),
        })
    }
}

fn is_safe_xkb_token(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 32
        && s.chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-'))
}

/// Validated canonical Linux block device path (`/dev/...`).
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
#[serde(try_from = "String", into = "String")]
pub struct DevicePath(String);

impl DevicePath {
    pub fn parse(raw: impl Into<String>) -> Result<Self> {
        let s = raw.into();
        if !s.starts_with("/dev/") || s.len() <= 5 || s.len() > 128 {
            return Err(InstallerError::validation(
                "device_path",
                "must be a valid /dev/... path",
            ));
        }
        if s.contains("..")
            || s.ends_with('/')
            || !s
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || matches!(c, '/' | '-' | '_' | '.'))
        {
            return Err(InstallerError::validation(
                "device_path",
                "contains disallowed path characters",
            ));
        }
        Ok(Self(s))
    }

    #[must_use]
    pub fn as_str(&self) -> &str {
        self.0.as_str()
    }

    /// Computes the Linux partition device path for a disk + 1-based partition number.
    ///
    /// Disks ending in a digit (e.g. `/dev/nvme0n1`, `/dev/mmcblk0`, `/dev/loop0`)
    /// use the `p<N>` suffix; others (e.g. `/dev/sda`, `/dev/vda`) use `<N>`.
    pub fn partition_path(&self, number: u32) -> Result<Self> {
        if number == 0 {
            return Err(InstallerError::validation(
                "partition_number",
                "partition numbers are 1-based",
            ));
        }
        let needs_p = self.0.chars().last().is_some_and(|c| c.is_ascii_digit());
        let formatted = if needs_p {
            format!("{}p{number}", self.0)
        } else {
            format!("{}{number}", self.0)
        };
        Self::parse(formatted)
    }
}

impl TryFrom<String> for DevicePath {
    type Error = InstallerError;

    fn try_from(value: String) -> Result<Self> {
        Self::parse(value)
    }
}

impl From<DevicePath> for String {
    fn from(value: DevicePath) -> Self {
        value.0
    }
}

/// Target system firmware boot mode.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum FirmwareMode {
    Uefi,
    Bios,
}

/// Raye Linux desktop choices from Setup's "Choose your desktop" page.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum DesktopChoice {
    #[default]
    Plasma,
    Hyprland,
    PlasmaStandard,
}

impl DesktopChoice {
    /// Extra package to install on top of the base Plasma image, if any.
    #[must_use]
    pub fn extra_package(self) -> Option<&'static str> {
        match self {
            Self::Plasma => None,
            Self::Hyprland => Some("raye-hyprland"),
            Self::PlasmaStandard => Some("raye-plasma-standard"),
        }
    }

    /// Wayland session name written into SDDM autologin/default session config.
    #[must_use]
    pub fn wayland_session(self) -> &'static str {
        match self {
            Self::Plasma => "plasma",
            Self::Hyprland => "raye-hyprland",
            Self::PlasmaStandard => "raye-plasma-standard",
        }
    }
}

/// Disk encryption configuration (LUKS2 + optional TPM 2.0 PCR 7 auto-unlock).
#[derive(Debug, Clone, Deserialize)]
#[serde(tag = "mode", rename_all = "kebab-case")]
pub enum EncryptionConfig {
    Disabled,
    Luks2 {
        passphrase: SecretString,
        #[serde(default = "default_true")]
        bind_tpm2: bool,
    },
}

const fn default_true() -> bool {
    true
}

impl EncryptionConfig {
    pub fn validate(&self) -> Result<()> {
        match self {
            Self::Disabled => Ok(()),
            Self::Luks2 { passphrase, .. } => {
                if passphrase.len() < 8 {
                    return Err(InstallerError::validation(
                        "encryption.passphrase",
                        "LUKS2 passphrase must be at least 8 bytes",
                    ));
                }
                Ok(())
            }
        }
    }

    #[must_use]
    pub fn is_encrypted(&self) -> bool {
        matches!(self, Self::Luks2 { .. })
    }
}

/// User account configuration for the installed system.
#[derive(Debug, Clone, Deserialize)]
pub struct UserAccountSpec {
    pub username: Username,
    pub full_name: String,
    pub password: SecretString,
    #[serde(default)]
    pub autologin: bool,
}

impl UserAccountSpec {
    pub fn validate(&self) -> Result<()> {
        if self.full_name.len() > 128
            || self.full_name.contains(':')
            || self.full_name.chars().any(char::is_control)
        {
            return Err(InstallerError::validation(
                "user.full_name",
                "cannot contain ':' or control characters and must be <= 128 bytes",
            ));
        }
        if self.password.is_empty() {
            return Err(InstallerError::validation(
                "user.password",
                "password cannot be empty",
            ));
        }
        Ok(())
    }
}

/// Complete, validated installation specification submitted to the engine.
#[derive(Debug, Clone, Deserialize)]
pub struct InstallSpec {
    pub firmware: FirmwareMode,
    pub target: InstallTargetRequest,
    pub hostname: Hostname,
    pub locale: Locale,
    pub timezone: String,
    pub keyboard: KeyboardLayout,
    pub user: UserAccountSpec,
    pub encryption: EncryptionConfig,
    #[serde(default)]
    pub desktop: DesktopChoice,
    #[serde(default = "default_squashfs_source")]
    pub rootfs_image: String,
    #[serde(default = "default_target_root")]
    pub target_mount_root: String,
    /// Allow installing on a Level-1 ("old") x86-64 CPU after warning acknowledgement.
    #[serde(default)]
    pub allow_old_cpu: bool,
}

fn default_squashfs_source() -> String {
    "/cdrom/casper/filesystem.squashfs".to_owned()
}

fn default_target_root() -> String {
    "/target".to_owned()
}

impl InstallSpec {
    pub fn validate(&self) -> Result<()> {
        let _ = KeyboardLayout::new(self.keyboard.layout.clone(), self.keyboard.variant.clone())?;
        self.user.validate()?;
        self.encryption.validate()?;
        validate_timezone(&self.timezone)?;
        validate_abs_path("rootfs_image", &self.rootfs_image)?;
        validate_abs_path("target_mount_root", &self.target_mount_root)?;
        Ok(())
    }
}

fn validate_timezone(tz: &str) -> Result<()> {
    if tz.is_empty()
        || tz.len() > 64
        || tz.starts_with('/')
        || tz.contains("..")
        || !tz
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '/' | '_' | '-' | '+'))
    {
        return Err(InstallerError::validation(
            "timezone",
            "must be a valid IANA timezone like 'UTC' or 'Europe/Paris'",
        ));
    }
    Ok(())
}

fn validate_abs_path(field: &str, path: &str) -> Result<()> {
    if !path.starts_with('/')
        || path.len() > 256
        || path.contains("..")
        || path.chars().any(char::is_control)
    {
        return Err(InstallerError::validation(
            field,
            "must be a clean absolute path without '..' or control characters",
        ));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn username_validation_enforces_posix_and_reserved_names() {
        assert!(Username::parse("techoraye").is_ok());
        assert!(Username::parse("_dev-01.user").is_ok());
        assert!(Username::parse("root").is_err());
        assert!(Username::parse("Upper").is_err());
        assert!(Username::parse("1startsdigit").is_err());
        assert!(Username::parse("bad;rm -rf /").is_err());
        assert!(Username::parse("a".repeat(33)).is_err());
    }

    #[test]
    fn device_path_partition_naming_handles_nvme_and_sata(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let nvme = DevicePath::parse("/dev/nvme0n1")?;
        let sda = DevicePath::parse("/dev/sda")?;
        assert_eq!(
            nvme.partition_path(2).ok().map(String::from).as_deref(),
            Some("/dev/nvme0n1p2")
        );
        assert_eq!(
            sda.partition_path(2).ok().map(String::from).as_deref(),
            Some("/dev/sda2")
        );
        assert!(DevicePath::parse("/dev/../etc/passwd").is_err());
        assert!(DevicePath::parse("/tmp/disk").is_err());
        Ok(())
    }

    #[test]
    fn hostname_validation_rejects_invalid_labels() {
        assert!(Hostname::parse("raye-workstation-01").is_ok());
        assert!(Hostname::parse("-leading").is_err());
        assert!(Hostname::parse("trailing-").is_err());
        assert!(Hostname::parse("bad_underscore").is_err());
        assert!(Hostname::parse("UPPER").is_err());
    }
}
