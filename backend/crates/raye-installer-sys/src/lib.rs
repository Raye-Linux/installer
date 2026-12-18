//! System abstraction boundary for the Raye Linux installer backend.
//!
//! Isolates all OS, filesystem, process, and entropy interactions behind
//! [`traits::SystemBoundary`], providing both a memory-safe production
//! [`linux::LinuxSystem`] and a deterministic fault-injecting [`fake::FakeSystem`].

pub mod fake;
pub mod linux;
pub mod traits;
