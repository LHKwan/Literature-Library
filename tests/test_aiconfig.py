"""The choice of AI and its keys, kept per user outside the library and the browser."""
import json
import os
import sys

import pytest

from litlib import aiconfig


def test_nothing_chosen_nothing_set():
    st = aiconfig.status()
    assert st["provider"] == "" and st["active"] == ""
    assert not st["gemini"]["set"] and not st["claude"]["set"]
    assert st["claude"]["default"] == aiconfig.ANTHROPIC_MODEL and st["gemini"]["default"] == "auto"


def test_saving_a_key_chooses_nothing_by_itself_but_makes_it_active():
    aiconfig.update({"gemini_key": "  AIza-secret-key-1234 "})
    st = aiconfig.status()
    assert st["active"] == "gemini" and st["gemini"]["set"] and st["gemini"]["end"] == "1234"
    assert "secret" not in json.dumps(st), "status never holds the key"
    assert aiconfig.key("gemini") == "AIza-secret-key-1234"


def test_choice_wins_over_keys_and_none_turns_off(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-env-key-abcdefgh")
    aiconfig.update({"gemini_key": "gem-key-123456789"})
    assert aiconfig.provider() == "gemini"
    aiconfig.update({"provider": "claude"})
    assert aiconfig.provider() == "claude" and aiconfig.key("claude") == "sk-env-key-abcdefgh"
    assert aiconfig.status()["claude"]["env"]
    aiconfig.update({"provider": "none"})
    assert aiconfig.provider() == "" and aiconfig.status()["active"] == ""


def test_removing_a_key_and_models():
    aiconfig.update({"claude_key": "sk-ant-123456789012", "claude_model": "claude-sonnet-5-5"})
    assert aiconfig.model("claude") == "claude-sonnet-5-5"
    aiconfig.update({"claude_key": "", "claude_model": ""})
    assert aiconfig.key("claude") == "" and aiconfig.model("claude") == aiconfig.ANTHROPIC_MODEL
    assert aiconfig.model("gemini") == "auto"


@pytest.mark.parametrize("fields", [{"provider": "chatgpt"}, {"gemini_key": "x" * 400}, {"gemini_key": "a\x00b"}])
def test_bad_values_refused(fields):
    with pytest.raises(ValueError):
        aiconfig.update(fields)


def test_file_is_private_and_outside_the_library(tmp_path):
    aiconfig.update({"gemini_key": "AIza-private-0000"})
    path = aiconfig.config_file()
    assert path.parent == tmp_path / "user-config"
    raw = path.read_text(encoding="utf-8")
    if sys.platform == "win32":
        assert "AIza-private" not in raw and "dpapi:" in raw, "encrypted for this Windows account"
    else:
        assert path.stat().st_mode & 0o077 == 0 and path.parent.stat().st_mode & 0o077 == 0


def test_unreadable_file_is_ignored():
    aiconfig.config_dir().mkdir(parents=True)
    aiconfig.config_file().write_text("{not json", encoding="utf-8")
    assert aiconfig.status()["provider"] == ""
    aiconfig.update({"provider": "gemini"})
    assert aiconfig.load()["provider"] == "gemini"


def test_default_places(monkeypatch):
    monkeypatch.delenv("LITLIB_CONFIG_DIR")
    where = str(aiconfig.config_dir())
    assert ("LiteratureLibrary" in where) if sys.platform in ("win32", "darwin") else where.endswith("literature-library")
    assert os.path.isabs(where)
