"""Backend LLM partagé par la découverte des Event types et l'extraction des Events.

- Le modèle ('fournisseur:nom') est un réglage de configs/events.json, un par tâche ; ajouter un
  fournisseur, c'est ajouter un adaptateur à PROVIDERS, sans toucher aux appelants.
- Un appel = un prompt + un schéma JSON ; la réponse est validée contre le schéma, sinon
  StructuredOutputError (jamais acceptée en silence, jamais mise en cache).
- Température 0 partout où le fournisseur l'accepte (voir AnthropicBackend pour l'exception).
- Cache des réponses par (modèle, réglages de la requête, Prompt version, version de la
  Taxonomy, chapitre) dans data/bronze/llm/ : un second run identique ne fait aucun appel réseau. Chaque réponse garde
  l'empreinte du prompt et du schéma : si l'un change sans nouvelle Prompt version, la réponse
  en cache est refusée au lieu d'être servie.
- FakeBackend : réponses écrites d'avance, pour les tests.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import jsonschema

from guess_arc import paths

EVENTS_CONFIG = paths.CONFIG_DIR / "events.json"


class StructuredOutputError(ValueError):
    """Réponse inutilisable : pas du JSON, hors schéma, inachevée, ou en cache pour un autre
    prompt ou schéma que ceux de la requête."""


# Chaque partie de la clé devient un dossier du cache : lettres, chiffres, '.', '_' et '-' seulement.
_SAFE_PART = re.compile(r"[A-Za-z0-9._-]+")


def split_model(model: str) -> tuple[str, str]:
    """'anthropic:claude-opus-5-5' -> ('anthropic', 'claude-opus-5-5')."""
    provider, sep, name = model.partition(":")
    if not sep or not provider or not name:
        raise ValueError(f"modèle {model!r} : à écrire 'fournisseur:nom-du-modèle'")
    return provider, name


@dataclass(frozen=True)
class LlmRequest:
    prompt: str
    schema: dict
    prompt_version: str
    taxonomy_version: str
    chapter: int

    def fingerprint(self) -> str:
        """Empreinte SHA-256 du prompt et du schéma, pour vérifier qu'une réponse en cache est la leur."""
        payload = json.dumps({"prompt": self.prompt, "schema": self.schema},
                             sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class Backend(Protocol):
    """Un adaptateur par fournisseur. Contrat : température 0 quand l'API l'accepte.

    Facultatif : `settings`, les réglages de la requête qui changent les réponses (effort,
    max_tokens…) ; ils entrent dans la clé du cache. `supports_effort = True` si le
    constructeur accepte `effort=` : sinon un `{tâche}_effort` dans la config est refusé.
    """

    model: str  # 'fournisseur:nom', p. ex. 'anthropic:claude-opus-5-5'

    def complete(self, prompt: str, schema: dict) -> str:
        """Le texte JSON de la réponse ; StructuredOutputError si elle est inachevée."""
        ...


class FakeBackend:
    """Renvoie toujours `response` et compte ses appels : aucun test ne touche le réseau."""

    def __init__(self, response, model: str = "fake:canned") -> None:
        self.model = model
        self._response = response
        self.calls = 0

    def complete(self, prompt: str, schema: dict) -> str:
        self.calls += 1
        # Une chaîne passe telle quelle : c'est ainsi qu'on simule une réponse qui n'est pas du JSON.
        if isinstance(self._response, str):
            return self._response
        return json.dumps(self._response)


class LlmClient:
    def __init__(self, backend: Backend, cache_dir: Path | None = None) -> None:
        self.backend = backend
        self.cache_dir = cache_dir if cache_dir is not None else paths.llm_cache_dir()

    def call(self, request: LlmRequest) -> dict:
        """La sortie structurée validée, depuis le cache si cette clé a déjà été appelée."""
        path = self.cache_path(request)
        if path.exists():
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
                response = entry["response"]
            except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError) as exc:
                raise StructuredOutputError(
                    f"{self._where(request)} : fichier de cache illisible {path} ({exc!r}) ; "
                    f"le déplacer hors de data/bronze/llm/ pour refaire l'appel"
                ) from exc
            if entry.get("prompt_sha256") != request.fingerprint():
                # Ni servie (elle répond à un autre prompt) ni remplacée (le cache est append-only).
                raise StructuredOutputError(
                    f"{self._where(request)} : la réponse en cache {path} ne correspond pas au "
                    f"prompt ou au schéma actuels ; changer la version du prompt "
                    f"({request.prompt_version!r}) après toute modification du prompt ou du schéma"
                )
            return response
        output = self._complete_and_validate(request)
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "model": self.backend.model,
            "settings": _settings(self.backend),
            "prompt_version": request.prompt_version,
            "taxonomy_version": request.taxonomy_version,
            "chapter": request.chapter,
            "prompt_sha256": request.fingerprint(),
            "response": output,
        }
        # Écrit à côté puis renommé : un run interrompu ne laisse pas de fichier tronqué en cache.
        # Nom temporaire unique : deux runs qui écrivent la même clé ne se marchent pas dessus.
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.stem + ".", suffix=".tmp")
        try:
            with open(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, indent=2))
            Path(tmp).replace(path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return output

    def cache_path(self, request: LlmRequest) -> Path:
        """Un fichier par clé (modèle, réglages, version du prompt, version de la taxonomie,
        chapitre)."""
        provider, name = split_model(self.backend.model)
        parts = [provider, name, _settings_part(self.backend), request.prompt_version,
                 request.taxonomy_version]
        for part in parts:
            if not _SAFE_PART.fullmatch(part) or part.strip(".") == "":
                raise ValueError(f"partie de la clé du cache {part!r} : pas un nom de dossier sûr")
        return self.cache_dir.joinpath(*parts, f"chapter_{request.chapter:04d}.json")

    def _where(self, request: LlmRequest) -> str:
        return f"{self.backend.model}, chapitre {request.chapter}"

    def _complete_and_validate(self, request: LlmRequest) -> dict:
        where = self._where(request)
        try:
            # Avant l'appel payant : un schéma mal écrit ne doit rien coûter.
            jsonschema.validators.validator_for(request.schema).check_schema(request.schema)
        except jsonschema.SchemaError as exc:
            raise StructuredOutputError(f"{where} : schéma JSON invalide ({exc.message})") from exc
        try:
            raw = self.backend.complete(request.prompt, request.schema)
        except StructuredOutputError as exc:
            raise StructuredOutputError(f"{where} : {exc}") from exc
        try:
            output = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise StructuredOutputError(f"{where} : la réponse n'est pas du JSON ({exc})") from exc
        try:
            jsonschema.validate(output, request.schema)
        except jsonschema.ValidationError as exc:
            raise StructuredOutputError(
                f"{where} : la réponse ne respecte pas le schéma ({exc.message})"
            ) from exc
        return output


class AnthropicBackend:
    """Claude via le SDK officiel ; la clé vient de l'environnement (ANTHROPIC_API_KEY).

    Pas de `temperature` : depuis la version d'API 2026-10-21, l'API Anthropic refuse tout
    paramètre d'échantillonnage (erreur 400), sur tous les modèles. La reproductibilité vient
    du cache de LlmClient. Aucun repli (*fallback*) vers un autre modèle n'est demandé : la
    réponse doit venir du modèle nommé dans la clé du cache.

    `effort` (low … max) règle la profondeur de réflexion ; sans lui, l'API applique le défaut
    du modèle (medium sur Claude Opus 5.5). La réflexion compte dans `max_tokens` : la limite
    est haute (64000, la valeur conseillée en streaming) pour qu'un effort élevé ne coupe pas
    la réponse ; seuls les tokens produits sont facturés. Au-delà d'environ 21k, le SDK refuse
    les requêtes sans streaming, d'où `messages.stream`. Effort et limite changent les
    réponses : ils forment les `settings`, une partie de la clé du cache.
    """

    MAX_TOKENS = 64000
    EFFORTS = ("low", "medium", "high", "xhigh", "max")
    supports_effort = True

    def __init__(self, model_name: str, client=None, effort: str | None = None) -> None:
        if effort is not None and effort not in self.EFFORTS:
            raise ValueError(f"effort {effort!r} inconnu ; valeurs possibles : {list(self.EFFORTS)}")
        self.model = f"anthropic:{model_name}"
        self.model_name = model_name
        self.effort = effort
        self.settings = {"max_tokens": self.MAX_TOKENS}
        if effort:
            self.settings["effort"] = effort
        self._client = client

    def complete(self, prompt: str, schema: dict) -> str:
        if self._client is None:
            import anthropic  # ici seulement : construire le backend ne demande pas de clé

            self._client = anthropic.Anthropic()
        output_config = {"format": {"type": "json_schema", "schema": schema}}
        if self.effort:
            output_config["effort"] = self.effort
        with self._client.messages.stream(
            model=self.model_name,
            max_tokens=self.MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
            output_config=output_config,
        ) as stream:
            message = stream.get_final_message()
        if message.stop_reason != "end_turn":
            raise StructuredOutputError(f"réponse interrompue (stop_reason {message.stop_reason!r})")
        # Le texte peut être réparti sur plusieurs blocs : les garder tous.
        texts = [block.text for block in message.content if block.type == "text"]
        if not texts:
            raise StructuredOutputError("la réponse ne contient aucun bloc de texte")
        return "".join(texts)


# Un fournisseur de plus = un adaptateur de plus ici, sans toucher aux appelants.
PROVIDERS = {"anthropic": AnthropicBackend}


def backend_from_config(task: str, config_path: Path = EVENTS_CONFIG) -> Backend:
    """Le backend du modèle que la config donne à `task` ('discovery' ou 'extraction'), avec
    l'effort `{task}_effort` s'il est réglé."""
    config = json.loads(config_path.read_text(encoding="utf-8"))
    key = f"{task}_model"
    if key not in config:
        raise ValueError(f"{config_path} n'a pas de réglage {key!r} ; réglages présents : {sorted(config)}")
    if not isinstance(config[key], str) or not config[key].strip():
        # Pas de modèle par défaut : un run sur tout le corpus coûte cher, le choix doit être explicite.
        raise ValueError(
            f"{key} est vide dans {config_path} : y mettre le modèle choisi, au format "
            f"'fournisseur:nom-du-modèle', par exemple 'anthropic:claude-opus-5-5' (voir le README)"
        )
    provider, name = split_model(config[key])
    if provider not in PROVIDERS:
        raise ValueError(f"fournisseur LLM inconnu {provider!r} ; fournisseurs connus : {sorted(PROVIDERS)}")
    effort = config.get(f"{task}_effort")
    if not effort:
        return PROVIDERS[provider](name)
    if not getattr(PROVIDERS[provider], "supports_effort", False):
        raise ValueError(
            f"{task}_effort est réglé dans {config_path}, mais le fournisseur {provider!r} "
            f"n'accepte pas d'effort : retirer ce réglage"
        )
    return PROVIDERS[provider](name, effort=effort)


def _settings(backend: Backend) -> dict:
    return dict(getattr(backend, "settings", None) or {})


def _settings_part(backend: Backend) -> str:
    """{'effort': 'high', 'max_tokens': 64000} -> 'effort-high_maxtokens-64000' ; sans réglage : 'default'."""
    settings = _settings(backend)
    if not settings:
        return "default"
    return "_".join(f"{key.replace('_', '')}-{value}" for key, value in sorted(settings.items()))
