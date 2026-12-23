---
name: ego-lite-capture
description: 'Use ego-lite (ego-browser) for human-assisted SSO/2FA authentication
  handoff and exploratory ARIA/HAR capture into an encrypted CaptureBundle. Use when
  exploring a live web app or capturing authenticated browser flows before test generation.

  '
allowed-tools: ego-browser, read_file, write_file(artifacts/*)
license: Apache-2.0
compatibility: Requires ego-browser / allowlisted HTTP target
metadata:
  version: 1.0.0
  stage: stage-2-explore
  hitl-checkpoint: tdm_capture
execution: fork
model_tier: fast
max_turns: 10
output_schema: QAWorkerReport
can_handoff_to:
- playwright-test-generator
---
---

# ego-lite Auth & Capture

## Workflow
1. Validate the target URL against the safety allowlist before launching `ego-lite`.
2. If SSO/2FA is required, pause for user sign-in in `ego-lite` and capture `storageState`.
3. Encrypt `storageState` at rest with AES-256-GCM (`storage_state.enc`); decrypt only in memory.
4. Strip hidden DOM nodes and scrub secrets/PII from the HAR before passing `CaptureBundle` to `TestGenerator`.
