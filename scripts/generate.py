"""Veille RSS + rédaction du carrousel du jour par l'IA, puis création des images.

Écrit le dossier posts/AAAA-MM-JJ/ (post.json + slide-N.jpg)
et son chemin dans le fichier .post_du_jour (lu par l'automatisation GitHub).
"""
import calendar
import datetime
import json
import os
import pathlib
import random
import re
import sys
import time

import anthropic
import feedparser
import yaml

from render import render

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
HIST = ROOT / "data" / "historique.json"

REGLES = """Tu rédiges les carrousels Instagram du compte « {nom} » : vulgarisation des outils d'IA
et de la productivité, pour un public francophone non spécialiste (salariés, indépendants, étudiants).

Règles impératives :
- Français clair, vouvoiement, phrases courtes. Aucun jargon non expliqué.
- Tu n'affirmes QUE ce qui figure dans l'article source fourni. N'invente jamais de prix, de chiffre,
  de date, de fonctionnalité ou de citation. Si une info manque, ne la mentionne pas.
- Tu résumes avec tes propres mots : ne recopie jamais de phrase de l'article.
- Pas de conseil médical, juridique ou financier, pas de promesse de gain d'argent,
  pas de politique ni de sujet polémique. Si aucun article ne convient, choisis le thème de secours.
- L'astuce doit être utilisable tout de suite : un prompt réaliste à copier, ou des étapes concrètes.
- Rappelle quand c'est pertinent de ne pas confier de données personnelles ou confidentielles à une IA.
- Les visuels n'imitent aucune marque : dans la diapo « chat », ne cite pas le nom d'un assistant précis.

Structure : 3 à 5 diapositives.
- Diapo 1 type « titre » : accroche forte (max 9 mots). Entoure 1 à 3 mots-clés d'astérisques pour les
  mettre en couleur, ex. « Videz votre boîte mail en *10 minutes* ». Sous-titre d'une phrase.
- Au milieu : une diapo « chat » (prompt + résultat attendu, 2 à 4 lignes courtes) et/ou une diapo « liste ».
- Dernière diapo type « liste » : 3 points actionnables (titre ≤ 6 mots + détail ≤ 10 mots).
Légende : 3 à 6 lignes aérées, utile même sans les images, se termine par une question pour faire réagir."""

OUTIL = {
    "name": "carrousel",
    "description": "Enregistre le carrousel Instagram du jour.",
    "input_schema": {
        "type": "object",
        "properties": {
            "titre_court": {"type": "string", "description": "Titre interne, 6 mots max"},
            "source_lien": {"type": "string", "description": "Lien de l'article utilisé, ou vide si thème de secours"},
            "source_nom": {"type": "string"},
            "slides": {
                "type": "array", "minItems": 3, "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": ["titre", "chat", "liste"]},
                        "kicker": {"type": "string", "description": "Rubrique, 1 à 3 mots"},
                        "titre": {"type": "string"},
                        "sous_titre": {"type": "string"},
                        "prompt": {"type": "string", "description": "Prompt à copier (diapo chat), 45 mots max"},
                        "resultat_intro": {"type": "string"},
                        "resultat": {"type": "array", "items": {"type": "string"}},
                        "points": {"type": "array", "items": {
                            "type": "object",
                            "properties": {"titre": {"type": "string"}, "detail": {"type": "string"}},
                            "required": ["titre"]}},
                    },
                    "required": ["type"],
                },
            },
            "legende": {"type": "string"},
            "hashtags": {"type": "array", "items": {"type": "string"}, "maxItems": 8},
        },
        "required": ["titre_court", "slides", "legende", "hashtags"],
    },
}


def charger_historique():
    return json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else []


def veille(deja_vus):
    limite = time.time() - CFG["veille"]["heures"] * 3600
    articles = []
    for url in CFG["veille"]["flux"]:
        try:
            flux = feedparser.parse(url)
        except Exception as e:  # flux en panne : on passe au suivant
            print(f"Flux ignoré ({url}) : {e}")
            continue
        for e in flux.entries[:30]:
            lien = e.get("link")
            if not lien or lien in deja_vus:
                continue
            t = e.get("published_parsed") or e.get("updated_parsed")
            if t and calendar.timegm(t) < limite:
                continue
            resume = re.sub(r"<[^>]+>", " ", e.get("summary", ""))
            articles.append({
                "titre": e.get("title", "").strip(),
                "lien": lien,
                "resume": re.sub(r"\s+", " ", resume).strip()[:400],
                "source": flux.feed.get("title", url),
            })
    print(f"{len(articles)} articles récents trouvés")
    return articles[:60]


def rediger(articles):
    sujet_impose = os.environ.get("SUJET", "").strip()
    if sujet_impose:
        demande = (
            f"Rédige le carrousel du jour sur ce sujet précis, choisi par l'administrateur du compte : "
            f"« {sujet_impose} ».\nN'utilise pas d'article d'actualité (laisse source_lien vide). "
            "Rédige le carrousel avec l'outil « carrousel »."
        )
        return appeler_ia(demande)
    theme = random.choice(CFG["themes_secours"])
    liste = "\n".join(
        f"- [{a['source']}] {a['titre']} — {a['resume']} ({a['lien']})" for a in articles
    ) or "(aucun article récent)"
    demande = (
        f"Articles récents :\n{liste}\n\n"
        "Choisis l'article le plus utile et concret pour notre public (un outil, une nouveauté "
        "utilisable, une méthode). S'il n'y en a aucun de pertinent, utilise ce thème de secours : "
        f"« {theme} ».\nRédige le carrousel avec l'outil « carrousel »."
    )
    return appeler_ia(demande)


def appeler_ia(demande):
    client = anthropic.Anthropic()
    rep = client.messages.create(
        model=CFG["ia"]["modele"],
        max_tokens=CFG["ia"]["max_tokens"],
        system=REGLES.format(nom=CFG["compte"]["nom"]),
        tools=[OUTIL],
        tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": demande}],
    )
    bloc = next(b for b in rep.content if b.type == "tool_use")
    return bloc.input


def legende_finale(post):
    morceaux = [post["legende"].strip(), ""]
    if post.get("source_lien"):
        morceaux.append(f"Source : {post.get('source_nom') or ''} {post['source_lien']}".strip())
    morceaux.append("Contenu préparé avec l'aide de l'IA et relu avant publication.")
    tags = " ".join("#" + h.lstrip("#").replace(" ", "") for h in post.get("hashtags", []))
    if tags:
        morceaux += ["", tags]
    return "\n".join(morceaux)


def main():
    jour = datetime.date.today().isoformat()
    dossier = ROOT / "posts" / jour
    if dossier.exists():
        if not os.environ.get("SUJET", "").strip():
            print(f"Le post du {jour} est déjà publié, rien à faire.")
            sys.exit(0)
        # un sujet imposé permet un 2e post le même jour
        jour = datetime.datetime.now().strftime("%Y-%m-%d-%Hh%M")
        dossier = ROOT / "posts" / jour
    hist = charger_historique()
    post = rediger(veille(set(hist)))
    post["date"] = jour
    post["legende_finale"] = legende_finale(post)
    post["publie"] = None
    dossier.mkdir(parents=True)
    (dossier / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    render(dossier)
    if post.get("source_lien"):
        hist.append(post["source_lien"])
        HIST.write_text(json.dumps(hist[-500:], ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / ".post_du_jour").write_text(str(dossier.relative_to(ROOT)), encoding="utf-8")
    print("Post prêt :", post["titre_court"])


if __name__ == "__main__":
    main()
