"""Découverte automatique des Event types candidats (#118).

Aucun test ne touche le réseau : un faux backend répond aux propositions par chapitre et à la
fusion, et compte ses appels.
"""

from __future__ import annotations

import csv
import json

import pytest

from guess_arc.entities.extraction import Scene
from guess_arc.events import discovery
from guess_arc.events.discovery import (
    MERGE_SCHEMA,
    PROPOSAL_SCHEMA,
    draw_sample,
    load_or_draw_sample,
    merge,
    propose,
    write_candidates,
)
from guess_arc.events.llm import LlmClient, StructuredOutputError

SCENES = {
    93: (Scene(1, "Luffy fights Arlong."), Scene(2, "Nami joins the Straw Hat Pirates.")),
    94: (Scene(1, "Arlong Park collapses after Luffy defeats Arlong."),),
}

PROPOSALS = {
    93: {"event_types": [
        {"name": "fight", "definition": "Two sides fight.", "directed": False, "scenes": [1],
         "example": "Luffy fights Arlong."},
        {"name": "crew_joining", "definition": "Someone joins a crew.", "directed": True,
         "scenes": [2], "example": "Nami joins the Straw Hats."},
    ]},
    94: {"event_types": [
        {"name": "defeat", "definition": "A side beats another.", "directed": True, "scenes": [1],
         "example": "Luffy defeats Arlong."},
    ]},
}

MERGED = {"event_types": [
    {"name": "fight", "definition": "A fight, won or not.", "directed": True,
     "members": ["c0093.1", "c0094.1"]},
    {"name": "recruitment", "definition": "Someone joins a crew.", "directed": True,
     "members": ["c0093.2"]},
]}


class ScriptedBackend:
    """Répond aux propositions selon le chapitre cité dans le prompt, et à la fusion par `merged`."""

    model = "fake:scripted"

    def __init__(self, proposals=PROPOSALS, merged=MERGED) -> None:
        self.proposals = proposals
        self.merged = merged
        self.calls = 0

    def complete(self, prompt: str, schema: dict) -> str:
        self.calls += 1
        if schema is MERGE_SCHEMA:
            return json.dumps(self.merged)
        assert schema is PROPOSAL_SCHEMA
        chapter = next(n for n in self.proposals if f"chapter {n}." in prompt)
        return json.dumps(self.proposals[chapter])


def client(tmp_path, **kwargs) -> LlmClient:
    return LlmClient(ScriptedBackend(**kwargs), cache_dir=tmp_path / "llm")


# --- Échantillon ---------------------------------------------------------------------------


def test_the_sample_is_reproducible_and_stays_below_chapter_800():
    eligible = list(range(1, 1194))
    sample = draw_sample(eligible)
    assert sample == draw_sample(eligible)
    assert len(sample) == 30
    assert max(sample) <= 800
    assert sample == sorted(set(sample))


