"""Security/Ops hardening profile persistence and runtime status helpers."""
from __future__ import annotations

import json
import os
from pathlib import Path

from packages.core.contracts import HardeningConfig, HardeningStatus
from packages.core.db import sqlcipher_runtime_available
from packages.core.safety import get_dlp_profile, presidio_analyzer_available, set_dlp_profile


class HardeningStore:
    def __init__(self, root_dir: Path | None = None) -> None:
        base = root_dir or Path(".")
        self.config_path = base / "hardening_config.json"

    def load(self) -> HardeningConfig:
        if not self.config_path.exists():
            return HardeningConfig()
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            return HardeningConfig.model_validate(data)
        except (json.JSONDecodeError, ValueError):
            return HardeningConfig()

    def save(self, config: HardeningConfig) -> HardeningConfig:
        self.config_path.write_text(json.dumps(config.model_dump(), indent=2), encoding="utf-8")
        set_dlp_profile(config.dlp_profile)
        return config

    def status(
        self,
        config: HardeningConfig | None = None,
        runtime_sqlcipher_active: bool | None = None,
    ) -> HardeningStatus:
        resolved = config or self.load()
        configured_key = bool(os.getenv("SQLCIPHER_KEY", "").strip())
        runtime = sqlcipher_runtime_available()
        active = runtime_sqlcipher_active if runtime_sqlcipher_active is not None else (
            resolved.sqlcipher_profile_enabled and configured_key and runtime
        )
        if get_dlp_profile() != resolved.dlp_profile:
            set_dlp_profile(resolved.dlp_profile)
        return HardeningStatus(
            config=resolved,
            sqlcipher_runtime_available=runtime,
            sqlcipher_key_configured=configured_key,
            sqlcipher_profile_active=active,
            presidio_runtime_available=presidio_analyzer_available(),
        )
