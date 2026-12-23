"""In-memory / local mock adapters for Jira, Confluence, and TestRail/Xray with idempotency."""
from __future__ import annotations

from packages.core.contracts import DefectDraft, RiskTestPlan, TestProposal

SEEDED_ISSUES: dict[str, dict] = {
    "SHOP-100": {
        "key": "SHOP-100",
        "project": "SHOP",
        "status": "Done",
        "summary": "Customer authentication and cart item addition",
        "description": "Users can sign in via /api/auth/login and add positive-quantity SKUs to their cart.",
        "acceptance_criteria": [
            "Valid credentials return bearer access_token.",
            "Quantity <= 0 returns HTTP 422.",
        ],
        "comments": [],
    },
    "SHOP-101": {
        "key": "SHOP-101",
        "project": "SHOP",
        "status": "Ready for QA",
        "summary": "Promo code discount & checkout calculation",
        "description": "Authenticated customers can apply promo code SAVE20 (20% off) before checkout.",
        "acceptance_criteria": [
            "Valid coupon SAVE20 reduces total_cents by 20%.",
            "Expired coupon EXPIRED50 is rejected with HTTP 422.",
            "Applying the same coupon twice returns HTTP 409.",
            "Users can only view their own orders on GET /api/orders.",
        ],
        "comments": [],
    },
    "SHOP-102": {
        "key": "SHOP-102",
        "project": "SHOP",
        "status": "To Do",
        "summary": "Improve checkout experience and handle edge cases",
        "description": "Make checkout faster and handle various promo errors nicely.",
        "acceptance_criteria": [],
        "comments": [],
    },
    "SHOP-103": {
        "key": "SHOP-103",
        "project": "SHOP",
        "status": "To Do",
        "summary": "Customer order history CSV export",
        "description": "Authenticated customers can export their completed orders as CSV.",
        "acceptance_criteria": [
            "GET /api/orders/export returns text/csv with header row and only the caller's orders.",
        ],
        "comments": [],
    },
    "EH-100": {
        "key": "EH-100",
        "project": "EH",
        "status": "Done",
        "summary": "EventHub user registration and login",
        "description": "Users register via POST /api/auth/register and sign in via POST /api/auth/login.",
        "acceptance_criteria": [
            "Valid login returns JWT bearer token.",
            "GET /api/auth/me without token returns HTTP 401.",
        ],
        "comments": [],
    },
    "EH-101": {
        "key": "EH-101",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "EventHub event discovery, ticket booking & access control",
        "description": "Authenticated users browse events on GET /api/events and create bookings on POST /api/bookings.",
        "acceptance_criteria": [
            "Unauthenticated GET /api/events returns HTTP 401.",
            "Authenticated POST /api/bookings with valid eventId and quantity >= 1 returns HTTP 201.",
            "Booking quantity <= 0 or exceeding available seats returns HTTP 400 or 422.",
            "Users can only view or cancel their own bookings on GET/DELETE /api/bookings/:id.",
            "GET /api/events response includes id, title, startsAt, venue, and availableSeats for each event.",
            "POST /api/bookings decrements availableSeats atomically and never produces negative seat counts.",
            "DELETE /api/bookings/:id restores seats and returns HTTP 204 for owner, HTTP 403 for non-owner.",
            "Duplicate booking requests with same user and event inside 5 seconds return HTTP 409 idempotency conflict.",
        ],
        "comments": [],
    },
    "EH-102": {
        "key": "EH-102",
        "project": "EH",
        "status": "To Do",
        "summary": "Enhance EventHub booking UX",
        "description": "Make event booking smoother and show nicer error messages.",
        "acceptance_criteria": [],
        "comments": [],
    },
    "EH-103": {
        "key": "EH-103",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "EventHub booking cancellation and seat restoration integrity",
        "description": "Users can cancel an active booking and EventHub must restore seat inventory without over-allocation.",
        "acceptance_criteria": [
            "DELETE /api/bookings/:id by the booking owner returns HTTP 204 and marks booking status as cancelled.",
            "DELETE /api/bookings/:id by a different authenticated user returns HTTP 403 without changing booking state.",
            "After successful cancellation, GET /api/events shows availableSeats increased by the cancelled quantity.",
            "Cancelling the same booking twice returns HTTP 409 with deterministic error code BOOKING_ALREADY_CANCELLED.",
            "Cancellation audit entry captures bookingId, actorUserId, quantity, and timestamp.",
        ],
        "comments": [],
    },
    "EH-104": {
        "key": "EH-104",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "EventHub organizer authorization and event lifecycle controls",
        "description": "Only organizer/admin roles can create or update events; attendees are read-only for event catalog.",
        "acceptance_criteria": [
            "POST /api/events with attendee token returns HTTP 403 and does not create an event row.",
            "POST /api/events with organizer token returns HTTP 201 and persists title, startsAt, venue, and seatCount.",
            "PATCH /api/events/:id with organizer token allows title/startsAt/venue changes and returns HTTP 200.",
            "PATCH /api/events/:id rejects seatCount lower than current sold seats with HTTP 409.",
            "GET /api/events remains accessible to authenticated attendees and reflects latest organizer updates.",
        ],
        "comments": [],
    },
    "EH-105": {
        "key": "EH-105",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "EventHub event search, filtering, and pagination correctness",
        "description": "Users can query events by text, city, date range, and tags with stable sorting and pagination.",
        "acceptance_criteria": [
            "GET /api/events?q=music filters title or description case-insensitively and returns HTTP 200.",
            "GET /api/events?city=blr&from=2026-01-01&to=2026-01-31 returns only events in range inclusive.",
            "GET /api/events?page=2&pageSize=10 returns exactly 10 items when enough data exists and includes totalCount.",
            "Invalid pagination values (page<1 or pageSize>100) return HTTP 422 with field-level validation errors.",
            "Repeated identical filter requests return deterministic event ordering by startsAt ascending then id.",
        ],
        "comments": [],
    },
    "EH-106": {
        "key": "EH-106",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "RBAC: only admin can create events",
        "description": "As an admin, I can add a new event from the Admin Events page so event catalog changes are controlled by role-based access.",
        "acceptance_criteria": [
            "POST /api/events with valid admin token returns HTTP 201 and response includes id, title, category, eventDate, totalSeats, availableSeats.",
            "POST /api/events with non-admin authenticated token returns HTTP 403 with machine-readable reason code FORBIDDEN_ROLE.",
            "POST /api/events without bearer token returns HTTP 401 and does not create an event row.",
            "On successful creation, availableSeats equals totalSeats and both are positive integers.",
            "Event creation validates: future eventDate, non-empty title/category/venue/city, price >= 0, totalSeats >= 1; invalid input returns HTTP 400 with field-level errors.",
        ],
        "comments": [],
    },
    "EH-107": {
        "key": "EH-107",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "RBAC: admin can update and delete events",
        "description": "As an admin, I can edit or delete events while non-admin users remain read-only for admin event-management actions.",
        "acceptance_criteria": [
            "PUT /api/events/:id with admin token and valid payload returns HTTP 200 and persists updated title/category/venue/city/date/price.",
            "DELETE /api/events/:id with admin token returns HTTP 200 and removes the event from subsequent GET /api/events responses.",
            "PUT /api/events/:id and DELETE /api/events/:id with non-admin token return HTTP 403 with no data mutation.",
            "DELETE /api/events/:id for non-existent id returns HTTP 404 with deterministic not-found message.",
            "Deleting an event cascades to its dependent bookings and no orphan booking rows remain.",
        ],
        "comments": [],
    },
    "EH-108": {
        "key": "EH-108",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "Admin can expire events instead of hard delete",
        "description": "As an admin, I can mark an event expired to remove it from active discovery while preserving historical reporting and booking auditability.",
        "acceptance_criteria": [
            "PATCH /api/events/:id/expire with admin token returns HTTP 200 and sets lifecycle state to expired with expiredAt timestamp.",
            "Expired events are excluded from default GET /api/events results but included when includeExpired=true is provided.",
            "Booking create API rejects expired events with HTTP 409 and reason EVENT_EXPIRED.",
            "Attempting to expire an already expired event returns HTTP 409 idempotency conflict and does not change timestamps.",
            "Non-admin callers to expire endpoint receive HTTP 403 and event lifecycle remains unchanged.",
        ],
        "comments": [],
    },
    "EH-109": {
        "key": "EH-109",
        "project": "EH",
        "status": "Ready for QA",
        "summary": "Admin event ownership and static-event guardrails",
        "description": "As an admin, I can manage dynamic events but cannot mutate protected static/featured events, and every destructive action is auditable.",
        "acceptance_criteria": [
            "Admin update/delete attempts on static featured events return HTTP 403 with reason STATIC_EVENT_IMMUTABLE.",
            "Admin can only mutate events they own when ownership enforcement is enabled; cross-owner mutations return HTTP 403.",
            "When an admin has created 6 dynamic events, creating a 7th auto-prunes the oldest dynamic event (FIFO) and returns HTTP 201 for the new event.",
            "Every successful update/delete/expire action writes an audit entry containing actorUserId, eventId, action, previous state hash, and timestamp.",
            "Audit entries are queryable by eventId and newest-first ordering is guaranteed.",
        ],
        "comments": [],
    },
}


