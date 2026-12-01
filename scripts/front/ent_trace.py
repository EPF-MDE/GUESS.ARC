"""Trace de l'Ingestion et de l'Extraction des entités d'un chapitre pour front/pipeline.html.

Reparse le chapitre depuis le bronze (wikitext -> silver), puis lance le vrai
extract_entities de guess_arc.entities sur tout le corpus en écoutant, pour le
chapitre choisi, la résolution de chaque lien et l'Alias match. Registry(t) vient
de Extraction.registry_at(t). Écrit front/data/ent_<n>.json.

Suit l'API de la branche extraction/entities. Nécessite le bronze en local
(data/bronze/chapters.jsonl).

    python scripts/front/ent_trace.py --chapter 1
"""

import argparse
import inspect
import json
from pathlib import Path

from guess_arc import paths
from guess_arc.ingestion.parser import parse_chapter
from guess_arc.ingestion.silver import render_markdown

try:
    from guess_arc.entities import extraction as X
    from guess_arc.entities.pipeline import load_reference

    if list(inspect.signature(X._mentions).parameters) != ["scene", "resolve", "common_words"]:
        raise AttributeError(f"_mentions{inspect.signature(X._mentions)}")
    X.Extraction.registry_at  # noqa: B018
except (ImportError, AttributeError) as exc:
    raise SystemExit(
        "Ce script suit l'API de guess_arc.entities de la branche extraction/entities : "
        f"lance-le avec ce code. ({exc})"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--chapter", type=int, default=1)
    ap.add_argument("--data-dir", type=Path, default=paths.DATA_DIR, help="dossier qui contient bronze/")
    ap.add_argument("--out-dir", type=Path, default=paths.REPO_ROOT / "front" / "data")
    args = ap.parse_args()
    focus = args.chapter

    with open(paths.bronze_dir(args.data_dir) / "chapters.jsonl", encoding="utf-8") as fh:
        chapters = [json.loads(line) for line in fh]
    rec = next(r for r in chapters if r["number"] == focus)
    ch = parse_chapter(focus, rec["wikitext"], rec["revid"], rec["timestamp"])

    # On écoute le vrai pipeline : la cible de chaque lien, dans l'ordre du texte,
    # et l'Alias match du chapitre.
    scenes, matches = [], []
    real_mentions, real_alias_matches = X._mentions, X._alias_matches

    def mentions(scene, resolve, common_words):
        if scene.chapter != focus:
            return real_mentions(scene, resolve, common_words)
        targets = []

        def listening(target):
            found = resolve(target)
            targets.append(found.canonical_name if found else None)
            return found

        out = real_mentions(scene, listening, common_words)
        scenes.append((scene.wikitext, targets))
        return out

    def alias_matches(chapter, chapter_scenes, linked, alias_first_use):
        out = real_alias_matches(chapter, chapter_scenes, linked, alias_first_use)
        if chapter == focus:
            matches.extend(out)
        return out

    X._mentions, X._alias_matches = mentions, alias_matches
    try:
        extraction = X.extract_entities(chapters, load_reference())
    finally:
        X._mentions, X._alias_matches = real_mentions, real_alias_matches

    registry = sorted(extraction.registry_at(focus), key=lambda r: (r.entity_type, r.canonical_name))
    by_name = {r.canonical_name: r.canonical_name for r in registry}
    for r in registry:
        for a in r.aliases:
            by_name.setdefault(a, r.canonical_name)

    scene_out = []
    for text, targets in scenes:
        segs, pos = [], 0
        for m, target in zip(X.LINK_RE.finditer(text), targets):
            if m.start() > pos:
                segs.append({"t": text[pos:m.start()]})
            shown = m.group(2) or m.group(1)
            # Après résolution (redirections, Disguises), le lien peut désigner une
            # Entity sous un autre nom : on la retrouve par son nom ou un Alias.
            name = by_name.get(target) or by_name.get(shown) or target
            segs.append({"t": shown, "e": name, "src": "link"} if target else {"t": shown})
            pos = m.end()
        segs.append({"t": text[pos:]})
        scene_out.append(segs)

    out = {
        "chapter": focus, "title": ch.title, "arc": ch.arc, "revid": rec["revid"], "timestamp": rec["timestamp"],
        "wikitext": rec["wikitext"], "silver": render_markdown(ch), "complete": ch.complete,
        "scenes": scene_out,
        "alias_matches": [{"entity": m.canonical_name, "surface": m.surface} for m in matches],
        "registry": [{"name": r.canonical_name, "type": r.entity_type, "aliases": list(r.aliases)} for r in registry],
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = args.out_dir / f"ent_{focus}.json"
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"{path} : {len(scenes)} scènes, {len(matches)} Alias match, {len(registry)} entités dans Registry({focus})")


if __name__ == "__main__":
    main()
