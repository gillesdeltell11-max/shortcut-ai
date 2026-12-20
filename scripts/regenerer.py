"""Après une correction manuelle de post.json : recalcule la légende finale et refait les images."""
import json
import pathlib
import sys

from generate import legende_finale
from render import render

ROOT = pathlib.Path(__file__).resolve().parent.parent
for f in sorted((ROOT / "posts").glob("*/post.json")):
    post = json.loads(f.read_text(encoding="utf-8"))
    if post.get("publie"):
        continue
    post["legende_finale"] = legende_finale(post)
    f.write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    render(f.parent)