SEEDED_SPRINTS: list[dict] = [
    {"id": "sprint-24", "name": "Sprint 24", "state": "active", "goal": "Checkout & EventHub core booking"},
    {"id": "sprint-25", "name": "Sprint 25", "state": "future", "goal": "Cancellation & Organizer lifecycle"},
]

_SEEDED_SPRINT_META: dict[str, dict[str, str | None]] = {
    "SHOP-100": {"sprint_id": "sprint-24", "sprint_name": "Sprint 24", "sprint_state": "active", "assignee": "Alice Chen"},
    "SHOP-101": {"sprint_id": "sprint-24", "sprint_name": "Sprint 24", "sprint_state": "active", "assignee": "Bob Patel"},
    "SHOP-102": {"sprint_id": "sprint-24", "sprint_name": "Sprint 24", "sprint_state": "active", "assignee": "Unassigned"},
    "SHOP-103": {"sprint_id": None, "sprint_name": "Backlog", "sprint_state": "backlog", "assignee": "Unassigned"},
    "EH-100": {"sprint_id": "sprint-24", "sprint_name": "Sprint 24", "sprint_state": "active", "assignee": "Alice Chen"},
    "EH-101": {"sprint_id": "sprint-24", "sprint_name": "Sprint 24", "sprint_state": "active", "assignee": "Bob Patel"},
    "EH-102": {"sprint_id": "sprint-24", "sprint_name": "Sprint 24", "sprint_state": "active", "assignee": "Unassigned"},
    "EH-103": {"sprint_id": "sprint-25", "sprint_name": "Sprint 25", "sprint_state": "future", "assignee": "Bob Patel"},
    "EH-104": {"sprint_id": "sprint-25", "sprint_name": "Sprint 25", "sprint_state": "future", "assignee": "Alice Chen"},
    "EH-105": {"sprint_id": "sprint-25", "sprint_name": "Sprint 25", "sprint_state": "future", "assignee": "Bob Patel"},
    "EH-106": {"sprint_id": "sprint-25", "sprint_name": "Sprint 25", "sprint_state": "future", "assignee": "Unassigned"},
    "EH-107": {"sprint_id": "sprint-25", "sprint_name": "Sprint 25", "sprint_state": "future", "assignee": "Alice Chen"},
    "EH-108": {"sprint_id": "sprint-25", "sprint_name": "Sprint 25", "sprint_state": "future", "assignee": "Bob Patel"},
    "EH-109": {"sprint_id": "sprint-25", "sprint_name": "Sprint 25", "sprint_state": "future", "assignee": "Unassigned"},
}


