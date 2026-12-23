"""Encrypted local secret store for LLM/integration API keys (AES-256-GCM)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SUPPORTED_PROVIDERS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "9router": "NINE_ROUTER_API_KEY",
    "ollama": None,
}

SUPPORTED_INTEGRATIONS = {
    "jira": "JIRA_API_TOKEN",
    "confluence": "CONFLUENCE_API_TOKEN",
    "github": "GITHUB_TOKEN",
    "gitlab": "GITLAB_TOKEN",
    "testrail": "TESTRAIL_API_KEY",
    "xray": "XRAY_CLIENT_SECRET",
    "zephyr": "ZEPHYR_API_TOKEN",
    "azure_devops": "AZURE_DEVOPS_PAT",
    "linear": "LINEAR_API_KEY",
    "slack": "SLACK_BOT_TOKEN",
    "notion": "NOTION_API_TOKEN",
    "reportportal": "REPORTPORTAL_API_TOKEN",
}


class SecretStore:
    def __init__(self, root_dir: Path | None = None) -> None:
        base = root_dir or Path(".")
        self.key_file = base / ".secret.key"
        self.vault_file = base / "secrets.enc"

    def _get_or_create_key(self) -> bytes:
        if self.key_file.exists():
            return self.key_file.read_bytes()
        key = AESGCM.generate_key(bit_length=256)
        self.key_file.write_bytes(key)
        os.chmod(self.key_file, 0o600)
        return key

    def _load_vault(self) -> dict[str, str]:
        if not self.vault_file.exists():
            return {}
        raw = self.vault_file.read_bytes()
        nonce, ct = raw[:12], raw[12:]
        data = AESGCM(self._get_or_create_key()).decrypt(nonce, ct, None)
        return json.loads(data.decode("utf-8"))

    def _save_vault(self, data: dict[str, str]) -> None:
        nonce = os.urandom(12)
        ct = AESGCM(self._get_or_create_key()).encrypt(nonce, json.dumps(data).encode("utf-8"), None)
        self.vault_file.write_bytes(nonce + ct)
        os.chmod(self.vault_file, 0o600)

    def set_provider_key(self, provider: str, api_key: str) -> None:
        if provider not in SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported provider: {provider}")
        vault = self._load_vault()
        vault[provider] = api_key.strip()
        self._save_vault(vault)

    def get_provider_key(self, provider: str) -> str | None:
        env_var = SUPPORTED_PROVIDERS.get(provider)
        if env_var and os.getenv(env_var):
            return os.getenv(env_var)
        return self._load_vault().get(provider)

    def list_masked_providers(self) -> list[dict]:
        out: list[dict] = []
        for provider, env_var in SUPPORTED_PROVIDERS.items():
            key = self.get_provider_key(provider)
            masked = (
                f"{key[:4]}...{key[-4:]}" if key and len(key) > 8 else ("***" if key else None)
            )
            source = "env" if (env_var and os.getenv(env_var)) else ("vault" if key else "none")
            out.append({"provider": provider, "configured": bool(key) or provider == "ollama", "masked_key": masked, "source": source})
        return out

    def set_integration_creds(self, tool: str, base_url: str, username: str, token: str) -> None:
        if tool not in SUPPORTED_INTEGRATIONS:
            raise ValueError(f"Unsupported integration: {tool}")
        vault = self._load_vault()
        integrations = vault.get("_integrations", {})
        if not isinstance(integrations, dict):
            integrations = {}
        integrations[tool] = {
            "base_url": base_url.strip(),
            "username": username.strip(),
            "token": token.strip(),
        }
        vault["_integrations"] = integrations  # type: ignore[assignment]
        self._save_vault(vault)

    def get_integration_creds(self, tool: str) -> dict | None:
        env_var = SUPPORTED_INTEGRATIONS.get(tool)
        if env_var and os.getenv(env_var):
            return {"base_url": "", "username": "", "token": os.getenv(env_var)}
        integrations = self._load_vault().get("_integrations", {})
        if isinstance(integrations, dict):
            return integrations.get(tool)
        return None

    def list_masked_integrations(self) -> list[dict]:
        out: list[dict] = []
        for tool, env_var in SUPPORTED_INTEGRATIONS.items():
            creds = self.get_integration_creds(tool)
            token = creds.get("token") if creds else None
            masked = f"{token[:4]}...{token[-4:]}" if token and len(token) > 8 else ("***" if token else None)
            source = "env" if (env_var and os.getenv(env_var)) else ("vault" if token else "none")
            out.append(
                {
                    "tool": tool,
                    "configured": bool(token),
                    "base_url": (creds or {}).get("base_url", ""),
                    "username": (creds or {}).get("username", ""),
                    "masked_token": masked,
                    "source": source,
                }
            )
        return out
