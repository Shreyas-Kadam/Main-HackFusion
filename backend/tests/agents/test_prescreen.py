"""Tests for the sensitive keyword pre-screen agent.

Blueprint 5.1: pre-screen runs before any model call. A match sets
keyword_sensitive=True and skips chat/embedding calls.
"""

import pytest
from app.agents.rule_based.prescreen import screen, should_bypass_model


class TestPrescreenEnglish:
    def test_clean_text_no_match(self):
        result = screen("The streetlight near my home is not working.")
        assert result["keyword_sensitive"] is False
        assert result["matched_keywords"] == []
        assert result["skip_model_calls"] is False

    def test_threat_keyword(self):
        result = screen("I am being threatened by my neighbour.")
        assert result["keyword_sensitive"] is True
        assert "threat" in result["matched_keywords"]
        assert result["skip_model_calls"] is True

    def test_corruption_keyword(self):
        result = screen("There is corruption in the ward office.")
        assert result["keyword_sensitive"] is True
        assert "corruption" in result["matched_keywords"]

    def test_empty_text(self):
        result = screen("")
        assert result["keyword_sensitive"] is False
        assert result["skip_model_calls"] is False


class TestPrescreenHindi:
    def test_hindi_threat(self):
        result = screen("मुझे धमकी मिल रही है")
        assert result["keyword_sensitive"] is True
        assert "धमकी" in result["matched_keywords"]

    def test_hindi_corruption(self):
        result = screen("कार्यालय में भ्रष्टाचार हो रहा है")
        assert result["keyword_sensitive"] is True
        assert "भ्रष्टाचार" in result["matched_keywords"]


class TestPrescreenMarathi:
    def test_marathi_threat(self):
        result = screen("मला धमकी दिली जात आहे")
        assert result["keyword_sensitive"] is True
        assert "धमकी" in result["matched_keywords"]

    def test_marathi_corruption(self):
        result = screen("कार्यालयात भ्रष्टाचार होत आहे")
        assert result["keyword_sensitive"] is True
        assert "भ्रष्टाचार" in result["matched_keywords"]


class TestBypassModel:
    def test_clean_text_allows_model(self):
        assert should_bypass_model("Pothole on Main Street") is False

    def test_sensitive_text_blocks_model(self):
        assert should_bypass_model("I am being threatened") is True
