import pytest

from agent_core import model_providers as m

TEST_VALUE = "x" * 8


def test_ollama_adapter_payload(monkeypatch):
    def fake(url, payload, headers, timeout):
        assert url == 'http://127.0.0.1:11434/api/chat'
        assert payload['stream'] is False
        assert payload['messages'][-1]['content'] == 'test'
        return {'message': {'content': 'patch suggestion'}}
    monkeypatch.setattr(m, '_post_json', fake)
    assert m.ollama_chat('test').text == 'patch suggestion'


def test_gemini_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv('GEMINI_ADVISORY_ENABLED', raising=False)
    with pytest.raises(m.ProviderError, match='disabled'):
        m.gemini_advice('test')


def test_gemini_advisory(monkeypatch):
    monkeypatch.setenv('GEMINI_ADVISORY_ENABLED', '1')
    monkeypatch.setenv('GEMINI_API_KEY', TEST_VALUE)
    def fake(url, payload, headers, timeout):
        assert url.startswith('https://generativelanguage.googleapis.com/')
        assert headers['x-goog-api-key'] == TEST_VALUE
        return {'candidates': [{'content': {'parts': [{'text': 'review'}]}}]}
    monkeypatch.setattr(m, '_post_json', fake)
    assert m.gemini_advice('test').text == 'review'
