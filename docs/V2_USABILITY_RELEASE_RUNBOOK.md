# V2 Usability Remediation — Release Runbook

This runbook covers rollout/rollback for the v2 usability parity changes across:
- Configs reliability/editability
- Campaign sprint/story selection controls
- Traceability story→test linkage visibility
- Test Design pagination/scalability
- Test Data test-case mapping visibility

## 1) Scope & deployment guardrails

- Deploy as a normal web/API release (no schema migration required for this slice).
- Keep parity expectation for both routes:
  - Classic: `/`
  - IA: `/v2`
- Do not release if frontend typecheck or targeted UI checks fail.

## 2) Pre-release checklist

Run in repo root:

```bash
npm --prefix apps/web run typecheck
```

Optional runtime smoke for this slice:
- Open `/v2` and verify:
  - **Configs** Save Changes no longer returns 404.
  - **Campaigns** Create modal supports sprint + story selection.
  - **Traceability** shows Linked Tests + Requirement Coverage Detail.
  - **Test Plan & Design** supports paging beyond first 12 rows.
  - **Test Data** shows Test Case mapping + paging.

Graphify refresh (recommended before/after release for up-to-date DAG navigation):

```bash
.venv/bin/graphify update .
```

## 3) Staged rollout plan

1. **Stage A — Internal verification**
   - Deploy to local/staging environment.
   - Validate `/v2` flows above.
   - Verify classic `/` remains operational for Configs/Campaign/Traceability/Test Data/Test Design.

2. **Stage B — Controlled user rollout**
   - Enable QA/operator usage on `/v2`.
   - Monitor UI/API errors for:
     - `/api/settings/circuit-breakers`
     - `/api/settings/providers`
     - `/api/settings/integrations`
     - `/api/settings/environments`
     - `/api/campaigns`
     - `/api/traceability`
     - `/api/tdm/fixtures`

3. **Stage C — Full rollout**
   - Announce availability of parity improvements.
   - Keep classic route available as fallback path.

## 4) Rollback plan

If regressions are detected:

1. Revert web changes for v2 components:
   - `apps/web/src/components/v2/V2ConfigsView.tsx`
   - `apps/web/src/components/v2/V2CampaignsView.tsx`
   - `apps/web/src/components/v2/V2TraceabilityView.tsx`
   - `apps/web/src/components/v2/V2TestDesignView.tsx`
   - `apps/web/src/components/v2/V2TestDataView.tsx`
   - `apps/web/src/components/types.ts`
   - `apps/web/src/app/v2/page.tsx`
2. Redeploy web.
3. Re-run typecheck and minimal `/v2` smoke.
4. Route users to classic `/` until fix-forward release is ready.

## 5) Post-release monitoring

- Validate no 404s on v2 Configs save path.
- Track campaign creation success rate and story selection correctness.
- Sample traceability rows to confirm linked-test counts and detail rendering.
- Confirm TDM generation behavior does not allow invalid `ALL` generation input.

## 6) Sign-off criteria

Release is complete when:
- Typecheck passes.
- All five usability remediations are verified in `/v2`.
- No classic-route regressions are observed in corresponding workflows.
- Rollback steps are documented and executable.
