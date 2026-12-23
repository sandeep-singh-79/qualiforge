"""Local Sandbox Target App (ShopLite) with toggleable mutation bugs for QA evals."""
from __future__ import annotations

import os
from typing import Optional
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

app = FastAPI(title="ShopLite Sandbox Target", version="0.1.0")

# Toggleable mutation bugs (all False on clean baseline)
BUG_FLAGS: dict[str, bool] = {
    "BUG_EXPIRED_COUPON": os.getenv("BUG_EXPIRED_COUPON", "false").lower() == "true",
    "BUG_DOUBLE_COUPON": os.getenv("BUG_DOUBLE_COUPON", "false").lower() == "true",
    "BUG_NEGATIVE_QTY": os.getenv("BUG_NEGATIVE_QTY", "false").lower() == "true",
    "BUG_AUTH_BYPASS_ORDERS": os.getenv("BUG_AUTH_BYPASS_ORDERS", "false").lower() == "true",
    "BUG_TOTAL_ROUNDING": os.getenv("BUG_TOTAL_ROUNDING", "false").lower() == "true",
}

USERS = {
    "alice@example.com": {"password": "password123", "token": "tok-alice", "role": "customer"},
    "bob@example.com": {"password": "password123", "token": "tok-bob", "role": "customer"},
}

CATALOG = {
    "sku-1": {"id": "sku-1", "name": "Wireless Keyboard", "price_cents": 5000},
    "sku-2": {"id": "sku-2", "name": "USB-C Hub", "price_cents": 3000},
}

COUPONS = {
    "SAVE20": {"discount_pct": 20, "expired": False},
    "EXPIRED50": {"discount_pct": 50, "expired": True},
}

CARTS: dict[str, dict] = {}
ORDERS: list[dict] = []


def _reset_state() -> None:
    CARTS.clear()
    ORDERS.clear()
    ORDERS.append({"id": "ord-seed-bob", "owner": "bob@example.com", "total_cents": 3000, "status": "paid"})


_reset_state()


def _get_user_email(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    for email, info in USERS.items():
        if info["token"] == token:
            return email
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


class LoginRequest(BaseModel):
    email: str
    password: str


class CartItemRequest(BaseModel):
    sku: str
    quantity: int = 1


class CouponRequest(BaseModel):
    code: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "bugs_active": [k for k, v in BUG_FLAGS.items() if v]}


@app.post("/_admin/reset")
def admin_reset() -> dict:
    _reset_state()
    return {"reset": True}


@app.post("/_admin/bugs")
def set_bugs(flags: dict[str, bool]) -> dict:
    for key, val in flags.items():
        if key in BUG_FLAGS:
            BUG_FLAGS[key] = bool(val)
    return {"bugs": BUG_FLAGS}


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict:
    user = USERS.get(payload.email)
    if not user or user["password"] != payload.password:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return {"access_token": user["token"], "email": payload.email, "role": user["role"]}


@app.get("/api/catalog")
def list_catalog() -> list[dict]:
    return list(CATALOG.values())


@app.post("/api/cart/items")
def add_to_cart(payload: CartItemRequest, authorization: Optional[str] = Header(default=None)) -> dict:
    email = _get_user_email(authorization)
    if payload.sku not in CATALOG:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SKU not found")
    if not BUG_FLAGS["BUG_NEGATIVE_QTY"] and payload.quantity <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Quantity must be positive")

    cart = CARTS.setdefault(email, {"items": {}, "coupons": []})
    cart["items"][payload.sku] = cart["items"].get(payload.sku, 0) + payload.quantity
    return _compute_cart(cart)


@app.post("/api/cart/coupon")
def apply_coupon(payload: CouponRequest, authorization: Optional[str] = Header(default=None)) -> dict:
    email = _get_user_email(authorization)
    code = payload.code.strip().upper()
    coupon = COUPONS.get(code)
    if not coupon:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Coupon not found")
    if coupon["expired"] and not BUG_FLAGS["BUG_EXPIRED_COUPON"]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Coupon is expired")

    cart = CARTS.setdefault(email, {"items": {}, "coupons": []})
    if code in cart["coupons"] and not BUG_FLAGS["BUG_DOUBLE_COUPON"]:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Coupon already applied")
    cart["coupons"].append(code)
    return _compute_cart(cart)


