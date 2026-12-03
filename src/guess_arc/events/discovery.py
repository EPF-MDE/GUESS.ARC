"""Découverte automatique des Event types candidats, à relire par un humain (#118).

1. Échantillon : ~30 chapitres tirés avec une graine fixe parmi les chapitres 1 à 800, un par
   tranche de chapitres pour couvrir tous les arcs. Il est écrit dans
   reference/discovery_sample.json : l'échantillon de validation (#121) devra l'exclure.
2. Propositions : un appel LLM par chapitre lit ses Scenes numérotées et propose des Event types
   (nom, définition, orienté ou non, Scenes d'exemple).
3. Fusion : un dernier appel regroupe les propositions de tous les chapitres en types candidats.
   Chaque proposition doit tomber dans un seul groupe, sinon la fusion est refusée.
4. Sortie : data/gold/events/event_type_candidates.csv, avec pour chaque candidat le nombre de
   chapitres qui l'ont proposé, les votes orienté / non orienté et des exemples.

Tous les appels passent par le backend en cache (llm.py) : relancer ne coûte rien.

Usage :
    python -m guess_arc.events.discovery [--data-dir PATH] [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from guess_arc import paths
from guess_arc.entities.extraction import Scene
from guess_arc.entities.pipeline import CHAPTER_CONTEXT, read_chapter_contexts

from .llm import LlmClient, LlmRequest, StructuredOutputError, backend_from_config

# Toute modification du texte ou du schéma d'un prompt impose une nouvelle version (CONTEXT.md).
DISCOVERY_PROMPT_VERSION = "discovery-v1"
MERGE_PROMPT_VERSION = "discovery-merge-v1"
# La Taxonomy n'existe pas encore : c'est elle qu'on découvre.
NO_TAXONOMY = "none"
# La fusion porte sur tout l'échantillon, pas sur un chapitre : clé de cache chapter_0000.
MERGE_CHAPTER = 0

SAMPLE_PATH = paths.REFERENCE_DIR / "discovery_sample.json"
SAMPLE_SEED = 118
SAMPLE_SIZE = 30
# Bien en dessous de toute frontière train/test plausible (#114).
SAMPLE_MAX_CHAPTER = 800

CANDIDATES_FILE = "event_type_candidates.csv"

_NAME = {"type": "string"}

PROPOSAL_SCHEMA = {
    "type": "object",
    "properties": {
        "event_types": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": _NAME,
                    "definition": {"type": "string"},
                    "directed": {"type": "boolean"},
                    "scenes": {"type": "array", "items": {"type": "integer"}},
                    "example": {"type": "string"},
                },
                "required": ["name", "definition", "directed", "scenes", "example"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["event_types"],
    "additionalProperties": False,
}

MERGE_SCHEMA = {
    "type": "object",
    "properties": {
        "event_types": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": _NAME,
                    "definition": {"type": "string"},
                    "directed": {"type": "boolean"},
                    "members": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["name", "definition", "directed", "members"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["event_types"],
    "additionalProperties": False,
}

PROPOSAL_PROMPT = """\
You are designing the list of Event types for a dataset of One Piece manga chapters.

