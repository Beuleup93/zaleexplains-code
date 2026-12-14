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
    return OpenAICompatibleLLM(provider="groq", api_key="secret", model="m")


def test_appel_d_outil(monkeypatch):
    opener, seen = fake_urlopen({"tool_calls": [{"function": {"name": "run_sql", "arguments": '{"sql": "SELECT 1"}'}}]})
    monkeypatch.setattr("urllib.request.urlopen", opener)
    reply = make()([{"role": "user", "content": "q"}], ["run_sql"])
    assert reply == {"type": "tool", "tool": "run_sql", "arguments": {"sql": "SELECT 1"}}
    assert seen["url"] == "https://api.groq.com/openai/v1/chat/completions" and seen["auth"] == "Bearer secret"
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


def test_fournisseurs_et_configuration(monkeypatch):
    monkeypatch.setenv("HUGGINGFACEHUB_API_TOKEN", "hf_x")
    llm = OpenAICompatibleLLM(provider="huggingface")
    assert llm.base_url == "https://router.huggingface.co/v1" and llm.api_key == "hf_x"
    assert llm.model == "deepseek-ai/DeepSeek-R1"  # modèle par défaut du fournisseur

    monkeypatch.setenv("HUGGINGFACE_MODEL", "un/modele")  # surcharge par .env
    assert OpenAICompatibleLLM(provider="huggingface").model == "un/modele"

    monkeypatch.setenv("MISTRAL_API_KEY", "mi_x")
    llm = OpenAICompatibleLLM(provider="mistral")
    assert llm.base_url == "https://api.mistral.ai/v1" and llm.api_key == "mi_x" and llm.model == "mistral-large-latest"
    assert OpenAICompatibleLLM(provider="groq", api_key="g").model == "openai/gpt-oss-120b"


def test_erreurs_de_configuration_explicites(monkeypatch):
    import pytest

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("analyst_agent.llm.load_dotenv", lambda: None)  # ne pas lire un vrai .env pendant les tests
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        OpenAICompatibleLLM(provider="groq", model="m")
    with pytest.raises(ValueError, match="inconnu"):
        OpenAICompatibleLLM(provider="autre")


def test_la_reflexion_think_est_retiree(monkeypatch):
    opener, _ = fake_urlopen({"content": "<think>je réfléchis…\nplusieurs lignes</think>\nLa réponse est 42."})
    monkeypatch.setattr("urllib.request.urlopen", opener)
    assert make()([{"role": "user", "content": "q"}], [])["content"] == "La réponse est 42."


def test_erreur_http_expliquee(monkeypatch):
    import urllib.error

    import pytest

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, io.BytesIO(b'{"error": "model does not support tools"}'))

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    with pytest.raises(RuntimeError, match="HTTP 400.*does not support tools"):
        make()([{"role": "user", "content": "q"}], [])


def test_en_tete_user_agent_envoye(monkeypatch):
    opener, seen = fake_urlopen({"content": "ok"})
    captured = {}

    def spy(request, timeout):
        captured["ua"] = request.get_header("User-agent")
        return opener(request, timeout)

    monkeypatch.setattr("urllib.request.urlopen", spy)
    make()([{"role": "user", "content": "q"}], [])
    assert captured["ua"] == "analyst-agent/1.0"  # pas « Python-urllib », refusé par certains fournisseurs


def test_page_html_d_un_proxy_expliquee(monkeypatch):
    import urllib.error

    import pytest

    html = b'<html><head><meta name="description" content="Zscaler makes the internet safe"/></head></html>'

    def bloque(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(html))

    monkeypatch.setattr("urllib.request.urlopen", bloque)
    with pytest.raises(RuntimeError) as err:
        make()([{"role": "user", "content": "q"}], [])
    assert "pare-feu" in str(err.value) and "<html" not in str(err.value)


def test_liste_des_modeles(monkeypatch):
    from analyst_agent.llm import available_models

    opener, seen = fake_urlopen({})
    payload = {"data": [{"id": "b-model"}, {"id": "a-model"}]}

    def _open(request, timeout):
        seen["url"] = request.full_url
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr("urllib.request.urlopen", _open)
    assert available_models("groq", api_key="k") == ["a-model", "b-model"]
    assert seen["url"] == "https://api.groq.com/openai/v1/models"
