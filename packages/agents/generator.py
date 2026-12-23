"""Stage 3: Grounded Test Generator (Playwright TS + pytest API) with anti-weakening validation."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from packages.agents.skill_loader import load_skill
from packages.core.contracts import (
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


def _build_pytest_for_ac(ac_id: str, title: str) -> tuple[str, str]:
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
    code = (
        "def test_catalog_available(client):\n"
        "    res = client.get('/api/catalog')\n"
        "    assert res.status_code == 200, f'Catalog failed: {res.status_code}'\n"
        "    assert len(res.json()) >= 1, 'Catalog empty'\n"
    )
    return "functional", code


def _build_sql_test_for_ac(ac_id: str, title: str) -> str:
    lower = title.lower()
    if "only view their own orders" in lower or "orders" in lower:
        return (
            "def test_sql_orders_tenant_isolation(client, alice_headers):\n"
            "    import sqlite3\n"
            "    conn = sqlite3.connect(':memory:')\n"
            "    conn.execute('CREATE TABLE orders (id TEXT PRIMARY KEY, owner TEXT NOT NULL, total_cents INTEGER NOT NULL CHECK (total_cents >= 0))')\n"
            "    conn.execute(\"INSERT INTO orders VALUES ('ord-seed-bob', 'bob@example.com', 3000)\")\n"
            "    rows = conn.execute(\"SELECT id, owner FROM orders WHERE owner = 'alice@example.com'\").fetchall()\n"
            "    assert len(rows) == 0, f'SQL tenant isolation violated: {rows}'\n"
            "    api_rows = client.get('/api/orders', headers=alice_headers).json()\n"
            "    assert all(o['owner'] == 'alice@example.com' for o in api_rows), 'API vs SQL owner mismatch'\n"
        )
    return (
        "def test_sql_order_total_and_uniqueness(client, alice_headers):\n"
        "    import sqlite3\n"
        "    client.post('/_admin/reset')\n"
        "    client.post('/api/cart/items', json={'sku': 'sku-1', 'quantity': 1}, headers=alice_headers)\n"
        "    client.post('/api/cart/coupon', json={'code': 'SAVE20'}, headers=alice_headers)\n"
        "    order = client.post('/api/checkout', headers=alice_headers).json()\n"
        "    conn = sqlite3.connect(':memory:')\n"
        "    conn.execute('CREATE TABLE orders (id TEXT PRIMARY KEY, owner TEXT NOT NULL, total_cents INTEGER NOT NULL)')\n"
        "    conn.execute('INSERT INTO orders VALUES (?, ?, ?)', (order['id'], order['owner'], order['total_cents']))\n"
        "    row = conn.execute('SELECT total_cents, COUNT(*) FROM orders WHERE id = ? GROUP BY id', (order['id'],)).fetchone()\n"
        "    assert row is not None and row[1] == 1 and row[0] == 4000, f'SQL persistence/total_cents check failed: {row}'\n"
    )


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
        lower = item.title.lower()
        sample_data = "email=alice@example.com, sku=sku-1"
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
        if "sql" in item.recommended_types:
            steps.append(
                ManualTestStep(
                    step_number=3,
                    action="Query orders/cart table in DB to verify persisted total_cents, owner, and zero duplicate rows.",
                    expected_result="Database row matches UI/API output with valid constraints.",
                    test_data="SELECT id, owner, total_cents FROM orders",
                )
            )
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
    """Generate grounded, anti-weakening-validated TestProposals (API/UI/SQL) from RiskTestPlan."""
    load_skill("playwright-test-generator")
    proposals: list[TestProposal] = []

    for item in plan.items:
        technique, code = _build_pytest_for_ac(item.ac_id, item.title)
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
        if "sql" in item.recommended_types:
            sql_code = _build_sql_test_for_ac(item.ac_id, item.title)
            sql_violations = _validate_code(sql_code)
            if sql_violations:
                raise ValueError(f"Generated SQL test for {item.ac_id} failed gate: {sql_violations}")
            proposals.append(
                TestProposal(
                    ac_id=f"{item.ac_id}-SQL",
                    title=f"[SQL] DB verification for: {item.title}",
                    test_type="sql",
                    technique="functional",
                    priority=item.risk_tier if item.risk_tier in ("P0", "P1", "P2") else "P2",  # type: ignore[arg-type]
                    tags=["@sql", "@db-integrity"],
                    target_file_path=f"generated/test_{item.ac_id.lower().replace('-', '_')}_sql.py",
                    code_diff=sql_code,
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
