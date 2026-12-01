"""Trace de l'Ingestion et de l'Extraction des entités d'un chapitre pour front/pipeline.html.

Reparse le chapitre depuis le bronze (wikitext -> silver), repère ses Mentions
(liens du wiki et Alias match) avec le vrai code de guess_arc.entities, et lit
Registry(t) dans data/gold/registry.jsonl. Écrit front/data/ent_<n>.json.

Nécessite le bronze et le registry en local (python -m guess_arc.entities), et
l'API de guess_arc.entities de la branche exctraction/entities (celle de main
diffère : _mentions y prend un resolve).

    python scripts/front/ent_trace.py --chapter 1
"""

import argparse
import inspect
import json

from guess_arc import paths
from guess_arc.ingestion.parser import parse_chapter
from guess_arc.ingestion.silver import render_markdown

try:
    from guess_arc.entities import extraction as X
    from guess_arc.entities.pipeline import load_reference

    for _name in ("_scenes", "_mentions", "_alias_first_use", "_alias_matches", "_canonical_name", "LINK_RE", "section"):
        getattr(X, _name)
    # Écrit pour l'API de exctraction/entities : _mentions(scene, common_words).
    if list(inspect.signature(X._mentions).parameters) != ["scene", "common_words"]:
        raise AttributeError(f"_mentions{inspect.signature(X._mentions)}")
except (ImportError, AttributeError) as exc:
    raise SystemExit(
        "Ce script suit l'API de guess_arc.entities de la branche exctraction/entities : "
        f"lance-le depuis cette branche. ({exc})"
    )

OUT_DIR = paths.REPO_ROOT / "front" / "data"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--chapter", type=int, default=1)
    focus = ap.parse_args().chapter

    with open(paths.bronze_dir() / "chapters.jsonl", encoding="utf-8") as fh:
        rec = next(r for r in map(json.loads, fh) if r["number"] == focus)
    ch = parse_chapter(focus, rec["wikitext"], rec["revid"], rec["timestamp"])

    ref = load_reference()
    scenes = X._scenes(focus, X.section(rec["wikitext"], "Long Summary"))
    scene_out, linked = [], []
    for s in scenes:
        segs, pos = [], 0
        for m in X.LINK_RE.finditer(s.wikitext):
            name = X._canonical_name(m.group(1))
            if m.start() > pos:
                segs.append({"t": s.wikitext[pos:m.start()]})
            shown = m.group(2) or m.group(1)
            segs.append({"t": shown, "e": name, "src": "link"} if name else {"t": shown})
            pos = m.end()
        segs.append({"t": s.wikitext[pos:]})
        scene_out.append(segs)
        linked += X._mentions(s, ref.common_words)
    matches = X._alias_matches(focus, scenes, linked, X._alias_first_use(linked))

    with open(paths.gold_dir() / "registry.jsonl", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    at_t = {}
    for r in rows:
        if r["valid_from"] <= focus and (r["valid_to"] is None or focus <= r["valid_to"]):
            at_t[r["canonical_name"]] = r
    registry = sorted(at_t.values(), key=lambda r: (r["entity_type"], r["canonical_name"]))

    out = {
        "chapter": focus, "title": ch.title, "arc": ch.arc, "revid": rec["revid"], "timestamp": rec["timestamp"],
        "wikitext": rec["wikitext"], "silver": render_markdown(ch), "complete": ch.complete,
        "scenes": scene_out,
        "alias_matches": [{"entity": m.canonical_name, "surface": m.surface} for m in matches],
        "registry": [{"name": r["canonical_name"], "type": r["entity_type"], "aliases": r["aliases"]} for r in registry],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"ent_{focus}.json"
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"{path} : {len(scenes)} scènes, {len(matches)} Alias match, {len(registry)} entités dans Registry({focus})")


if __name__ == "__main__":
    main()
