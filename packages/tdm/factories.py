"""Contract-driven synthetic data & boundary-value generators via Polyfactory."""
from __future__ import annotations

from typing import TypeVar
from polyfactory.factories.pydantic_factory import ModelFactory
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def build_synthetic_payloads(model_cls: type[T], count: int = 3, seed: int = 42) -> list[T]:
    """Generate schema-valid synthetic instances from any Pydantic model."""
    class _DynamicFactory(ModelFactory[T]):  # type: ignore[valid-type]
        __model__ = model_cls
        __random_seed__ = seed

    return [_DynamicFactory.build() for _ in range(count)]


def build_boundary_variants(field_name: str, field_type: str = "int") -> list[dict]:
    """Deterministic boundary-value variants for negative/edge-case testing."""
    if field_type == "int":
        return [
            {field_name: 0, "_case": "zero"},
            {field_name: -1, "_case": "negative_one"},
            {field_name: 2_147_483_647, "_case": "int32_max"},
        ]
    return [
        {field_name: "", "_case": "empty_string"},
        {field_name: "   ", "_case": "whitespace_only"},
        {field_name: "A" * 256, "_case": "oversized_256"},
    ]
