"""Stage 3: Grounded Test Generator (Playwright TS + pytest API) with anti-weakening validation."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from packages.agents.skill_loader import load_skill
from packages.core.contracts import (
    GenerationGap,
    HumanSteeringEvent,
    ManualTestCase,
    ManualTestStep,
    RiskTestPlan,
    SiteExplorationReport,
    TestProposal,
)

_VALIDATOR_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "skills"
    / "playwright-test-generator"
    / "scripts"
    / "validate_anti_weakening.py"
)


def _validate_code(code: str) -> list[str]:
    spec = importlib.util.spec_from_file_location("validate_anti_weakening", _VALIDATOR_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.validate_test_code(code)


def _build_pytest_for_ac(ac_id: str, title: str) -> tuple[str, str] | None:
    lower = title.lower()
    if "save20" in lower:
        code = (
            "def test_save20_discount(client, alice_headers):\n"
            "    client.post('/_admin/reset')\n"
            "    add = client.post('/api/cart/items', json={'sku': 'sku-1', 'quantity': 1}, headers=alice_headers)\n"
            "    assert add.status_code == 200 and add.json()['subtotal_cents'] == 5000, f'Add item failed: {add.text}'\n"
            "    res = client.post('/api/cart/coupon', json={'code': 'SAVE20'}, headers=alice_headers)\n"
            "    assert res.status_code == 200, f'SAVE20 apply failed: {res.status_code}'\n"
            "    assert res.json()['discount_cents'] == 1000 and res.json()['total_cents'] == 4000, f'Expected 4000 cents, got {res.json()}'\n"
            "    order = client.post('/api/checkout', headers=alice_headers)\n"
            "    assert order.status_code == 200 and order.json()['total_cents'] == 4000, f'Checkout total_cents mismatch: {order.json()}'\n"
            "    persisted = client.get('/api/orders', headers=alice_headers).json()\n"
            "    assert any(o['id'] == order.json()['id'] and o['total_cents'] == 4000 for o in persisted), 'Persisted order total mismatch'\n"
        )
        return "positive", code
    if "expired50" in lower or "expired" in lower:
        code = (
            "def test_expired_coupon_rejected(client, alice_headers):\n"
            "    client.post('/_admin/reset')\n"
            "    client.post('/api/cart/items', json={'sku': 'sku-1', 'quantity': 1}, headers=alice_headers)\n"
            "    res = client.post('/api/cart/coupon', json={'code': 'EXPIRED50'}, headers=alice_headers)\n"
            "    assert res.status_code == 422, f'Expired coupon EXPIRED50 returned {res.status_code} instead of 422'\n"
            "    assert 'expired' in res.json().get('detail', '').lower(), f'Missing error detail: {res.json()}'\n"
        )
        return "negative", code
    if "twice" in lower:
        code = (
            "def test_double_coupon_rejected(client, alice_headers):\n"
            "    client.post('/_admin/reset')\n"
            "    client.post('/api/cart/items', json={'sku': 'sku-1', 'quantity': 1}, headers=alice_headers)\n"
            "    assert client.post('/api/cart/coupon', json={'code': 'SAVE20'}, headers=alice_headers).status_code == 200, 'First coupon failed'\n"
            "    res = client.post('/api/cart/coupon', json={'code': 'SAVE20'}, headers=alice_headers)\n"
            "    assert res.status_code == 409, f'Double coupon returned {res.status_code} instead of 409'\n"
            "    assert 'already applied' in res.json().get('detail', '').lower(), f'Missing conflict detail: {res.json()}'\n"
        )
        return "boundary", code
    if "only view their own orders" in lower or "orders" in lower:
        code = (
            "def test_orders_tenant_isolated(client, alice_headers):\n"
            "    client.post('/_admin/reset')\n"
            "    res = client.get('/api/orders', headers=alice_headers)\n"
            "    assert res.status_code == 200, f'GET /api/orders failed: {res.status_code}'\n"
            "    assert all(o['owner'] == 'alice@example.com' for o in res.json()), 'IDOR leak: other users orders exposed'\n"
            "    assert client.get('/api/orders').status_code == 401, 'Unauthenticated GET /api/orders should return 401'\n"
        )
        return "negative", code
    return None


class GenerationPayloadError(ValueError):
    """Raised when a risk plan has a criterion that cannot be generated from."""


SQL_GAP_REASON = "No script generated: no database source configured."
API_GAP_REASON = "No script generated: no grounded template matches this criterion."


def _validate_plan_items(plan: RiskTestPlan) -> None:
    for idx, item in enumerate(plan.items, start=1):
        if not item.ac_id.strip() or not item.title.strip():
            raise GenerationPayloadError(f"Invalid generation payload: criterion {idx} needs an ac_id and a title.")


def generation_status(plan: RiskTestPlan) -> str:
    """Empty criteria cannot be generated from, so the story needs PO clarification."""
    return "completed" if plan.items else "needs_po_clarification"


def _gap_priority(risk_tier: str) -> str:
    return risk_tier if risk_tier in ("P0", "P1", "P2") else "P2"


def generate_generation_gaps(plan: RiskTestPlan) -> list[GenerationGap]:
    """Explicit gaps for criteria that produce no script. Gaps never count as coverage."""
    _validate_plan_items(plan)
    gaps: list[GenerationGap] = []
    for item in plan.items:
        priority = _gap_priority(item.risk_tier)
        if _build_pytest_for_ac(item.ac_id, item.title) is None:
            gaps.append(
                GenerationGap(ac_id=item.ac_id, title=item.title, check_type="api", priority=priority, reason=API_GAP_REASON)
            )
        if "sql" in item.recommended_types:
            gaps.append(
                GenerationGap(ac_id=item.ac_id, title=item.title, check_type="sql", priority=priority, reason=SQL_GAP_REASON)
            )
    return gaps

def generate_manual_cases_from_plan(
    plan: RiskTestPlan,
    exploration: SiteExplorationReport | None = None,
) -> list[ManualTestCase]:
    """Generate structured ManualTestCases grounded in SiteExplorationReport UI & API."""
    ui_labels = [
        e.get("id") or e.get("text") or e.get("tag")
        for e in (exploration.ui_elements if exploration else [])
        if e.get("id") or e.get("text")
    ][:6]
    api_paths = [f"{op['method']} {op['path']}" for op in (exploration.api_operations if exploration else [])][:6]

    cases: list[ManualTestCase] = []
    for item in plan.items:
        if _build_pytest_for_ac(item.ac_id, item.title) is None:
            continue  # ungrounded criterion: reported as a generation gap, never as a manual case
        lower = item.title.lower()
        action_detail = f"Exercise flow for: {item.title}"
        if "save20" in lower:
            sample_data = "code=SAVE20, sku=sku-1 ($50)"
            action_detail = "Click #add-kb, enter SAVE20 in #coupon, click #apply-coupon, then #checkout-btn."
        elif "expired" in lower:
            sample_data = "code=EXPIRED50, sku=sku-1"
            action_detail = "Click #add-kb, enter EXPIRED50 in #coupon, click #apply-coupon."
        elif "twice" in lower:
            sample_data = "code=SAVE20 (applied 2x)"
            action_detail = "Apply SAVE20 via #coupon + #apply-coupon twice in the same cart."
        elif "orders" in lower:
            sample_data = "user=alice@example.com vs bob@example.com"
            action_detail = "Call GET /api/orders with alice token and verify only alice orders return."

        steps = [
            ManualTestStep(
                step_number=1,
                action=f"Open {exploration.base_url if exploration else 'target app'}, fill #email / #password, and click #login-btn.",
                expected_result="User session is authenticated (Bearer token issued).",
                test_data="alice@example.com / password123",
            ),
            ManualTestStep(
                step_number=2,
                action=action_detail,
                expected_result="UI state and backend API response match acceptance criteria.",
                test_data=sample_data,
            ),
        ]
        cases.append(
            ManualTestCase(
                ac_id=item.ac_id,
                title=f"[Manual] {item.title}",
                preconditions=["User account alice@example.com exists", "Clean cart state"],
                steps=steps,
                istqb_technique=item.istqb_techniques[0] if item.istqb_techniques else "Equivalence Partitioning",
                priority=item.risk_tier if item.risk_tier in ("P0", "P1", "P2") else "P2",  # type: ignore[arg-type]
                grounded_ui_elements=[str(x) for x in ui_labels],
                grounded_api_endpoints=api_paths,
            )
        )
    return cases


def generate_tests_from_plan(
    plan: RiskTestPlan,
    steering: HumanSteeringEvent | None = None,
    exploration: SiteExplorationReport | None = None,
) -> list[TestProposal]:
    """Generate grounded, anti-weakening-validated TestProposals (API only) from RiskTestPlan.

    Criteria without a grounded template produce no proposal; see generate_generation_gaps.
    """
    _validate_plan_items(plan)
    load_skill("playwright-test-generator")
    proposals: list[TestProposal] = []

    for item in plan.items:
        built = _build_pytest_for_ac(item.ac_id, item.title)
        if built is None:
            continue
        technique, code = built
        violations = _validate_code(code)
        if violations:
            raise ValueError(f"Generated code for {item.ac_id} failed anti-weakening gate: {violations}")
        proposals.append(
            TestProposal(
                ac_id=item.ac_id,
                title=item.title,
                test_type="api",
                technique=technique,  # type: ignore[arg-type]
                priority=item.risk_tier if item.risk_tier in ("P0", "P1", "P2") else "P2",  # type: ignore[arg-type]
                tags=["@regression", f"@{item.risk_tier.lower()}"],
                target_file_path=f"generated/test_{item.ac_id.lower().replace('-', '_')}.py",
                code_diff=code,
                data_fixtures_required=["alice_headers"],
            )
        )

    if steering and steering.edge_case_prompts:
        for idx, hint in enumerate(steering.edge_case_prompts, start=1):
            code = (
                "def test_steered_negative_qty(client, alice_headers):\n"
                "    res = client.post('/api/cart/items', json={'sku': 'sku-1', 'quantity': -1}, headers=alice_headers)\n"
                "    assert res.status_code == 422, f'Negative quantity returned {res.status_code} instead of 422'\n"
            )
            assert not _validate_code(code)
            proposals.append(
                TestProposal(
                    ac_id=f"{plan.jira_key}-STEER-{idx}",
                    title=f"Edge case: {hint}",
                    test_type="api",
                    technique="boundary",
                    priority="P1",
                    tags=["@steered", "@boundary"],
                    target_file_path=f"generated/test_steered_{idx}.py",
                    code_diff=code,
                    data_fixtures_required=["alice_headers"],
                )
            )

    return proposals
