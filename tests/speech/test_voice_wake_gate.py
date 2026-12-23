"""Pure tests for the Discord VC wake-name gate."""

from speech.voice.wake_gate import (
    apply_wake_gate,
    default_wake_names,
    normalize_wake_names,
)


def test_auto_off_for_one_human():
    ok, text = apply_wake_gate("what's the weather", policy="auto", human_count=1)
    assert ok is True
    assert text == "what's the weather"


def test_auto_drops_without_name_when_crowded():
    ok, _ = apply_wake_gate("what's the weather", policy="auto", human_count=2)
    assert ok is False


def test_auto_accepts_leading_name():
    ok, text = apply_wake_gate("Dazai what's the weather", policy="auto", human_count=3)
    assert ok is True
    assert text == "what's the weather"


def test_hey_dazai_prefix():
    ok, text = apply_wake_gate("hey Dazai, list the files", policy="auto", human_count=2)
    assert ok is True
    assert text == "list the files"


def test_trailing_name():
    ok, text = apply_wake_gate("list the files, Dazai", policy="auto", human_count=2)
    assert ok is True
    assert text == "list the files"


def test_name_only_still_accepted():
    ok, text = apply_wake_gate("Dazai", policy="auto", human_count=2)
    assert ok is True
    assert text == ""


def test_two_word_bot_name_preferred():
    ok, text = apply_wake_gate(
        "Dazai Agent check disk",
        policy="true",
        human_count=1,
        names=["Dazai Agent", "Dazai"],
    )
    assert ok is True
    assert text == "check disk"


def test_policy_false_never_gates():
    ok, text = apply_wake_gate("chatter", policy="false", human_count=9)
    assert ok is True
    assert text == "chatter"


def test_policy_true_always_gates():
    ok, _ = apply_wake_gate("chatter", policy="true", human_count=1)
    assert ok is False


def test_normalize_caps_at_two_words_and_dedupes():
    assert normalize_wake_names(["  Dazai Agent bot ", "dazai agent", "Dazai"]) == [
        "Dazai Agent",
        "Dazai",
    ]


def test_default_wake_names_includes_dazai_and_bot():
    names = default_wake_names("Dazai Agent")
    assert "Dazai Agent" in names
    assert "Dazai" in names
