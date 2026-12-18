//! Pure domain types, zeroizing secrets, state machine, preflight checks,
//! and Raye Linux disk safety planner.
//!
//! This crate performs **zero** I/O, spawns **zero** processes, uses **zero**
//! `unsafe` code, and forbids `unwrap`, `expect`, `panic`, and unchecked indexing.

pub mod config;
pub mod disk;
pub mod error;
pub mod preflight;
pub mod secret;
pub mod state;
