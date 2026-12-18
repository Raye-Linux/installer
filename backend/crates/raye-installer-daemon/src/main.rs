use std::env;
use std::io::{self, Write};
use std::process::ExitCode;

use raye_installer_daemon::DaemonSession;
use raye_installer_sys::fake::FakeSystem;
use raye_installer_sys::linux::LinuxSystem;
use raye_installer_sys::traits::SystemBoundary;

fn main() -> ExitCode {
    tracing_subscriber::fmt()
        .with_writer(io::stderr)
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| tracing_subscriber::EnvFilter::new("info")),
        )
        .json()
        .init();

    let mut dry_run = false;
    let mut subcommand: Option<String> = None;

    for arg in env::args().skip(1) {
        match arg.as_str() {
            "--dry-run" => dry_run = true,
            "-h" | "--help" => {
                let _ = write_usage(&mut io::stdout().lock());
                return ExitCode::SUCCESS;
            }
            other if subcommand.is_none() => subcommand = Some(other.to_owned()),
            unexpected => {
                let _ = writeln!(io::stderr().lock(), "unexpected argument: {unexpected}");
                let _ = write_usage(&mut io::stderr().lock());
                return ExitCode::from(2);
            }
        }
    }

    let linux_sys = LinuxSystem::new();
    let fake_sys = FakeSystem::realistic_uefi_fixture();
    let sys: &dyn SystemBoundary = if dry_run { &fake_sys } else { &linux_sys };

    let mut session = DaemonSession::new(sys);
    match subcommand.as_deref().unwrap_or("serve") {
        "probe" => match session.probe_payload() {
            Ok(payload) => match serde_json::to_string_pretty(&payload) {
                Ok(json) => {
                    let mut out = io::stdout().lock();
                    if writeln!(out, "{json}").is_err() {
                        return ExitCode::FAILURE;
                    }
                    ExitCode::SUCCESS
                }
                Err(err) => {
                    let _ = writeln!(io::stderr().lock(), "serialization failed: {err}");
                    ExitCode::FAILURE
                }
            },
            Err(err) => {
                let _ = writeln!(io::stderr().lock(), "probe failed: {err}");
                ExitCode::FAILURE
            }
        },
        "serve" => {
            let stdin = io::stdin();
            let stdout = io::stdout();
            if let Err(err) = session.serve_streams(stdin.lock(), stdout.lock()) {
                let _ = writeln!(io::stderr().lock(), "daemon I/O error: {err}");
                return ExitCode::FAILURE;
            }
            ExitCode::SUCCESS
        }
        unknown => {
            let _ = writeln!(io::stderr().lock(), "unknown subcommand: {unknown}");
            let _ = write_usage(&mut io::stderr().lock());
            ExitCode::from(2)
        }
    }
}

fn write_usage<W: Write>(w: &mut W) -> io::Result<()> {
    writeln!(
        w,
        "raye-installer-daemon [--dry-run] <probe|serve>\n\
         \n\
         Subcommands:\n\
           probe   Run read-only preflight and disk probe, emitting JSON.\n\
           serve   Run newline-delimited JSON IPC loop on stdin/stdout (default).\n\
         \n\
         Options:\n\
           --dry-run   Use deterministic in-memory FakeSystem (no root or disk writes)."
    )
}
