from __future__ import annotations

import pytest

from tests import ui_runtime


class _Resp:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


def test_require_ui_runtime_skips_locally_when_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("QA_REQUIRE_PLAYWRIGHT", raising=False)

    def _fake_get(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise ui_runtime.httpx.HTTPError("down")

    monkeypatch.setattr(ui_runtime.httpx, "get", _fake_get)

    with pytest.raises(pytest.skip.Exception):
        ui_runtime.require_ui_runtime()


def test_require_ui_runtime_fails_in_ci_when_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")

    def _fake_get(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise ui_runtime.httpx.HTTPError("down")

    monkeypatch.setattr(ui_runtime.httpx, "get", _fake_get)

    with pytest.raises(pytest.fail.Exception):
        ui_runtime.require_ui_runtime()


def test_require_ui_runtime_fails_in_strict_playwright_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("QA_REQUIRE_PLAYWRIGHT", "1")

    def _fake_get(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise ui_runtime.httpx.HTTPError("down")

    monkeypatch.setattr(ui_runtime.httpx, "get", _fake_get)

    with pytest.raises(pytest.fail.Exception):
        ui_runtime.require_ui_runtime()


def test_require_ui_runtime_passes_when_services_are_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CI", "true")

    def _fake_get(url: str, **_kwargs):  # type: ignore[no-untyped-def]
        if "3000" in url:
            return _Resp(200)
        if "8000" in url:
            return _Resp(200)
        return _Resp(404)

    monkeypatch.setattr(ui_runtime.httpx, "get", _fake_get)
    ui_runtime.require_ui_runtime()
