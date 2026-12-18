use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

use serde::{Deserialize, Serialize};

use crate::error::{InstallerError, Result};

/// High-level lifecycle phases of the installer backend state machine.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum InstallerPhase {
    Idle,
    Probing,
    Planned,
    Installing,
    RollingBack,
    Completed,
    Failed,
    Cancelled,
}

/// Ordered stages of a Raye Linux installation transaction.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum InstallStage {
    Preflight,
    PartitionDisk,
    VerifyPartitionTable,
    SetupEncryption,
    MountFilesystems,
    UnpackRootfs,
    ConfigureBaseSystem,
    ConfigureUserAndLocale,
    ConfigureRecoveryAndTpm,
    InstallBootloader,
    ConfigureDesktop,
    FinalizeAndUnmount,
}

impl InstallStage {
    pub const ALL: [Self; 12] = [
        Self::Preflight,
        Self::PartitionDisk,
        Self::VerifyPartitionTable,
        Self::SetupEncryption,
        Self::MountFilesystems,
        Self::UnpackRootfs,
        Self::ConfigureBaseSystem,
        Self::ConfigureUserAndLocale,
        Self::ConfigureRecoveryAndTpm,
        Self::InstallBootloader,
        Self::ConfigureDesktop,
        Self::FinalizeAndUnmount,
    ];

    /// Deterministic percentage milestone for progress reporting (0..=100).
    #[must_use]
    pub const fn progress_percent(self) -> u8 {
        match self {
            Self::Preflight => 5,
            Self::PartitionDisk => 15,
            Self::VerifyPartitionTable => 20,
            Self::SetupEncryption => 28,
            Self::MountFilesystems => 34,
            Self::UnpackRootfs => 68,
            Self::ConfigureBaseSystem => 76,
            Self::ConfigureUserAndLocale => 82,
            Self::ConfigureRecoveryAndTpm => 87,
            Self::InstallBootloader => 93,
            Self::ConfigureDesktop => 97,
            Self::FinalizeAndUnmount => 100,
        }
    }
}

/// Structured progress event streamed to UI frontends (QML / CLI / IPC).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProgressEvent {
    pub phase: InstallerPhase,
    pub stage: Option<InstallStage>,
    pub percent: u8,
    pub message: String,
}

/// Explicit finite state machine enforcing valid installer lifecycle transitions.
#[derive(Debug, Clone)]
pub struct StateMachine {
    phase: InstallerPhase,
    history: Vec<InstallerPhase>,
}

impl Default for StateMachine {
    fn default() -> Self {
        Self::new()
    }
}

impl StateMachine {
    #[must_use]
    pub fn new() -> Self {
        Self {
            phase: InstallerPhase::Idle,
            history: vec![InstallerPhase::Idle],
        }
    }

    #[must_use]
    pub const fn phase(&self) -> InstallerPhase {
        self.phase
    }

    #[must_use]
    pub fn history(&self) -> &[InstallerPhase] {
        &self.history
    }

    /// Validates and commits a phase transition.
    pub fn transition_to(&mut self, next: InstallerPhase) -> Result<()> {
        let allowed = matches!(
            (self.phase, next),
            (InstallerPhase::Idle, InstallerPhase::Probing | InstallerPhase::Planned | InstallerPhase::Installing)
                | (InstallerPhase::Probing, InstallerPhase::Idle | InstallerPhase::Planned | InstallerPhase::Failed)
                | (InstallerPhase::Planned, InstallerPhase::Probing | InstallerPhase::Installing | InstallerPhase::Idle)
                | (InstallerPhase::Installing, InstallerPhase::Completed | InstallerPhase::RollingBack)
                | (InstallerPhase::RollingBack, InstallerPhase::Failed | InstallerPhase::Cancelled)
                | (InstallerPhase::Failed | InstallerPhase::Cancelled, InstallerPhase::Idle | InstallerPhase::Probing)
        );

        if !allowed {
            return Err(InstallerError::InvalidTransition {
                from: self.phase,
                to: next,
            });
        }

        self.phase = next;
        self.history.push(next);
        Ok(())
    }
}

/// Lock-free cooperative cancellation token shared across orchestrator stages.
#[derive(Debug, Clone, Default)]
pub struct CancellationToken {
    cancelled: Arc<AtomicBool>,
}

impl CancellationToken {
    #[must_use]
    pub fn new() -> Self {
        Self::default()
    }

    pub fn cancel(&self) {
        self.cancelled.store(true, Ordering::SeqCst);
    }

    #[must_use]
    pub fn is_cancelled(&self) -> bool {
        self.cancelled.load(Ordering::SeqCst)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn state_machine_allows_happy_path_and_blocks_illegal_jumps() {
        let mut fsm = StateMachine::new();
        assert_eq!(fsm.phase(), InstallerPhase::Idle);
        assert!(fsm.transition_to(InstallerPhase::Completed).is_err());
        assert!(fsm.transition_to(InstallerPhase::Probing).is_ok());
        assert!(fsm.transition_to(InstallerPhase::Planned).is_ok());
        assert!(fsm.transition_to(InstallerPhase::Installing).is_ok());
        assert!(fsm.transition_to(InstallerPhase::Completed).is_ok());
        // Completed is terminal.
        assert!(fsm.transition_to(InstallerPhase::Installing).is_err());
        assert!(fsm.transition_to(InstallerPhase::Idle).is_err());
    }

    #[test]
    fn state_machine_supports_rollback_recovery_to_idle() {
        let mut fsm = StateMachine::new();
        assert!(fsm.transition_to(InstallerPhase::Installing).is_ok());
        assert!(fsm.transition_to(InstallerPhase::RollingBack).is_ok());
        assert!(fsm.transition_to(InstallerPhase::Failed).is_ok());
        assert!(fsm.transition_to(InstallerPhase::Idle).is_ok());
    }
}
