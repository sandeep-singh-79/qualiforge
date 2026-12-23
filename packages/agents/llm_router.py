"""Model-agnostic LLM/Aggregator router with UI-configurable circuit breakers."""
from __future__ import annotations

import json
from pathlib import Path
import yaml

from packages.core.contracts import CircuitBreakerConfig

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


class BudgetExceededError(RuntimeError):
    """Raised when a pipeline run exceeds configured circuit-breaker limits."""


class LLMRouter:
    def __init__(
        self,
        config_path: Path | None = None,
        profile: str = "balanced",
        breaker_path: Path | None = None,
    ) -> None:
        path = config_path or (ROOT_DIR / "models.yaml" if (ROOT_DIR / "models.yaml").exists() else ROOT_DIR / "models.yaml.example")
        self.config = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.profile = profile
        self.breaker_path = breaker_path or (ROOT_DIR / "circuit_breakers.json")

    def get_circuit_breakers(self) -> CircuitBreakerConfig:
        if self.breaker_path.exists():
            return CircuitBreakerConfig.model_validate_json(self.breaker_path.read_text(encoding="utf-8"))
        budgets = self.config.get("budgets", {})
        return CircuitBreakerConfig(
            max_cost_usd_per_run=float(budgets.get("max_cost_usd_per_run", 2.0)),
            max_heal_attempts=int(budgets.get("max_heal_attempts", 3)),
        )

    def update_circuit_breakers(self, new_cfg: CircuitBreakerConfig) -> CircuitBreakerConfig:
        """Persist circuit-breaker settings updated from the UI or CLI."""
        self.breaker_path.write_text(json.dumps(new_cfg.model_dump(), indent=2), encoding="utf-8")
        return new_cfg

    def get_skill_route(self, skill_key: str) -> dict:
        profiles = self.config.get("profiles", {})
        return profiles.get(self.profile, {}).get(
            skill_key,
            {"primary_model": "offline/deterministic", "fallback_models": [], "max_tokens_per_call": 4096},
        )

    def check_budget(self, current_cost_usd: float, tokens_used: int = 0) -> None:
        breakers = self.get_circuit_breakers()
        if current_cost_usd > breakers.max_cost_usd_per_run:
            raise BudgetExceededError(
                f"Run cost ${current_cost_usd:.2f} exceeded circuit breaker ${breakers.max_cost_usd_per_run:.2f}"
            )
        if tokens_used > breakers.max_tokens_per_run:
            raise BudgetExceededError(
                f"Tokens {tokens_used} exceeded circuit breaker {breakers.max_tokens_per_run}"
            )

    async def invoke_skill_prompt(
        self,
        skill_key: str,
        skill_body: str,
        user_payload: str,
        api_key: str | None = None,
    ) -> dict:
        """Invoke configured LLM provider with fallback_models failover; falls back to offline mode if no key."""
        import time
        import httpx

        route = self.get_skill_route(skill_key)
        primary = str(route.get("primary_model", "offline/deterministic"))
        fallbacks = [str(m) for m in (route.get("fallback_models") or []) if str(m).strip()]
        candidates = [primary] + [m for m in fallbacks if m != primary]
        if not api_key and not any(m.startswith("ollama/") for m in candidates):
            return {"mode": "offline", "model": primary, "content": None, "fallback_used": False, "latency_ms": 0.0}

        last_exc: Exception | None = None
        for idx, raw_model in enumerate(candidates):
            if not api_key and not raw_model.startswith("ollama/"):
                continue
            model = raw_model
            base_url = "https://api.openai.com/v1/chat/completions"
            if model.startswith("openrouter/"):
                base_url = "https://openrouter.ai/api/v1/chat/completions"
                model = model.removeprefix("openrouter/")
            elif model.startswith("ollama/"):
                base_url = "http://localhost:11434/v1/chat/completions"
                model = model.removeprefix("ollama/")

            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": skill_body},
                    {"role": "user", "content": user_payload},
                ],
                "max_tokens": int(route.get("max_tokens_per_call", 4096)),
            }
            t0 = time.perf_counter()
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(base_url, headers=headers, json=payload)
                    if resp.status_code in {429, 500, 502, 503, 504} and idx < len(candidates) - 1:
                        last_exc = httpx.HTTPStatusError(
                            f"Transient HTTP {resp.status_code}", request=resp.request, response=resp
                        )
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                usage = data.get("usage") or {}
                total_tokens = int(usage.get("total_tokens") or (len(skill_body) + len(user_payload) + len(str(content))) // 4)
                cost_usd = round((total_tokens / 1000.0) * 0.002, 6)
                return {
                    "mode": "live",
                    "model": raw_model,
                    "content": content,
                    "tokens_used": total_tokens,
                    "cost_usd": cost_usd,
                    "fallback_used": idx > 0,
                    "latency_ms": latency_ms,
                }
            except httpx.HTTPError as exc:
                last_exc = exc
                continue
        if last_exc is not None and api_key:
            raise last_exc
        return {"mode": "offline", "model": primary, "content": None, "fallback_used": False, "latency_ms": 0.0}

    async def invoke_json_skill(
        self,
        skill_key: str,
        skill_body: str,
        user_payload: str,
        api_key: str | None = None,
    ) -> dict | None:
        """Invoke LLMRouter and parse JSON response if live key is available; else return None."""
        try:
            res = await self.invoke_skill_prompt(skill_key, skill_body, user_payload, api_key=api_key)
        except Exception:
            return None
        raw = res.get("content")
        if not raw:
            return None
        text = str(raw).strip()
        if text.startswith("```"):
            text = text.strip("`").lstrip("json").strip()
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None

    async def invoke_json_skill_with_usage(
        self,
        skill_key: str,
        skill_body: str,
        user_payload: str,
        api_key: str | None = None,
    ) -> tuple[dict | None, dict[str, Any]]:
        """Invoke LLMRouter, returning (parsed_json_or_none, usage_dict)."""
        try:
            res = await self.invoke_skill_prompt(skill_key, skill_body, user_payload, api_key=api_key)
        except Exception:
            return None, {"tokens_used": 0, "cost_usd": 0.0, "fallback_used": False, "latency_ms": 0.0}
        usage = {
            "tokens_used": int(res.get("tokens_used", 0)),
            "cost_usd": float(res.get("cost_usd", 0.0)),
            "fallback_used": bool(res.get("fallback_used", False)),
            "latency_ms": float(res.get("latency_ms", 0.0)),
        }
        raw = res.get("content")
        if not raw:
            return None, usage
        text = str(raw).strip()
        if text.startswith("```"):
            text = text.strip("`").lstrip("json").strip()
        try:
            parsed = json.loads(text)
            return (parsed if isinstance(parsed, dict) else None), usage
        except json.JSONDecodeError:
            return None, usage
