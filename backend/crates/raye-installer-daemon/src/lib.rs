//! Headless NDJSON (JSON-line) IPC protocol and session handler for the Raye
//! Linux installer backend.
//!
//! Designed to be spawned directly by a Qt/QML frontend or CLI over stdin/stdout
//! pipes with bounded line reading, structured error codes, and zero panics.

use std::io::{BufRead, Write};

use raye_installer_core::config::{FirmwareMode, InstallSpec};
use raye_installer_core::disk::{plan_disk, DiskFingerprint, DiskInfo, DiskPlan, InstallTargetRequest};
use raye_installer_core::error::{InstallerError, RollbackReport};
use raye_installer_core::preflight::{PreflightReport, MIN_MEMORY_MIB};
use raye_installer_core::state::{CancellationToken, InstallerPhase, ProgressEvent};
use raye_installer_engine::orchestrator::{InstallOrchestrator, InstallReport};
use raye_installer_sys::traits::SystemBoundary;
use serde::{Deserialize, Serialize};

/// Maximum single IPC request line length (1 MiB) to prevent memory exhaustion.
pub const MAX_IPC_LINE_BYTES: usize = 1024 * 1024;

#[derive(Debug, Deserialize)]
pub struct RequestEnvelope {
    #[serde(default)]
    pub id: Option<String>,
    #[serde(flatten)]
    pub request: RpcRequest,
}

#[derive(Debug, Deserialize)]
#[serde(tag = "cmd", rename_all = "kebab-case")]
pub enum RpcRequest {
    Probe,
    Plan {
        firmware: FirmwareMode,
        target: InstallTargetRequest,
        #[serde(default)]
        encrypt_root: bool,
    },
    ValidateSpec {
        spec: Box<InstallSpec>,
    },
    Install {
        spec: Box<InstallSpec>,
    },
    Cancel,
    Status,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DiskSummary {
    pub info: DiskInfo,
    pub fingerprint: DiskFingerprint,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProbePayload {
    pub preflight: PreflightReport,
    pub disks: Vec<DiskSummary>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "status", rename_all = "kebab-case")]
pub enum RpcResponse {
    OkProbe {
        data: ProbePayload,
    },
    OkPlan {
        plan: DiskPlan,
    },
    OkValid {
        plan: DiskPlan,
    },
    OkInstall {
        report: InstallReport,
    },
    OkCancel,
    OkStatus {
        phase: InstallerPhase,
    },
    Error {
        code: String,
        message: String,
        #[serde(skip_serializing_if = "Option::is_none")]
        rollback: Option<RollbackReport>,
    },
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case")]
pub enum RpcMessage {
    Event {
        #[serde(skip_serializing_if = "Option::is_none")]
        id: Option<String>,
        event: ProgressEvent,
    },
    Response {
        #[serde(skip_serializing_if = "Option::is_none")]
        id: Option<String>,
        #[serde(flatten)]
        response: RpcResponse,
    },
}

/// Stateful NDJSON RPC session bound to a [`SystemBoundary`].
#[derive(Debug)]
pub struct DaemonSession<'a> {
    sys: &'a dyn SystemBoundary,
    cancel: CancellationToken,
    last_phase: InstallerPhase,
}

impl<'a> DaemonSession<'a> {
    #[must_use]
    pub fn new(sys: &'a dyn SystemBoundary) -> Self {
        Self {
            sys,
            cancel: CancellationToken::new(),
            last_phase: InstallerPhase::Idle,
        }
    }

    /// Reads newline-delimited JSON requests from `reader` and writes NDJSON
    /// events and responses to `writer` until EOF.
    pub fn serve_streams<R: BufRead, W: Write>(
        &mut self,
        mut reader: R,
        mut writer: W,
    ) -> std::io::Result<()> {
        let mut buf = Vec::with_capacity(4096);
        loop {
            buf.clear();
            let bytes_read = read_line_bounded(&mut reader, &mut buf, MAX_IPC_LINE_BYTES)?;
            if bytes_read == 0 {
                break;
            }
            if bytes_read > MAX_IPC_LINE_BYTES {
                let msg = RpcMessage::Response {
                    id: None,
                    response: RpcResponse::Error {
                        code: "ipc-line-too-large".to_owned(),
                        message: format!("request exceeded {MAX_IPC_LINE_BYTES} bytes limit"),
                        rollback: None,
                    },
                };
                write_json_line(&mut writer, &msg)?;
                continue;
            }

            let line = String::from_utf8_lossy(&buf);
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }

            match serde_json::from_str::<RequestEnvelope>(trimmed) {
                Ok(env) => {
                    self.handle_envelope(env, &mut writer)?;
                }
                Err(err) => {
                    let msg = RpcMessage::Response {
                        id: None,
                        response: RpcResponse::Error {
                            code: "invalid-json".to_owned(),
                            message: err.to_string(),
                            rollback: None,
                        },
                    };
                    write_json_line(&mut writer, &msg)?;
                }
            }
        }
        Ok(())
    }