class MockJiraAdapter:
    def __init__(self) -> None:
        self.issues: dict[str, dict] = {}
        for k, v in SEEDED_ISSUES.items():
            meta = _SEEDED_SPRINT_META.get(
                k,
                {"sprint_id": None, "sprint_name": "Backlog", "sprint_state": "backlog", "assignee": "Unassigned"},
            )
            self.issues[k] = {**v, **meta, "comments": list(v["comments"])}
        self._idempotency_map: dict[str, str] = {}
        self.defects: dict[str, dict] = {}

    async def list_sprints(self) -> list[dict]:
        return [dict(s) for s in SEEDED_SPRINTS]

    async def get_issue(self, key: str) -> dict:
        if key not in self.issues:
            raise KeyError(f"Mock Jira issue not found: {key}")
        return self.issues[key]

    async def list_issues(self, project_key: str | None = None) -> list[dict]:
        if project_key:
            return [i for i in self.issues.values() if i["project"] == project_key]
        return list(self.issues.values())

    async def list_delivered_issues(self, project_key: str) -> list[dict]:
        return [
            issue
            for issue in self.issues.values()
            if issue["project"] == project_key and issue["status"].lower() == "done"
        ]

    async def post_comment(self, key: str, body: str, idempotency_key: str) -> str:
        if idempotency_key in self._idempotency_map:
            return self._idempotency_map[idempotency_key]
        issue = await self.get_issue(key)
        comment_id = f"cmt-{len(issue['comments']) + 1}"
        issue["comments"].append({"id": comment_id, "body": body})
        self._idempotency_map[idempotency_key] = comment_id
        return comment_id

    async def create_defect(self, draft: DefectDraft) -> str:
        if draft.idempotency_key in self._idempotency_map:
            return self._idempotency_map[draft.idempotency_key]
        bug_key = f"SHOP-BUG-{len(self.defects) + 1}"
        self.defects[bug_key] = draft.model_dump()
        self._idempotency_map[draft.idempotency_key] = bug_key
        return bug_key


