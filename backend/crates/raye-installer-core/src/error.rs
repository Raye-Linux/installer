use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::state::{InstallStage, InstallerPhase};

/// Machine-readable refusal codes matching Raye Setup's disk & safety rules.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum RefusalCode {
    DiskNotFound,
    DiskChanged,
    LiveMediaProtected,
    TableUnreadable,
    DiskTooSmall,
    NotEnoughFreeSpace,
    PartitionNotFound,
    PartitionProtected,
    FilesystemNotShrinkable,
    ShrinkBlocked,
    ShrinkBelowMinimum,
    MbrSlotLimit,
    MbrSectorLimit,
    MbrExtendedUnsupported,
    KeepInsufficientSpace,
    FirmwareMismatch,
    ArithmeticOverflow,
}

/// Record of a single rollback step that failed during cleanup.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RollbackFailure {
    pub action: String,
    pub detail: String,
}

/// Complete report of transactional rollback execution.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct RollbackReport {
    pub attempted: usize,
    pub succeeded: usize,
    pub failures: Vec<RollbackFailure>,
}

impl RollbackReport {
    #[must_use]
    pub fn is_clean(&self) -> bool {
        self.failures.is_empty()
    }
}

/// Exhaustive, explicit error type for the Raye Linux installer backend.
///
/// Every failure mode is represented as data so the backend never panics.
#[derive(Debug, Error)]
pub enum InstallerError {
    #[error("validation error on '{field}': {reason}")]
    Validation { field: String, reason: String },

    #[error("operation refused ({code:?}): {detail}")]
    Refused { code: RefusalCode, detail: String },

    #[error("invalid state transition from {from:?} to {to:?}")]
    InvalidTransition {
        from: InstallerPhase,
        to: InstallerPhase,
    },

    #[error("preflight checks blocked installation: {}", reasons.join("; "))]
    PreflightBlocked { reasons: Vec<String> },

    #[error("command '{program}' failed (exit code: {code:?}): {stderr}")]
    SystemCommand {
        program: String,
        code: Option<i32>,
        stderr: String,
    },

    #[error("I/O error during {operation} on '{path}': {detail}")]
    Io {
        path: String,
        operation: String,
        detail: String,
    },

    #[error("parse error in {context}: {detail}")]
    Parse { context: String, detail: String },

    #[error("post-write verification failed: {detail}")]
    VerificationFailed { detail: String },

    #[error("entropy generation failed: {detail}")]
    Entropy { detail: String },

    #[error("installation cancelled at stage {stage:?}")]
    Cancelled {
        stage: InstallStage,
        rollback: RollbackReport,
    },

    #[error("stage {stage:?} failed: {source}")]
    StepFailed {
        stage: InstallStage,
        #[source]
        source: Box<InstallerError>,
        rollback: RollbackReport,
    },
}

impl InstallerError {
    #[must_use]
    pub fn validation(field: impl Into<String>, reason: impl Into<String>) -> Self {
        Self::Validation {
            field: field.into(),
            reason: reason.into(),
        }
    }

    #[must_use]
    pub fn refused(code: RefusalCode, detail: impl Into<String>) -> Self {
        Self::Refused {
            code,
            detail: detail.into(),
        }
    }

    #[must_use]
    pub fn io(
        path: impl Into<String>,
        operation: impl Into<String>,
        detail: impl Into<String>,
    ) -> Self {
        Self::Io {
            path: path.into(),
            operation: operation.into(),
            detail: detail.into(),
        }
    }

    #[must_use]
    pub fn parse(context: impl Into<String>, detail: impl Into<String>) -> Self {
        Self::Parse {
            context: context.into(),
            detail: detail.into(),
        }
    }
}

pub type Result<T> = std::result::Result<T, InstallerError>;