    /// Handles a single decoded request envelope and streams events/response.
    pub fn handle_envelope<W: Write>(
        &mut self,
        env: RequestEnvelope,
        writer: &mut W,
    ) -> std::io::Result<()> {
        let id = env.id;
        let response = match env.request {
            RpcRequest::Probe => self.handle_probe(),
            RpcRequest::Plan {
                firmware,
                target,
                encrypt_root,
            } => self.handle_plan(firmware, &target, encrypt_root),
            RpcRequest::ValidateSpec { spec } => self.handle_validate(&spec),
            RpcRequest::Install { spec } => {
                let mut orchestrator = InstallOrchestrator::new(self.sys);
                let mut write_err: Option<std::io::Error> = None;
                let res = orchestrator.run(&spec, &self.cancel, |event| {
                    if write_err.is_none() {
                        let ev_msg = RpcMessage::Event {
                            id: id.clone(),
                            event,
                        };
                        if let Err(e) = write_json_line(writer, &ev_msg) {
                            write_err = Some(e);
                        }
                    }
                });
                self.last_phase = orchestrator.phase();
                if let Some(e) = write_err {
                    return Err(e);
                }
                match res {
                    Ok(report) => RpcResponse::OkInstall { report },
                    Err(err) => error_to_response(&err),
                }
            }
            RpcRequest::Cancel => {
                self.cancel.cancel();
                RpcResponse::OkCancel
            }
            RpcRequest::Status => RpcResponse::OkStatus {
                phase: self.last_phase,
            },
        };

        write_json_line(writer, &RpcMessage::Response { id, response })
    }

    pub fn probe_payload(&mut self) -> raye_installer_core::error::Result<ProbePayload> {
        self.last_phase = InstallerPhase::Probing;
        let preflight = self.sys.probe_preflight()?;
        let disks = self
            .sys
            .probe_disks()?
            .into_iter()
            .map(|info| {
                let fingerprint = info.fingerprint();
                DiskSummary { info, fingerprint }
            })
            .collect();
        self.last_phase = InstallerPhase::Idle;
        Ok(ProbePayload { preflight, disks })
    }

    fn handle_probe(&mut self) -> RpcResponse {
        match self.probe_payload() {
            Ok(data) => RpcResponse::OkProbe { data },
            Err(err) => {
                self.last_phase = InstallerPhase::Failed;
                error_to_response(&err)
            }
        }
    }

    fn handle_plan(
        &mut self,
        firmware: FirmwareMode,
        target: &InstallTargetRequest,
        encrypt_root: bool,
    ) -> RpcResponse {
        let preflight = match self.sys.probe_preflight() {
            Ok(p) => p,
            Err(e) => return error_to_response(&e),
        };
        let disks = match self.sys.probe_disks() {
            Ok(d) => d,
            Err(e) => return error_to_response(&e),
        };
        match plan_disk(&disks, &preflight.findings, firmware, target, encrypt_root) {
            Ok(plan) => {
                self.last_phase = InstallerPhase::Planned;
                RpcResponse::OkPlan { plan }
            }
            Err(err) => error_to_response(&err),
        }
    }

    fn handle_validate(&mut self, spec: &InstallSpec) -> RpcResponse {
        if let Err(err) = spec.validate() {
            return error_to_response(&err);
        }
        let preflight = match self.sys.probe_preflight() {
            Ok(p) => p,
            Err(e) => return error_to_response(&e),
        };
        if let Err(err) = preflight.validate_for_install(spec.allow_old_cpu, MIN_MEMORY_MIB) {
            return error_to_response(&err);
        }
        let disks = match self.sys.probe_disks() {
            Ok(d) => d,
            Err(e) => return error_to_response(&e),
        };
        match plan_disk(
            &disks,
            &preflight.findings,
            spec.firmware,
            &spec.target,
            spec.encryption.is_encrypted(),
        ) {
            Ok(plan) => RpcResponse::OkValid { plan },
            Err(err) => error_to_response(&err),
        }
    }
}

fn error_to_response(err: &InstallerError) -> RpcResponse {
    let (code, rollback) = match err {
        InstallerError::Validation { .. } => ("validation-error".to_owned(), None),
        InstallerError::Refused { code, .. } => (format!("refused-{code:?}").to_lowercase(), None),
        InstallerError::InvalidTransition { .. } => ("invalid-transition".to_owned(), None),
        InstallerError::PreflightBlocked { .. } => ("preflight-blocked".to_owned(), None),
        InstallerError::SystemCommand { .. } => ("system-command-failed".to_owned(), None),
        InstallerError::Io { .. } => ("io-error".to_owned(), None),
        InstallerError::Parse { .. } => ("parse-error".to_owned(), None),
        InstallerError::VerificationFailed { .. } => ("verification-failed".to_owned(), None),
        InstallerError::Entropy { .. } => ("entropy-failed".to_owned(), None),
        InstallerError::Cancelled { rollback, .. } => {
            ("cancelled".to_owned(), Some(rollback.clone()))
        }
        InstallerError::StepFailed { rollback, .. } => {
            ("step-failed".to_owned(), Some(rollback.clone()))
        }
    };
    RpcResponse::Error {
        code,
        message: err.to_string(),
        rollback,
    }
}