def test_the_sample_covers_every_slice_of_chapters():
    sample = draw_sample(list(range(1, 1194)))
    # 30 tranches de 27 chapitres : un chapitre dans chacune.
    assert [(c - 1) // 27 for c in sample] == list(range(30))


def test_a_drawn_sample_is_saved_then_read_back(tmp_path):
    path = tmp_path / "discovery_sample.json"
    drawn = load_or_draw_sample(list(range(1, 1194)), path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["chapters"] == drawn and saved["seed"] == discovery.SAMPLE_SEED
    # Le fichier fait foi : un autre ensemble de chapitres éligibles ne change pas l'échantillon.
    assert load_or_draw_sample(list(range(1, 2000)), path) == drawn


def test_a_saved_sample_with_a_chapter_without_scenes_is_refused(tmp_path):
    path = tmp_path / "discovery_sample.json"
    path.write_text(json.dumps({"max_chapter": 800, "chapters": [5, 6]}), encoding="utf-8")
    with pytest.raises(ValueError, match=r"\[6\]"):
        load_or_draw_sample([5], path)


def test_a_saved_sample_beyond_its_max_chapter_is_refused(tmp_path):
    path = tmp_path / "discovery_sample.json"
    path.write_text(json.dumps({"max_chapter": 800, "chapters": [5, 900]}), encoding="utf-8")
    with pytest.raises(ValueError, match="900"):
        load_or_draw_sample([5, 900], path)


def test_the_committed_sample_is_below_chapter_800():
    saved = json.loads(discovery.SAMPLE_PATH.read_text(encoding="utf-8"))
    assert saved["max_chapter"] == 800
    assert len(saved["chapters"]) == 30 and max(saved["chapters"]) <= 800
    assert saved["chapters"] == draw_sample(list(range(1, 801)))


# --- Propositions ------------------------------------------------------------------------------


def test_the_prompt_numbers_the_scenes_and_is_versioned():
    request = discovery.proposal_request(93, SCENES[93])
    assert "Scene 1: Luffy fights Arlong." in request.prompt
    assert "Scene 2: Nami joins" in request.prompt
    assert (request.prompt_version, request.taxonomy_version, request.chapter) == (
        "discovery-v1", "none", 93)


def test_proposals_keep_their_chapter_and_an_id(tmp_path):
    proposals = propose(client(tmp_path), 93, SCENES[93])
    assert [(p.id, p.name, p.directed, p.scenes) for p in proposals] == [
        ("c0093.1", "fight", False, (1,)),
        ("c0093.2", "crew_joining", True, (2,)),
    ]


def test_a_proposal_citing_a_missing_scene_is_an_error(tmp_path):
    bad = {94: {"event_types": [dict(PROPOSALS[94]["event_types"][0], scenes=[1, 7])]}}
    with pytest.raises(StructuredOutputError, match=r"\[7\]"):
        propose(client(tmp_path, proposals=bad), 94, SCENES[94])


# --- Fusion ------------------------------------------------------------------------------------


def proposals_of(llm: LlmClient):
    return [p for n in (93, 94) for p in propose(llm, n, SCENES[n])]


def test_merged_candidates_count_chapters_votes_and_examples(tmp_path):
    llm = client(tmp_path)
    fight, recruitment = merge(llm, proposals_of(llm))
    assert (fight.name, fight.chapter_count, fight.chapters) == ("fight", 2, (93, 94))
    assert (fight.directed, fight.directed_votes, fight.undirected_votes) == (True, 1, 1)
    assert fight.proposed_names == ("defeat", "fight")
    assert fight.examples == ("93: Luffy fights Arlong.", "94: Luffy defeats Arlong.")
    assert (recruitment.name, recruitment.chapter_count) == ("recruitment", 1)


@pytest.mark.parametrize("merged, message", [
    ({"event_types": [dict(MERGED["event_types"][0])]}, "aucun type"),
    ({"event_types": [dict(MERGED["event_types"][0]),
                      dict(MERGED["event_types"][1], members=["c0093.2", "c0094.1"])]},
     "à la fois"),
    ({"event_types": [dict(MERGED["event_types"][0]),
                      dict(MERGED["event_types"][1], members=["c0093.2", "c0099.1"])]},
     "inconnu"),
    ({"event_types": [dict(MERGED["event_types"][0]),
                      dict(MERGED["event_types"][1], name="fight")]}, "double"),
    ({"event_types": MERGED["event_types"] + [
        {"name": "empty", "definition": ".", "directed": False, "members": []}]}, "aucun membre"),
])
def test_a_merge_that_loses_or_invents_proposals_is_an_error(tmp_path, merged, message):
    llm = client(tmp_path, merged=merged)
    with pytest.raises(StructuredOutputError, match=message):
        merge(llm, proposals_of(llm))


def test_the_merge_prompt_version_follows_the_discovery_prompt_version(tmp_path):
    llm = client(tmp_path)
    request = discovery.merge_request(proposals_of(llm))
    assert request.prompt_version == "discovery-merge-v1.discovery-v1"
    assert request.chapter == 0
    assert "c0094.1 | 94 | defeat | directed | A side beats another." in request.prompt


# --- Run complet --------------------------------------------------------------------------------


def write_chapter_context(data_dir):
    path = data_dir / "gold" / "entities" / "chapter_context.jsonl"
    path.parent.mkdir(parents=True)
    with path.open("w", encoding="utf-8") as fh:
        for n, scenes in SCENES.items():
            row = {"chapter": n, "scenes": [{"number": s.number, "text": s.text} for s in scenes],
                   "participants": []}
            fh.write(json.dumps(row) + "\n")


def test_a_run_writes_reviewable_candidates_and_a_rerun_makes_no_call(tmp_path):
    write_chapter_context(tmp_path)
    sample_path = tmp_path / "discovery_sample.json"
    sample_path.write_text(json.dumps({"max_chapter": 800, "chapters": [93, 94]}), encoding="utf-8")
    llm = client(tmp_path)

    discovery.run(tmp_path, sample_path=sample_path, client=llm)
    assert llm.backend.calls == 3  # deux chapitres, une fusion

    out = tmp_path / "gold" / "events" / "event_type_candidates.csv"
    with out.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert [r["name"] for r in rows] == ["fight", "recruitment"]
    assert rows[0]["chapters"] == "93 94"
    assert rows[0]["examples"].splitlines() == ["93: Luffy fights Arlong.", "94: Luffy defeats Arlong."]
    assert set(rows[0]) == {"name", "definition", "directed", "chapter_count", "directed_votes",
                            "undirected_votes", "chapters", "proposed_names", "examples"}

    discovery.run(tmp_path, sample_path=sample_path, client=llm)
    assert llm.backend.calls == 3


def test_a_dry_run_makes_no_call(tmp_path):
    write_chapter_context(tmp_path)
    sample_path = tmp_path / "discovery_sample.json"
    sample_path.write_text(json.dumps({"max_chapter": 800, "chapters": [93]}), encoding="utf-8")
    llm = client(tmp_path)
    assert discovery.run(tmp_path, dry_run=True, sample_path=sample_path, client=llm) == []
    assert llm.backend.calls == 0


def test_write_candidates_needs_no_existing_folder(tmp_path):
    write_candidates([], tmp_path / "a" / "b.csv")
    assert (tmp_path / "a" / "b.csv").exists()
