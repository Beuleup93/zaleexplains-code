"""L'adaptateur « vrai modèle », testé sans réseau : on remplace l'appel HTTP par une réponse enregistrée."""

import io
import json

from analyst_agent.llm import OpenAICompatibleLLM


def fake_urlopen(message):
    captured = {}

    def _open(request, timeout):
        captured["url"] = request.full_url
        captured["body"] = json.loads(request.data)
        captured["auth"] = request.get_header("Authorization")
        return io.BytesIO(json.dumps({"choices": [{"message": message}]}).encode())

    return _open, captured


def make():
    return OpenAICompatibleLLM(base_url="https://exemple.test/v1/", api_key="secret", model="m")


def test_appel_d_outil(monkeypatch):
    opener, seen = fake_urlopen({"tool_calls": [{"function": {"name": "run_sql", "arguments": '{"sql": "SELECT 1"}'}}]})
    monkeypatch.setattr("urllib.request.urlopen", opener)
    reply = make()([{"role": "user", "content": "q"}], ["run_sql"])
    assert reply == {"type": "tool", "tool": "run_sql", "arguments": {"sql": "SELECT 1"}}
    assert seen["url"] == "https://exemple.test/v1/chat/completions" and seen["auth"] == "Bearer secret"
    assert [t["function"]["name"] for t in seen["body"]["tools"]] == ["run_sql"]


def test_reponse_finale_et_historique_converti(monkeypatch):
    opener, seen = fake_urlopen({"content": "Voilà."})
    monkeypatch.setattr("urllib.request.urlopen", opener)
    history = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "tool": "list_tables", "arguments": {}},
        {"role": "tool", "tool": "list_tables", "content": '["orders"]'},
    ]
    assert make()(history, ["list_tables"]) == {"type": "final", "content": "Voilà."}
    roles = [m["role"] for m in seen["body"]["messages"]]
    assert roles == ["system", "user", "assistant", "tool"]
    assert seen["body"]["messages"][3]["tool_call_id"] == seen["body"]["messages"][2]["tool_calls"][0]["id"]