An Event is a narrative fact that happens in a chapter: an Event type plus its Participants.
Participants are named entities of the story: characters, crews, organizations, places,
objects. A model will later try to predict the Events of chapter n+1 from the chapters before
it, so Event types must be general categories that recur across the whole story (for example a
fight, an alliance, a defeat, a capture), never one-off situations ("Luffy eats meat at the
party") and never named events of the story (Buster Call, Levely: those are entities).

Each Event type is either directed (some Participants act, the Sources, on others, the Targets:
winner -> loser, betrayer -> betrayed) or undirected (all Participants play the same role).

Below are the numbered Scenes of chapter {chapter}. Propose the Event types that this chapter
shows. For each one, give:
- name: a short generic snake_case name (e.g. "fight", "recruitment");
- definition: one or two sentences that would let an annotator decide whether an Event of
  another chapter belongs to this type;
- directed: true if directed, false if undirected;
- scenes: the numbers of the Scenes where it happens;
- example: one sentence describing the Event in this chapter, naming its Participants.

Do not propose a catch-all type such as "other" or "miscellaneous". Events told in a flashback
count. Propose only types that are clearly shown, at most 12.

{scenes}
"""

MERGE_PROMPT = """\
You are designing the list of Event types for a dataset of One Piece manga chapters.
An Event is a narrative fact of a chapter: an Event type plus its Participants (named
characters, crews, organizations, places, objects). Each Event type is either directed
(Sources act on Targets) or undirected.

The Event types below were proposed independently, one chapter at a time, so many are
duplicates or near-duplicates under different names. Merge them into one list of candidate
Event types for human review:
- group the proposals that mean the same thing; keep apart those an annotator would need to
  tell apart;
- give each group a short generic snake_case name, a definition precise enough to annotate
  with, and whether it is directed;
- list in members the ids of all the proposals of the group: every id below must appear in
  exactly one group, including proposals too rare or too specific to keep (they get their own
  group; the human reviewer will drop them);
- never create a catch-all group such as "other".

Proposals (id | chapter | name | directed | definition):
{proposals}
"""


@dataclass(frozen=True)
class Proposal:
    id: str  # 'c0093.2' : chapitre et rang dans la réponse
    chapter: int
    name: str
    definition: str
    directed: bool
    scenes: tuple[int, ...]
    example: str


@dataclass(frozen=True)
class Candidate:
    """Un Event type candidat, à garder, fusionner ou écarter lors de la relecture (#119)."""
    name: str
    definition: str
    directed: bool
    chapter_count: int  # chapitres de l'échantillon qui l'ont proposé
    directed_votes: int  # propositions orientées parmi les membres
    undirected_votes: int
    chapters: tuple[int, ...]
    proposed_names: tuple[str, ...]
    examples: tuple[str, ...]


# --- Échantillon ---------------------------------------------------------------------------


def draw_sample(eligible: list[int], size: int = SAMPLE_SIZE, seed: int = SAMPLE_SEED,
                max_chapter: int = SAMPLE_MAX_CHAPTER) -> list[int]:
    """`size` chapitres ≤ max_chapter, un tiré au hasard (graine fixe) dans chacune de `size`
    tranches de même largeur : l'échantillon couvre tous les arcs de 1 à max_chapter."""
    width = math.ceil(max_chapter / size)
    rng = random.Random(seed)
    sample = []
    for start in range(1, max_chapter + 1, width):
        pool = sorted(c for c in eligible if start <= c < min(start + width, max_chapter + 1))
        if pool:
            sample.append(rng.choice(pool))
    return sample


def load_or_draw_sample(eligible: list[int], path: Path = SAMPLE_PATH) -> list[int]:
    """L'échantillon enregistré s'il existe, sinon un nouveau tirage, enregistré aussitôt."""
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        chapters = saved["chapters"]
        too_late = [c for c in chapters if c > saved["max_chapter"]]
        if too_late:
            raise ValueError(f"{path} : chapitres au-delà de {saved['max_chapter']} : {too_late}")
        missing = sorted(set(chapters) - set(eligible))
        if missing:
            raise ValueError(f"{path} : chapitres sans Scene dans chapter_context.jsonl : {missing}")
        return chapters
    chapters = draw_sample(eligible)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "seed": SAMPLE_SEED,
        "size": SAMPLE_SIZE,
        "max_chapter": SAMPLE_MAX_CHAPTER,
        "chapters": chapters,
    }, indent=2) + "\n", encoding="utf-8")
    return chapters


# --- Propositions par chapitre ---------------------------------------------------------------


def proposal_request(chapter: int, scenes: tuple[Scene, ...]) -> LlmRequest:
    text = "\n\n".join(f"Scene {s.number}: {s.text}" for s in scenes)
    return LlmRequest(
        prompt=PROPOSAL_PROMPT.format(chapter=chapter, scenes=text),
        schema=PROPOSAL_SCHEMA,
        prompt_version=DISCOVERY_PROMPT_VERSION,
        taxonomy_version=NO_TAXONOMY,
        chapter=chapter,
    )


def propose(client: LlmClient, chapter: int, scenes: tuple[Scene, ...]) -> list[Proposal]:
    output = client.call(proposal_request(chapter, scenes))
    numbers = {s.number for s in scenes}
    proposals = []
    for rank, item in enumerate(output["event_types"], start=1):
        unknown = sorted(set(item["scenes"]) - numbers)
        if unknown:
            raise StructuredOutputError(
                f"chapitre {chapter} : le type {item['name']!r} cite des Scenes inexistantes {unknown}"
            )
        proposals.append(Proposal(
            id=f"c{chapter:04d}.{rank}",
            chapter=chapter,
            name=item["name"],
            definition=item["definition"],
            directed=item["directed"],
            scenes=tuple(item["scenes"]),
            example=item["example"],
        ))
    return proposals


# --- Fusion ------------------------------------------------------------------------------------


