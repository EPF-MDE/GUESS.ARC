"""Backend LLM partagé par la découverte des Event types et l'extraction des Events (#117).

Aucun test ne touche le réseau : FakeBackend renvoie des réponses écrites d'avance et compte
les appels ; l'adaptateur Anthropic reçoit un faux client SDK.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from guess_arc.events import llm
from guess_arc.events.llm import (
    AnthropicBackend,
    FakeBackend,
    LlmClient,
    LlmRequest,
    StructuredOutputError,
    backend_from_config,
)

SCHEMA = {
    "type": "object",
    "properties": {"events": {"type": "array", "items": {"type": "string"}}},
    "required": ["events"],
    "additionalProperties": False,
}


def request(**overrides) -> LlmRequest:
    fields = dict(
        prompt="Scene 1: Luffy punches Arlong.",
        schema=SCHEMA,
        prompt_version="extraction-v1",
        taxonomy_version="v1",
        chapter=93,
    )
    fields.update(overrides)
    return LlmRequest(**fields)


def test_call_returns_the_backend_structured_output(tmp_path):
    backend = FakeBackend({"events": ["fight"]})
    client = LlmClient(backend, cache_dir=tmp_path)

    assert client.call(request()) == {"events": ["fight"]}


@pytest.mark.parametrize("bad_output", [
    {"events": "fight"},                      # mauvais type
    {"events": ["fight"], "extra": 1},        # champ hors schéma
    {},                                       # champ requis absent
    "not json at all",                        # pas du JSON
])
def test_output_that_does_not_match_the_schema_is_an_error(tmp_path, bad_output):
    client = LlmClient(FakeBackend(bad_output), cache_dir=tmp_path)

    with pytest.raises(StructuredOutputError, match="chapitre 93"):
        client.call(request())


def test_rerunning_the_same_call_is_served_from_the_cache(tmp_path):
    backend = FakeBackend({"events": ["fight"]})

    first = LlmClient(backend, cache_dir=tmp_path).call(request())
    # Un nouveau client sur le même dossier : un second run du pipeline.
    second = LlmClient(backend, cache_dir=tmp_path).call(request())

    assert first == second == {"events": ["fight"]}
    assert backend.calls == 1


@pytest.mark.parametrize("change", [
    {"model": "fake:other-model"},
    {"prompt_version": "extraction-v2"},
    {"taxonomy_version": "v2"},
    {"chapter": 94},
])
def test_changing_any_cache_key_part_causes_a_fresh_call(tmp_path, change):
    first = FakeBackend({"events": ["fight"]})
    LlmClient(first, cache_dir=tmp_path).call(request())

    second = FakeBackend({"events": ["alliance"]}, model=change.pop("model", first.model))
    output = LlmClient(second, cache_dir=tmp_path).call(request(**change))

    assert second.calls == 1
    assert output == {"events": ["alliance"]}


def test_an_invalid_response_is_not_cached(tmp_path):
    with pytest.raises(StructuredOutputError):
        LlmClient(FakeBackend({}), cache_dir=tmp_path).call(request())

    backend = FakeBackend({"events": ["fight"]})
    assert LlmClient(backend, cache_dir=tmp_path).call(request()) == {"events": ["fight"]}
    assert backend.calls == 1


@pytest.mark.parametrize("unsafe", [
    {"prompt_version": "../escape"},
    {"taxonomy_version": "v1/../../x"},
    {"prompt_version": ""},
])
def test_cache_key_parts_must_be_safe_folder_names(tmp_path, unsafe):
    with pytest.raises(ValueError, match="clé du cache"):
        LlmClient(FakeBackend({"events": []}), cache_dir=tmp_path).call(request(**unsafe))


def write_config(tmp_path, **models):
    path = tmp_path / "events.json"
    path.write_text(json.dumps(models), encoding="utf-8")
    return path


def test_switching_model_is_a_config_change_only(tmp_path):
    config = write_config(tmp_path, extraction_model="anthropic:claude-opus-5-5")
    assert backend_from_config("extraction", config).model == "anthropic:claude-opus-5-5"

    config = write_config(tmp_path, extraction_model="anthropic:claude-sonnet-5-5")
    backend = backend_from_config("extraction", config)

    assert isinstance(backend, AnthropicBackend)
    assert backend.model == "anthropic:claude-sonnet-5-5"


def test_each_task_reads_its_own_model(tmp_path):
    config = write_config(tmp_path, discovery_model="anthropic:claude-opus-5-5",
                          extraction_model="anthropic:claude-haiku-5-5")

    assert backend_from_config("discovery", config).model == "anthropic:claude-opus-5-5"
    assert backend_from_config("extraction", config).model == "anthropic:claude-haiku-5-5"


def test_an_unknown_provider_is_reported_with_the_known_ones(tmp_path):
    config = write_config(tmp_path, extraction_model="nowhere:some-model")

    with pytest.raises(ValueError, match="nowhere.*anthropic"):
        backend_from_config("extraction", config)


def test_an_empty_model_is_reported_with_where_to_set_it(tmp_path):
    config = write_config(tmp_path, extraction_model="")

    with pytest.raises(ValueError, match=r"extraction_model est vide.*events\.json"):
        backend_from_config("extraction", config)


def test_the_committed_config_leaves_the_extraction_model_to_choose():
    assert backend_from_config("discovery").model.startswith("anthropic:")
    # Pas de défaut : le modèle d'extraction se choisit sur l'échantillon de validation (#114).
    with pytest.raises(ValueError, match="extraction_model est vide"):
        backend_from_config("extraction")


class FakeAnthropicSdk:
    """Imite `anthropic.Anthropic().messages.stream` : garde les arguments, renvoie un message."""

    def __init__(self, text='{"events": ["fight"]}', stop_reason="end_turn"):
        self.requests = []
        self._message = SimpleNamespace(
            stop_reason=stop_reason,
            content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
        )
        self.messages = self

    @contextmanager
    def stream(self, **kwargs):
        self.requests.append(kwargs)
        yield SimpleNamespace(get_final_message=lambda: self._message)


def test_anthropic_backend_asks_for_schema_constrained_json(tmp_path):
    sdk = FakeAnthropicSdk()
    client = LlmClient(AnthropicBackend("claude-opus-5-5", client=sdk), cache_dir=tmp_path)

    assert client.call(request()) == {"events": ["fight"]}

    [sent] = sdk.requests
    assert sent["model"] == "claude-opus-5-5"
    assert sent["messages"] == [{"role": "user", "content": "Scene 1: Luffy punches Arlong."}]
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    # L'API Anthropic actuelle refuse les paramètres d'échantillonnage (400) : rien n'est envoyé.
    assert "temperature" not in sent
    # La réflexion compte dans max_tokens : une limite haute pour ne pas couper la réponse.
    assert sent["max_tokens"] == 64000


def test_the_effort_is_sent_and_is_part_of_the_cache_key(tmp_path):
    sdk = FakeAnthropicSdk()
    backend = AnthropicBackend("claude-opus-5-5", client=sdk, effort="high")
    client = LlmClient(backend, cache_dir=tmp_path)

    client.call(request())

    assert sdk.requests[0]["output_config"]["effort"] == "high"
    assert sdk.requests[0]["model"] == "claude-opus-5-5"
    # Un autre effort donne d'autres réponses : il ne doit pas lire le même cache. Le modèle reste
    # le nom nu, les réglages sont une partie à eux.
    assert client.cache_path(request()).parts[-6:-3] == (
        "anthropic", "claude-opus-5-5", "effort-high_maxtokens-64000")
    plain = LlmClient(AnthropicBackend("claude-opus-5-5", client=FakeAnthropicSdk()), cache_dir=tmp_path)
    assert plain.cache_path(request()).parts[-4] == "maxtokens-64000"
    [entry_path] = tmp_path.rglob("chapter_0093.json")
    assert json.loads(entry_path.read_text(encoding="utf-8"))["settings"] == {
        "effort": "high", "max_tokens": 64000}


class SettingsBackend(FakeBackend):
    def __init__(self, response, settings):
        super().__init__(response)
        self.settings = settings


def test_changing_a_request_setting_causes_a_fresh_call(tmp_path):
    LlmClient(SettingsBackend({"events": ["fight"]}, {"max_tokens": 16000}), cache_dir=tmp_path).call(request())

    bigger = SettingsBackend({"events": ["alliance"]}, {"max_tokens": 64000})
    output = LlmClient(bigger, cache_dir=tmp_path).call(request())

    assert bigger.calls == 1
    assert output == {"events": ["alliance"]}


def test_a_backend_without_settings_has_a_default_cache_part(tmp_path):
    client = LlmClient(FakeBackend({"events": []}), cache_dir=tmp_path)
    assert client.cache_path(request()).parts[-4] == "default"


def test_without_effort_none_is_sent(tmp_path):
    sdk = FakeAnthropicSdk()
    LlmClient(AnthropicBackend("claude-opus-5-5", client=sdk), cache_dir=tmp_path).call(request())
    assert "effort" not in sdk.requests[0]["output_config"]


def test_an_unknown_effort_is_reported():
    with pytest.raises(ValueError, match="effort 'huge'"):
        AnthropicBackend("claude-opus-5-5", effort="huge")


def test_the_effort_comes_from_the_config(tmp_path):
    config = write_config(tmp_path, discovery_model="anthropic:claude-opus-5-5", discovery_effort="high")
    backend = backend_from_config("discovery", config)
    assert backend.model == "anthropic:claude-opus-5-5"
    assert backend.settings["effort"] == "high"


def test_an_effort_for_a_provider_without_effort_is_reported(tmp_path, monkeypatch):
    class PlainBackend:
        def __init__(self, model_name):
            self.model = f"plain:{model_name}"

    monkeypatch.setitem(llm.PROVIDERS, "plain", PlainBackend)
    config = write_config(tmp_path, discovery_model="plain:m", discovery_effort="high")

    with pytest.raises(ValueError, match="discovery_effort.*'plain'.*n'accepte pas"):
        backend_from_config("discovery", config)
    # Sans effort, l'adaptateur minimal du README suffit.
    assert backend_from_config("discovery", write_config(tmp_path, discovery_model="plain:m")).model == "plain:m"


@pytest.mark.parametrize("model", [None, 3])
def test_a_non_string_model_is_reported_with_where_to_set_it(tmp_path, model):
    config = write_config(tmp_path, extraction_model=model)

    with pytest.raises(ValueError, match=r"extraction_model est vide.*events\.json"):
        backend_from_config("extraction", config)


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_an_unfinished_anthropic_answer_is_an_error(tmp_path, stop_reason):
    sdk = FakeAnthropicSdk(text='{"events": [', stop_reason=stop_reason)
    client = LlmClient(AnthropicBackend("claude-opus-5-5", client=sdk), cache_dir=tmp_path)

    with pytest.raises(StructuredOutputError, match=f"chapitre 93.*{stop_reason}"):
        client.call(request())


def test_an_anthropic_answer_split_over_several_text_blocks_is_joined(tmp_path):
    sdk = FakeAnthropicSdk()
    sdk._message.content = [SimpleNamespace(type="text", text='{"events": '),
                            SimpleNamespace(type="text", text='["fight"]}')]
    client = LlmClient(AnthropicBackend("claude-opus-5-5", client=sdk), cache_dir=tmp_path)

    assert client.call(request()) == {"events": ["fight"]}


def test_an_anthropic_answer_without_text_is_an_error(tmp_path):
    sdk = FakeAnthropicSdk()
    sdk._message.content = [SimpleNamespace(type="thinking", thinking="")]
    client = LlmClient(AnthropicBackend("claude-opus-5-5", client=sdk), cache_dir=tmp_path)

    with pytest.raises(StructuredOutputError, match="aucun bloc de texte"):
        client.call(request())


@pytest.mark.parametrize("change", [
    {"prompt": "Scene 1: Luffy and Nami ally against Arlong."},
    {"schema": {**SCHEMA, "required": []}},
])
def test_a_cached_answer_for_another_prompt_or_schema_is_refused(tmp_path, change):
    LlmClient(FakeBackend({"events": ["fight"]}), cache_dir=tmp_path).call(request())
    # Prompt ou schéma modifié sans changer la version du prompt : l'ancienne réponse ne doit pas
    # être servie, et on ne paie pas non plus un nouvel appel en silence.
    backend = FakeBackend({"events": ["alliance"]})

    with pytest.raises(StructuredOutputError, match="ne correspond pas.*version du prompt"):
        LlmClient(backend, cache_dir=tmp_path).call(request(**change))
    assert backend.calls == 0


def test_an_unknown_task_is_reported(tmp_path):
    config = write_config(tmp_path, extraction_model="anthropic:claude-opus-5-5")

    with pytest.raises(ValueError, match="extrction_model"):
        backend_from_config("extrction", config)


@pytest.mark.parametrize("content", [
    "{not json",                                   # tronqué
    json.dumps({"prompt_sha256": "x"}),            # sans réponse
    json.dumps(["not", "an", "entry"]),            # pas un objet
])
def test_a_corrupt_cache_file_is_reported_with_its_path(tmp_path, content):
    client = LlmClient(FakeBackend({"events": ["fight"]}), cache_dir=tmp_path)
    path = client.cache_path(request())
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")

    with pytest.raises(StructuredOutputError, match=r"chapitre 93.*cache illisible.*chapter_0093\.json"):
        client.call(request())
    assert client.backend.calls == 0


def test_writing_the_cache_leaves_no_temporary_file(tmp_path):
    LlmClient(FakeBackend({"events": ["fight"]}), cache_dir=tmp_path).call(request())

    assert [p.name for p in tmp_path.rglob("*") if p.is_file()] == ["chapter_0093.json"]


def test_an_invalid_schema_is_reported_before_any_paid_call(tmp_path):
    backend = FakeBackend({"events": ["fight"]})

    with pytest.raises(StructuredOutputError, match="schéma JSON invalide"):
        LlmClient(backend, cache_dir=tmp_path).call(request(schema={"type": "objet"}))
    assert backend.calls == 0