@app.post("/api/checkout")
def checkout(authorization: Optional[str] = Header(default=None)) -> dict:
    email = _get_user_email(authorization)
    cart = CARTS.get(email)
    if not cart or not cart["items"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cart is empty")
    summary = _compute_cart(cart)
    total = summary["subtotal_cents"] if BUG_FLAGS["BUG_TOTAL_ROUNDING"] else summary["total_cents"]
    order = {"id": f"ord-{len(ORDERS) + 1}", "owner": email, "total_cents": total, "status": "paid"}
    ORDERS.append(order)
    CARTS[email] = {"items": {}, "coupons": []}
    return order


@app.get("/api/orders")
def list_orders(authorization: Optional[str] = Header(default=None)) -> list[dict]:
    if BUG_FLAGS["BUG_AUTH_BYPASS_ORDERS"]:
        return ORDERS
    email = _get_user_email(authorization)
    return [o for o in ORDERS if o["owner"] == email]


def _compute_cart(cart: dict) -> dict:
    subtotal = sum(CATALOG[sku]["price_cents"] * qty for sku, qty in cart["items"].items())
    discount_pct = sum(COUPONS[c]["discount_pct"] for c in cart["coupons"])
    discount_pct = min(discount_pct, 100)
    discount_cents = (subtotal * discount_pct) // 100
    return {
        "items": cart["items"],
        "coupons": cart["coupons"],
        "subtotal_cents": subtotal,
        "discount_cents": discount_cents,
        "total_cents": max(0, subtotal - discount_cents),
    }


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>ShopLite Sandbox</title></head>
<body>
  <main>
    <h1>ShopLite Checkout Sandbox</h1>
    <section aria-label="Login">
      <label for="email">Email</label>
      <input id="email" type="email" value="alice@example.com" />
      <label for="password">Password</label>
      <input id="password" type="password" value="password123" />
      <button id="login-btn" type="button">Sign In</button>
      <p id="auth-status" role="status"></p>
    </section>
    <section aria-label="Catalog">
      <button id="add-kb" type="button">Add Wireless Keyboard ($50)</button>
      <label for="coupon">Promo Code</label>
      <input id="coupon" type="text" placeholder="SAVE20" />
      <button id="apply-coupon" type="button">Apply Coupon</button>
      <button id="checkout-btn" type="button">Place Order</button>
      <p id="cart-summary" role="status"></p>
    </section>
  </main>
  <script>
    let token = "";
    document.getElementById("login-btn").onclick = async () => {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          email: document.getElementById("email").value,
          password: document.getElementById("password").value
        })
      });
      const data = await res.json();
      token = data.access_token || "";
      document.getElementById("auth-status").textContent = res.ok ? `Signed in as ${data.email}` : data.detail;
    };
    document.getElementById("add-kb").onclick = async () => {
      const res = await fetch("/api/cart/items", {
        method: "POST",
        headers: {"Content-Type": "application/json", "Authorization": `Bearer ${token}`},
        body: JSON.stringify({sku: "sku-1", quantity: 1})
      });
      const data = await res.json();
      document.getElementById("cart-summary").textContent = res.ok ? `Total: $${(data.total_cents / 100).toFixed(2)}` : data.detail;
    };
    document.getElementById("apply-coupon").onclick = async () => {
      const res = await fetch("/api/cart/coupon", {
        method: "POST",
        headers: {"Content-Type": "application/json", "Authorization": `Bearer ${token}`},
        body: JSON.stringify({code: document.getElementById("coupon").value})
      });
      const data = await res.json();
      document.getElementById("cart-summary").textContent = res.ok ? `Total: $${(data.total_cents / 100).toFixed(2)}` : data.detail;
    };
    document.getElementById("checkout-btn").onclick = async () => {
      const res = await fetch("/api/checkout", {
        method: "POST",
        headers: {"Authorization": `Bearer ${token}`}
      });
      const data = await res.json();
      document.getElementById("cart-summary").textContent = res.ok ? `Order ${data.id} placed: $${(data.total_cents / 100).toFixed(2)}` : data.detail;
    };
  </script>
</body>
</html>"""