def merge_request(proposals: list[Proposal]) -> LlmRequest:
    lines = "\n".join(
        f"{p.id} | {p.chapter} | {p.name} | {'directed' if p.directed else 'undirected'} | "
        f"{p.definition}"
        for p in proposals
    )
    return LlmRequest(
        prompt=MERGE_PROMPT.format(proposals=lines),
        schema=MERGE_SCHEMA,
        # La fusion lit les réponses du prompt de découverte : elle change avec lui.
        prompt_version=f"{MERGE_PROMPT_VERSION}.{DISCOVERY_PROMPT_VERSION}",
        taxonomy_version=NO_TAXONOMY,
        chapter=MERGE_CHAPTER,
    )


def merge(client: LlmClient, proposals: list[Proposal]) -> list[Candidate]:
    """Les types candidats, du plus souvent proposé au plus rare.

    Une proposition oubliée ou rangée dans deux groupes, ou un id inventé, est une erreur :
    les fréquences relues par l'humain seraient fausses sans qu'il le voie.
    """
    output = client.call(merge_request(proposals))
    by_id = {p.id: p for p in proposals}
    seen: dict[str, str] = {}
    candidates = []
    for group in output["event_types"]:
        members = []
        for pid in group["members"]:
            if pid not in by_id:
                raise StructuredOutputError(f"fusion : id de proposition inconnu {pid!r}")
            if pid in seen:
                raise StructuredOutputError(
                    f"fusion : {pid!r} est à la fois dans {seen[pid]!r} et {group['name']!r}"
                )
            seen[pid] = group["name"]
            members.append(by_id[pid])
        if not members:
            raise StructuredOutputError(f"fusion : le type {group['name']!r} n'a aucun membre")
        chapters = tuple(sorted({p.chapter for p in members}))
        candidates.append(Candidate(
            name=group["name"],
            definition=group["definition"],
            directed=group["directed"],
            chapter_count=len(chapters),
            directed_votes=sum(p.directed for p in members),
            undirected_votes=sum(not p.directed for p in members),
            chapters=chapters,
            proposed_names=tuple(sorted({p.name for p in members})),
            examples=tuple(f"{p.chapter}: {p.example}" for p in members[:3]),
        ))
    forgotten = sorted(set(by_id) - set(seen))
    if forgotten:
        raise StructuredOutputError(f"fusion : propositions rangées dans aucun type : {forgotten}")
    names = [c.name for c in candidates]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise StructuredOutputError(f"fusion : noms de types en double : {duplicates}")
    return sorted(candidates, key=lambda c: (-c.chapter_count, c.name))


def write_candidates(candidates: list[Candidate], path: Path) -> None:
    """Liste à relire (#119), régénérée à chaque run : ne pas l'éditer en place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig : le CSV s'ouvre avec les bons accents dans Excel.
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(Candidate.__dataclass_fields__))
        writer.writeheader()
        for c in candidates:
            row = asdict(c)
            row["chapters"] = " ".join(map(str, c.chapters))
            row["proposed_names"] = " ".join(c.proposed_names)
            row["examples"] = "\n".join(c.examples)
            writer.writerow(row)


# --- Run ---------------------------------------------------------------------------------------


def discover(client: LlmClient, scenes_by_chapter: dict[int, tuple[Scene, ...]],
             sample: list[int]) -> list[Candidate]:
    proposals = [p for chapter in sample for p in propose(client, chapter, scenes_by_chapter[chapter])]
    return merge(client, proposals)


def run(data_dir: Path = paths.DATA_DIR, dry_run: bool = False,
        sample_path: Path = SAMPLE_PATH, client: LlmClient | None = None) -> list[Candidate]:
    contexts = read_chapter_contexts(paths.gold_dir(data_dir) / "entities" / CHAPTER_CONTEXT)
    scenes = {n: c.scenes for n, c in contexts.items() if c.scenes}
    sample = load_or_draw_sample(sorted(scenes), sample_path)
    print(f"Échantillon ({len(sample)} chapitres, {sample_path}) : {sample}")
    if dry_run:
        chars = sum(len(proposal_request(c, scenes[c]).prompt) for c in sample)
        print(f"Prompts de découverte : {chars} caractères (~{chars // 4} tokens), aucun appel fait")
        return []
    if client is None:
        client = LlmClient(backend_from_config("discovery"), paths.llm_cache_dir(data_dir))
    candidates = discover(client, scenes, sample)
    out = paths.gold_dir(data_dir) / "events" / CANDIDATES_FILE
    write_candidates(candidates, out)
    print(f"{len(candidates)} Event types candidats ({client.backend.model}) : {out}")
    return candidates


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-dir", type=Path, default=paths.DATA_DIR,
                   help="racine des couches de données (défaut : data/ à la racine du repo)")
    p.add_argument("--dry-run", action="store_true",
                   help="tire ou relit l'échantillon et mesure les prompts, sans appeler le LLM")
    args = p.parse_args()
    run(args.data_dir, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