class MockConfluenceAdapter:
    def __init__(self) -> None:
        self.pages: dict[str, dict] = {
            "CONF-1": {
                "id": "CONF-1",
                "title": "ShopLite Checkout & Promo Rules",
                "body": "Coupons are single-use per cart. Expired coupons must return 422. Orders are strictly tenant-scoped.",
                "version": 1,
            }
        }

    async def get_page(self, page_id: str) -> dict:
        if page_id not in self.pages:
            raise KeyError(f"Mock Confluence page not found: {page_id}")
        return self.pages[page_id]


class MockTestManagementAdapter:
    def __init__(self) -> None:
        self.cases: dict[str, dict] = {}
        self.plans: dict[str, dict] = {}
        self.runs: dict[str, list[dict]] = {}
        self._idempotency_map: dict[str, str] = {}

    async def list_cases(self, project_key: str) -> list[dict]:
        return list(self.cases.values())

    async def upsert_case(self, proposal: TestProposal, idempotency_key: str) -> str:
        if idempotency_key in self._idempotency_map:
            return self._idempotency_map[idempotency_key]
        case_id = f"TC-{len(self.cases) + 1}"
        self.cases[case_id] = proposal.model_dump()
        self._idempotency_map[idempotency_key] = case_id
        return case_id

    async def upsert_test_plan(self, plan: RiskTestPlan, idempotency_key: str) -> str:
        if idempotency_key in self._idempotency_map:
            return self._idempotency_map[idempotency_key]
        ext_id = f"PLAN-{len(self.plans) + 1}"
        self.plans[ext_id] = plan.model_dump()
        self._idempotency_map[idempotency_key] = ext_id
        return ext_id

    async def sync_execution_run(self, external_plan_id: str, results: list[dict]) -> str:
        run_id = f"RUN-{len(self.runs) + 1}"
        self.runs[run_id] = results
        return run_id
