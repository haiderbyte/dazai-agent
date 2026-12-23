"""Tests for the Nous-Dazai-3/4 non-agentic warning detector.

Prior to this check, the warning fired on any model whose name contained
``"dazai"`` anywhere (case-insensitive). That false-positived on unrelated
local Modelfiles such as ``dazai-brain:qwen3-14b-ctx16k`` — a tool-capable
Qwen3 wrapper that happens to live under the "dazai" tag namespace.

``is_nous_dazai_non_agentic`` should only match the actual Nous Research
Dazai-3 / Dazai-4 chat family.
"""

from __future__ import annotations

import pytest

from dazai_cli.model_switch import (
    _DAZAI_MODEL_WARNING,
    _check_dazai_model_warning,
    is_nous_dazai_non_agentic,
)


@pytest.mark.parametrize(
    "model_name",
    [
        "NousResearch/Dazai-3-Llama-3.1-70B",
        "dazai-4-405b",
        "dazai_4_70b",
        "openrouter/dazai3:70b",
        "dazai-3.1",
    ],
)
def test_matches_real_nous_dazai_chat_models(model_name: str) -> None:
    assert is_nous_dazai_non_agentic(model_name), (
        f"expected {model_name!r} to be flagged as Nous Dazai 3/4"
    )
    assert _check_dazai_model_warning(model_name) == _DAZAI_MODEL_WARNING




@pytest.mark.parametrize("model_name", ["dazai-brain:qwen3-14b-ctx16k", "anthropic/claude-opus-4.6", ""])
def test_unrelated_models_are_not_flagged(model_name: str) -> None:
    assert _check_dazai_model_warning(model_name) == ""