fn read_line_bounded<R: BufRead>(
    reader: &mut R,
    out: &mut Vec<u8>,
    max_bytes: usize,
) -> std::io::Result<usize> {
    let mut total: usize = 0;
    loop {
        let available = reader.fill_buf()?;
        if available.is_empty() {
            return Ok(total);
        }
        let newline_pos = available.iter().position(|&b| b == b'\n');
        let consume = match newline_pos {
            Some(pos) => pos.saturating_add(1),
            None => available.len(),
        };
        if out.len() <= max_bytes {
            let remaining_cap = max_bytes.saturating_add(1).saturating_sub(out.len());
            let copy_len = consume.min(remaining_cap);
            if let Some(chunk) = available.get(..copy_len) {
                out.extend_from_slice(chunk);
            }
        }
        reader.consume(consume);
        total = total.saturating_add(consume);
        if newline_pos.is_some() {
            return Ok(total);
        }
    }
}

fn write_json_line<W: Write, T: Serialize>(writer: &mut W, value: &T) -> std::io::Result<()> {
    let line = serde_json::to_string(value)
        .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e.to_string()))?;
    writer.write_all(line.as_bytes())?;
    writer.write_all(b"\n")?;
    writer.flush()
}

#[cfg(test)]
mod tests {
    use std::io::Cursor;

    use raye_installer_sys::fake::FakeSystem;

    use super::*;

    #[test]
    fn ndjson_session_probes_plans_installs_and_handles_bad_json_without_panicking(
    ) -> std::result::Result<(), Box<dyn std::error::Error>> {
        let sys = FakeSystem::realistic_uefi_fixture();
        let mut session = DaemonSession::new(&sys);

        // 1) Probe + malformed JSON
        let input = "{\"id\":\"1\",\"cmd\":\"probe\"}\n{not valid json}\n";
        let mut out = Vec::new();
        session.serve_streams(Cursor::new(input), &mut out)?;

        let text = String::from_utf8_lossy(&out);
        let lines: Vec<&str> = text.lines().collect();
        assert_eq!(lines.len(), 2);

        let first = serde_json::from_str::<RpcMessage>(lines.first().copied().unwrap_or(""))?;
        let RpcMessage::Response {
            id: Some(ref req_id),
            response: RpcResponse::OkProbe { ref data },
        } = first
        else {
            return Err("expected OkProbe response".into());
        };
        assert_eq!(req_id, "1");
        let disk = data
            .disks
            .iter()
            .find(|d| !d.info.is_live_media)
            .ok_or("expected non-live disk")?;

        let second = serde_json::from_str::<RpcMessage>(lines.get(1).copied().unwrap_or(""))?;
        assert!(matches!(
            second,
            RpcMessage::Response {
                response: RpcResponse::Error { ref code, .. },
                ..
            } if code == "invalid-json"
        ));

        // 2) Full encrypted install over NDJSON stream!
        let install_req = serde_json::json!({
            "id": "install-42",
            "cmd": "install",
            "spec": {
                "firmware": "uefi",
                "target": {
                    "disk": disk.info.path,
                    "expected_fingerprint": disk.fingerprint,
                    "mode": { "mode": "erase" }
                },
                "hostname": "raye-pc",
                "locale": "en_US.UTF-8",
                "timezone": "UTC",
                "keyboard": { "layout": "us", "variant": null },
                "user": {
                    "username": "alice",
                    "full_name": "Alice Raye",
                    "password": "top-secret-password",
                    "autologin": true
                },
                "encryption": {
                    "mode": "luks2",
                    "passphrase": "luks-super-passphrase",
                    "bind_tpm2": true
                },
                "desktop": "plasma"
            }
        });
        let install_line = format!("{install_req}\n");
        let mut install_out = Vec::new();
        session.serve_streams(Cursor::new(install_line), &mut install_out)?;

        let out_str = String::from_utf8_lossy(&install_out);
        // Secrets must NEVER appear anywhere in IPC output!
        assert!(!out_str.contains("top-secret-password"));
        assert!(!out_str.contains("luks-super-passphrase"));

        let msgs: Vec<RpcMessage> = out_str
            .lines()
            .filter_map(|l| serde_json::from_str(l).ok())
            .collect();
        assert!(msgs.len() >= 13); // 12 stage events + completion event + final response
        assert!(matches!(
            msgs.last(),
            Some(RpcMessage::Response {
                id: Some(ref id),
                response: RpcResponse::OkInstall { ref report }
            }) if id == "install-42" && report.recovery_key_written && report.tpm2_bound
        ));
        Ok(())
    }
}
