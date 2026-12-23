# ShopLite Sandbox Target (`sandbox-target/`)

A local FastAPI + accessible HTML/JS checkout app with **5 toggleable mutation bugs** (`/_admin/bugs`):
- `BUG_EXPIRED_COUPON` — Accepts `EXPIRED50` instead of returning `422`
- `BUG_DOUBLE_COUPON` — Allows applying `SAVE20` twice instead of returning `409`
- `BUG_NEGATIVE_QTY` — Accepts `quantity <= 0` instead of returning `422`
- `BUG_AUTH_BYPASS_ORDERS` — Exposes all users' orders on `GET /api/orders` (IDOR)
- `BUG_TOTAL_ROUNDING` — Charges pre-discount subtotal at checkout

## Run Locally
```bash
.venv/bin/uvicorn app:app --app-dir sandbox-target --port 8100
```
