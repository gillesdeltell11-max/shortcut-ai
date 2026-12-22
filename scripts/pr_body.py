"""Construit le message de la demande de validation (aperçu des images + légende)."""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
dossier, branche = pathlib.Path(sys.argv[1]), sys.argv[2]
post = json.loads((ROOT / dossier / "post.json").read_text(encoding="utf-8"))
depot = os.environ["GITHUB_REPOSITORY"]
base = f"https://raw.githubusercontent.com/{depot}/{branche}/{dossier.as_posix()}"

print("## Aperçu du carrousel\n")
for img in post["images"]:
    print(f"![{img}]({base}/{img})\n")
if post.get("reel"):
    print(f"🎬 **Reel (vidéo)** : [regarder la vidéo]({base}/{post['reel']})\n")
print("## Légende\n")
print("```\n" + post["legende_finale"] + "\n```\n")
if post.get("source_lien"):
    print(f"**Vérifier la source :** {post['source_lien']}\n")
print("---\n✅ **Publier** : bouton *Merge pull request*.  \n"
      "❌ **Refuser** : bouton *Close pull request* (rien n'est publié).  \n"
      "✏️ **Corriger un texte** : modifier `post.json` dans cette branche, "
      "les images et la légende se mettent à jour toutes seules en 2 minutes.")
