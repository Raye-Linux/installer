use raye_installer_core::error::{RollbackFailure, RollbackReport};
use raye_installer_sys::traits::{CommandSpec, SystemBoundary};

/// Compensating actions registered as resources are acquired during installation.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RollbackAction {
    Unmount { mountpoint: String },
    CloseLuks { mapper_name: String },
    RemoveDir { path: String },
}

impl RollbackAction {
    #[must_use]
    pub fn describe(&self) -> String {
        match self {
            Self::Unmount { mountpoint } => format!("umount {mountpoint}"),
            Self::CloseLuks { mapper_name } => format!("cryptsetup close {mapper_name}"),
            Self::RemoveDir { path } => format!("rmdir {path}"),
        }
    }

    fn execute(&self, sys: &dyn SystemBoundary) -> raye_installer_core::error::Result<()> {
        match self {
            Self::Unmount { mountpoint } => {
                let cmd = CommandSpec::new("umount", vec![mountpoint.clone()]);
                sys.run_command(&cmd)?;
                Ok(())
            }
            Self::CloseLuks { mapper_name } => {
                let cmd = CommandSpec::new(
                    "cryptsetup",
                    vec!["close".to_owned(), mapper_name.clone()],
                );
                sys.run_command(&cmd)?;
                Ok(())
            }
            Self::RemoveDir { path } => sys.remove_dir(path),
        }
    }
}

/// Deterministic LIFO rollback stack that never panics and never short-circuits.
///
/// Even if one cleanup step fails (e.g., busy mount), all remaining cleanup steps
/// still execute and every failure is recorded in [`RollbackReport`].
#[derive(Debug, Default)]
pub struct RollbackStack {
    actions: Vec<RollbackAction>,
}

impl RollbackStack {
    #[must_use]
    pub const fn new() -> Self {
        Self {
            actions: Vec::new(),
        }
    }

    pub fn push(&mut self, action: RollbackAction) {
        self.actions.push(action);
    }

    #[must_use]
    pub fn len(&self) -> usize {
        self.actions.len()
    }

    #[must_use]
    pub fn is_empty(&self) -> bool {
        self.actions.is_empty()
    }

    /// Executes all registered actions in strict LIFO order, draining the stack.
    pub fn execute_all(&mut self, sys: &dyn SystemBoundary) -> RollbackReport {
        let mut report = RollbackReport::default();
        while let Some(action) = self.actions.pop() {
            report.attempted = report.attempted.saturating_add(1);
            match action.execute(sys) {
                Ok(()) => {
                    report.succeeded = report.succeeded.saturating_add(1);
                }
                Err(err) => {
                    report.failures.push(RollbackFailure {
                        action: action.describe(),
                        detail: err.to_string(),
                    });
                }
            }
        }
        report
    }
}

#[cfg(test)]
mod tests {
    use raye_installer_sys::fake::FakeSystem;

    use super::*;

    #[test]
    fn rollback_executes_strict_lifo_and_continues_past_individual_failures(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let sys = FakeSystem::realistic_uefi_fixture();
        sys.inject_command_failure("umount /target/boot/efi")?;

        let mut stack = RollbackStack::new();
        stack.push(RollbackAction::CloseLuks {
            mapper_name: "raye_crypt".to_owned(),
        });
        stack.push(RollbackAction::Unmount {
            mountpoint: "/target".to_owned(),
        });
        stack.push(RollbackAction::Unmount {
            mountpoint: "/target/boot".to_owned(),
        });
        stack.push(RollbackAction::Unmount {
            mountpoint: "/target/boot/efi".to_owned(),
        });

        let report = stack.execute_all(&sys);
        assert_eq!(report.attempted, 4);
        assert_eq!(report.succeeded, 3);
        assert_eq!(report.failures.len(), 1);
        assert!(!report.is_clean());

        let cmds = sys.recorded_commands()?;
        let rendered: Vec<String> = cmds
            .iter()
            .map(|c| format!("{} {}", c.program, c.args.join(" ")))
            .collect();
        assert_eq!(
            rendered,
            vec![
                "umount /target/boot/efi",
                "umount /target/boot",
                "umount /target",
                "cryptsetup close raye_crypt",
            ]
        );
        Ok(())
    }
}
