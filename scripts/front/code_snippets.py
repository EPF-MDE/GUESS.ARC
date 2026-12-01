"""Extraits de code affichés à côté des animations de front/pipeline.html.

Lit chaque fichier dans la branche où vit le code (`git show <ref>:<path>`),
quelle que soit la branche courante, et écrit front/data/code.json.

    python scripts/front/code_snippets.py
"""

import json
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "front" / "data" / "code.json"

# clé -> (branche, fichier, première ligne contenant..., dernière ligne contenant...[, lignes en plus])
# Une dernière ligne à None prend la fonction entière (jusqu'à la prochaine ligne
# non indentée).
SNIPPETS = {
    "ing_fetch": ("main", "src/guess_arc/ingestion/wiki_client.py", "def fetch_batch(", None),
    "ing_loop": ("main", "src/guess_arc/ingestion/pipeline.py", 'if page.get("missing")', "state[str(num)] ="),
    "ing_parse": ("main", "src/guess_arc/ingestion/parser.py", "def parse_chapter(", None),
    "ing_silver": ("main", "src/guess_arc/ingestion/silver.py", "def write_markdown(", None),
    "vec": ("dataset/vectorisation", "src/guess_arc/vectorisation/pipeline.py", "def scenes(", "return (pooled / norm)"),
    "ent_mentions": ("extraction/entities", "src/guess_arc/entities/extraction.py", "def _scenes(", "if (target := resolve(m.group(1))) is not None", 1),
    "ent_alias": ("extraction/entities", "src/guess_arc/entities/extraction.py", "def _alias_matches(", "return matches"),
    "ent_registry": ("extraction/entities", "src/guess_arc/entities/extraction.py", "for d in reference.disguises:  # les Disguises", "scenes_per_chapter="),
}


def source(branch: str, path: str) -> list[str]:
    # origin d'abord : la branche locale peut être en retard (main en particulier).
    for ref in (f"origin/{branch}", branch):
        r = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=REPO, capture_output=True, text=True, encoding="utf-8")
        if r.returncode == 0:
            return r.stdout.splitlines()
    raise SystemExit(f"{path} introuvable sur origin/{branch} ni {branch} (git fetch ?)")


def snippet(branch: str, path: str, first: str, last: str | None, extra: int = 0) -> dict:
    lines = source(branch, path)
    start = next(i for i, l in enumerate(lines) if first in l)
    if last is None:
        end = next((i for i in range(start + 1, len(lines)) if lines[i] and not lines[i][0].isspace()), len(lines))
        while end > start and not lines[end - 1].strip():
            end -= 1
    else:
        end = next(i for i in range(start, len(lines)) if last in lines[i]) + 1 + extra
    # ing_loop vit au fond d'une boucle : on retire l'indentation commune.
    indent = min(len(l) - len(l.lstrip()) for l in lines[start:end] if l.strip())
    return {"path": path, "branch": branch, "start": start + 1, "lines": [l[indent:] for l in lines[start:end]]}


def main() -> None:
    code = {key: snippet(*spec) for key, spec in SNIPPETS.items()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(code, ensure_ascii=False), encoding="utf-8")
    for key, s in code.items():
        print(f"{key:13} {s['branch']:22} {s['path']}:{s['start']} ({len(s['lines'])} lignes)")


if __name__ == "__main__":
    main()
