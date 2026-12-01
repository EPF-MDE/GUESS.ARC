"""Trace de la Vectorisation d'un chapitre pour front/pipeline.html.

Exécute le vrai code de guess_arc.vectorisation sur un chapitre (scènes, chunks,
vecteurs, Chapter embedding), puis vectorise tout le corpus pour la carte et les
plus proches voisins. Écrit front/data/vec_<n>.json. Environ 15 min sur CPU.

Nécessite guess_arc.vectorisation (branche dataset/vectorisation tant qu'elle
n'est pas mergée) et le bronze en local (data/bronze/chapters.jsonl).

    python scripts/front/vec_trace.py --chapter 1
"""

import argparse
import json
import time

import numpy as np

from guess_arc import paths
from guess_arc.ingestion.parser import parse_chapter

try:
    from guess_arc.vectorisation.pipeline import POOLING, chapter_embedding, chunks, scenes
    from guess_arc.vectorisation.sentence_encoder import SentenceTransformerEncoder
except ImportError as exc:
    raise SystemExit(
        "guess_arc.vectorisation introuvable : lance ce script depuis une branche qui "
        f"contient la vectorisation (dataset/vectorisation tant qu'elle n'est pas mergée). ({exc})"
    )

OUT_DIR = paths.REPO_ROOT / "front" / "data"
MODEL = "BAAI/bge-small-en-v1.5"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--chapter", type=int, default=1)
    ap.add_argument("--model", default=MODEL)
    args = ap.parse_args()
    focus = args.chapter
    enc = SentenceTransformerEncoder(args.model)

    chapters = {}
    with open(paths.bronze_dir() / "chapters.jsonl", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            chapters[r["number"]] = parse_chapter(r["number"], r["wikitext"], r["revid"], r["timestamp"])

    c = chapters[focus]
    scene_texts = scenes(c.long_summary)
    steps = [
        {"scene": i, "chunk": j, "text": ch, "tokens": enc.count_tokens(ch)}
        for i, s in enumerate(scene_texts)
        for j, ch in enumerate(chunks(s, enc))
    ]
    t0 = time.perf_counter()
    vecs = np.asarray(enc.encode([s["text"] for s in steps]), dtype=np.float64)
    encode_ms = (time.perf_counter() - t0) * 1000
    weights = np.array([s["tokens"] for s in steps], float)
    pooled = weights @ vecs / weights.sum()
    final = (pooled / np.linalg.norm(pooled)).astype(np.float32)
    # Le calcul pas à pas doit retomber sur le vrai Chapter embedding.
    assert np.allclose(final, chapter_embedding(scene_texts, enc), atol=1e-5)
    for s, v in zip(steps, vecs):
        s["vector"] = [round(float(x), 4) for x in v]
        s["weight"] = round(s["tokens"] / weights.sum(), 4)
        s["cos_final"] = round(float(v @ final / np.linalg.norm(v)), 4)

    nums, embs, arcs = [], [], []
    for n in sorted(chapters):
        ch = chapters[n]
        if ch.complete and ch.long_summary.strip():
            nums.append(n)
            arcs.append(ch.arc or "Unknown")
            embs.append(chapter_embedding(scenes(ch.long_summary), enc))
    E = np.stack(embs)
    X = E - E.mean(0)
    _, _, vt = np.linalg.svd(X, full_matrices=False)
    proj = X @ vt[:2].T
    sims = E @ final
    neighbours = [
        {"chapter": nums[k], "title": chapters[nums[k]].title, "arc": arcs[k], "cos": round(float(sims[k]), 4)}
        for k in np.argsort(-sims) if nums[k] != focus
    ][:6]

    out = {
        "model": enc.model_name, "dim": int(final.shape[0]), "max_tokens": enc.max_tokens, "pooling": POOLING,
        "chapter": focus, "title": c.title, "arc": c.arc, "revision_id": c.revision_id,
        "scenes": scene_texts, "chunks": steps, "encode_ms": round(encode_ms),
        "embedding": [round(float(x), 4) for x in final],
        "neighbours": neighbours,
        "map": [{"c": n, "a": a, "x": round(float(p[0]), 4), "y": round(float(p[1]), 4)} for n, a, p in zip(nums, arcs, proj)],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"vec_{focus}.json"
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"{path} : {len(scene_texts)} scènes, {len(steps)} chunks, {len(nums)} chapitres sur la carte")


if __name__ == "__main__":
    main()
