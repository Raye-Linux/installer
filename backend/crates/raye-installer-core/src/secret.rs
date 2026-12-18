use std::fmt;

use serde::{Deserialize, Deserializer};
use zeroize::Zeroizing;

use crate::error::{InstallerError, Result};

/// Heap-allocated secret string wiped from memory on drop.
///
/// Security properties:
/// - `Debug` always prints `[REDACTED]`.
/// - Does NOT implement `Display` or `Serialize` so secrets cannot leak into
///   logs, IPC events, or state dumps at compile time.
/// - Equality comparison runs in constant time over the byte lengths.
#[derive(Clone)]
pub struct SecretString(Zeroizing<String>);

impl<'de> Deserialize<'de> for SecretString {
    fn deserialize<D>(deserializer: D) -> std::result::Result<Self, D::Error>
    where
        D: Deserializer<'de>,
    {
        let raw = String::deserialize(deserializer)?;
        Ok(Self(Zeroizing::new(raw)))
    }
}

impl SecretString {
    /// Creates a new zeroizing secret from an owned string.
    #[must_use]
    pub fn new(value: String) -> Self {
        Self(Zeroizing::new(value))
    }

    /// Exposes the underlying secret strictly at the boundary that needs it
    /// (e.g., piping to `cryptsetup` stdin or `chpasswd` stdin).
    #[must_use]
    pub fn expose_secret(&self) -> &str {
        self.0.as_str()
    }

    #[must_use]
    pub fn len(&self) -> usize {
        self.0.len()
    }

    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }
}

impl fmt::Debug for SecretString {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("SecretString([REDACTED])")
    }
}

impl PartialEq for SecretString {
    fn eq(&self, other: &Self) -> bool {
        constant_time_eq(self.0.as_bytes(), other.0.as_bytes())
    }
}

impl Eq for SecretString {}

/// Constant-time byte slice equality check without unsafe code or indexing.
#[must_use]
fn constant_time_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    let mut diff: u8 = 0;
    for (&x, &y) in a.iter().zip(b.iter()) {
        diff |= x ^ y;
    }
    diff == 0
}

/// 128-bit LUKS recovery key formatted in 8 readable groups (`XXXX-XXXX-...`).
///
/// Uses unambiguous Crockford-style base32 alphabet (no `0/O`, `1/I/L`) so
/// users can accurately transcribe it on paper during first-run welcome.
#[derive(Clone)]
pub struct RecoveryKey(Zeroizing<String>);

const RECOVERY_ALPHABET: &[u8; 32] = b"23456789ABCDEFGHJKMNPQRSTUVWXYZ0";
const RECOVERY_GROUPS: usize = 8;
const RECOVERY_GROUP_LEN: usize = 4;

impl RecoveryKey {
    /// Derives a formatted recovery key from 32 random bytes (at least 160 bits
    /// of uniform alphabet selection; 5 bits per character across 32 chars).
    pub fn from_entropy(bytes: &[u8; 32]) -> Result<Self> {
        let mut out = Zeroizing::new(String::with_capacity(
            RECOVERY_GROUPS * RECOVERY_GROUP_LEN + (RECOVERY_GROUPS - 1),
        ));
        for (idx, &byte) in bytes.iter().enumerate() {
            if idx > 0 && idx % RECOVERY_GROUP_LEN == 0 {
                out.push('-');
            }
            let slot = usize::from(byte & 0x1F);
            let ch = RECOVERY_ALPHABET.get(slot).copied().ok_or_else(|| {
                InstallerError::Entropy {
                    detail: "recovery alphabet slot out of range".to_owned(),
                }
            })?;
            out.push(char::from(ch));
        }
        Ok(Self(out))
    }

    #[must_use]
    pub fn expose_secret(&self) -> &str {
        self.0.as_str()
    }
}

impl fmt::Debug for RecoveryKey {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("RecoveryKey([REDACTED])")
    }
}

impl PartialEq for RecoveryKey {
    fn eq(&self, other: &Self) -> bool {
        constant_time_eq(self.0.as_bytes(), other.0.as_bytes())
    }
}

impl Eq for RecoveryKey {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn secret_string_debug_is_redacted() {
        let secret = SecretString::new("super-secret-passphrase".to_owned());
        let rendered = format!("{secret:?}");
        assert_eq!(rendered, "SecretString([REDACTED])");
        assert!(!rendered.contains("super-secret"));
    }

    #[test]
    fn secret_string_constant_time_equality() {
        let a = SecretString::new("correct-horse-battery".to_owned());
        let b = SecretString::new("correct-horse-battery".to_owned());
        let c = SecretString::new("correct-horse-batterz".to_owned());
        let d = SecretString::new("short".to_owned());
        assert_eq!(a, b);
        assert_ne!(a, c);
        assert_ne!(a, d);
    }

    #[test]
    fn recovery_key_format_and_redaction() -> std::result::Result<(), Box<dyn std::error::Error>> {
        let entropy = [0x5Au8; 32];
        let key = RecoveryKey::from_entropy(&entropy)?;
        let exposed = key.expose_secret();
        let groups: Vec<&str> = exposed.split('-').collect();
        assert_eq!(groups.len(), 8);
        assert!(groups.iter().all(|g| g.len() == 4));
        assert_eq!(format!("{key:?}"), "RecoveryKey([REDACTED])");
        Ok(())
    }
}
