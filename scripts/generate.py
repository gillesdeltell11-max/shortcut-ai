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
SUJETS = ROOT / "data" / "sujets.json"


def sujets_recents():
    return json.loads(SUJETS.read_text(encoding="utf-8")) if SUJETS.exists() else []


def format_du_jour():
    formats = CFG["formats"]
    return formats[datetime.date.today().weekday() % len(formats)]

REGLES = """Tu es le rédacteur en chef du compte Instagram « {nom} » : l'IA utile au quotidien, expliquée
simplement, pour un public francophone non spécialiste (salariés, indépendants, étudiants, parents).
Ton objectif : des posts que les gens ENREGISTRENT et PARTAGENT, parce qu'ils leur font gagner du temps
ou leur apprennent quelque chose de surprenant.

CE QUI ATTIRE (à viser) :
- Un bénéfice concret et immédiat pour la vie de tous les jours : emails, réunions, CV, devoirs des
  enfants, budget, voyages, cuisine, administratif, apprentissage d'une langue, organisation.
- La surprise : « je ne savais pas qu'on pouvait faire ça », une fonction méconnue, une erreur que
  presque tout le monde fait.
- Le contraste avant / après : un prompt banal comparé à un prompt bien construit.
- Le chiffre et la liste : « 3 prompts », « 5 erreurs », « en 2 minutes ».
- L'identification : le lecteur se reconnaît dans le problème de départ.

ACCROCHE (diapo 1) — c'est 80 % du succès :
- 9 mots maximum, parle au lecteur (« vous »), promet un gain précis ou pique la curiosité.
- Faibles (à éviter) : « Transformez vos notes en plan clair », « L'IA pour la productivité ».
- Fortes (le niveau visé) : « Arrêtez d'écrire vos emails, faites *ceci* à la place »,
  « 90 % des gens utilisent l'IA *mal* », « Le prompt qui m'a fait gagner *1 h par jour* »,
  « Ce que votre IA peut faire et que *personne* n'utilise ».
- Jamais de promesse fausse ou exagérée : la suite du carrousel doit tenir la promesse.

RÈGLES IMPÉRATIVES :
- Français clair, vouvoiement, phrases courtes, zéro jargon non expliqué.
- Exactitude : n'invente jamais de prix, de chiffre, de statistique, de date ni de fonctionnalité.
  Pour une actualité, n'affirme que ce que dit l'article fourni, avec tes propres mots.
  Une formule d'accroche comme « 90 % des gens » n'est permise que si elle est présentée comme une
  image (« presque tout le monde ») ; dans le corps, pas de statistique inventée.
- Ne cite que des outils très connus dont tu es certain qu'ils existent et sont gratuits ou ont une
  offre gratuite ; ne donne jamais de prix. En cas de doute, propose une méthode plutôt qu'un outil.
- Pas de conseil médical, juridique ou financier, pas de promesse de gain d'argent, pas de politique.
- Rappelle quand c'est pertinent de ne pas confier de données personnelles ou confidentielles à une IA.
- Dans la diapo « chat », ne cite pas le nom d'un assistant précis (visuel générique).
- L'astuce doit être utilisable tout de suite : prompt complet à copier, ou étapes concrètes.

STRUCTURE : 4 à 5 diapositives.
- Diapo 1 « titre » : l'accroche (1 à 3 mots-clés entre astérisques pour la couleur) + sous-titre
  d'une phrase qui crée l'envie de glisser.
- Diapos du milieu : « chat » (prompt + résultat, 2 à 4 lignes), « liste », ou « comparaison »
  (avant/après : prompt banal puis prompt bien construit, chacun avec son effet). Un titre court (h2)
  est possible sur ces diapos, avec 1 mot-clé entre astérisques.
- Dernière diapo « liste » : 3 points actionnables (titre ≤ 6 mots + détail ≤ 10 mots).
- Varie la mise en page : n'enchaîne pas deux diapos du même type quand ce n'est pas nécessaire.
LÉGENDE : commence par une phrase d'accroche différente du titre, 3 à 6 lignes aérées, utile même sans
les images, avec un appel à enregistrer le post, et se termine par une question qui fait réagir."""

OUTIL = {
    "name": "carrousel",
    "description": "Enregistre le carrousel Instagram du jour.",
    "input_schema": {
        "type": "object",
        "properties": {
            "angles_envisages": {"type": "array", "minItems": 5, "maxItems": 5, "items": {"type": "string"},
                                 "description": "5 accroches possibles très différentes, avant de choisir"},
            "angle_retenu": {"type": "string", "description": "La plus forte des 5 et pourquoi, en une phrase"},
            "titre_court": {"type": "string", "description": "Titre interne, 6 mots max"},
            "source_lien": {"type": "string", "description": "Lien de l'article utilisé, ou vide si thème de secours"},
            "source_nom": {"type": "string"},
            "slides": {
                "type": "array", "minItems": 3, "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": ["titre", "chat", "liste", "comparaison"]},
                        "kicker": {"type": "string", "description": "Rubrique, 1 à 3 mots"},
                        "titre": {"type": "string"},
                        "sous_titre": {"type": "string"},
                        "prompt": {"type": "string", "description": "Prompt à copier (diapo chat), 45 mots max"},
                        "avant": {"type": "string", "description": "Diapo comparaison : prompt banal, 20 mots max"},
                        "avant_effet": {"type": "string", "description": "Résultat obtenu avec le prompt banal, 12 mots max"},
                        "apres": {"type": "string", "description": "Diapo comparaison : prompt bien construit, 40 mots max"},
                        "apres_effet": {"type": "string", "description": "Résultat obtenu avec le bon prompt, 12 mots max"},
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
        "required": ["angles_envisages", "angle_retenu", "titre_court", "slides", "legende", "hashtags"],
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
    deja = sujets_recents()[-40:]
    a_eviter = ("\nSujets déjà traités récemment, à NE PAS refaire (ni reformuler) :\n- "
                + "\n- ".join(deja)) if deja else ""
    sujet_impose = os.environ.get("SUJET", "").strip()
    if sujet_impose:
        demande = (
            f"Sujet imposé par l'administrateur du compte : « {sujet_impose} ».\n"
            "Trouve l'angle le plus accrocheur possible sur ce sujet. Pas d'article d'actualité "
            "(laisse source_lien vide).\nRédige le carrousel avec l'outil « carrousel »."
        )
        return appeler_ia(demande)

    fmt = format_du_jour()
    idees = random.sample(CFG["themes_secours"], k=min(6, len(CFG["themes_secours"])))
    liste = "\n".join(
        f"- [{a['source']}] {a['titre']} — {a['resume']} ({a['lien']})" for a in articles
    ) or "(aucun article récent)"
    if fmt.get("actu"):
        consigne_actu = (
            "Aujourd'hui, appuie-toi sur UNE actualité de la liste, à condition qu'elle concerne un outil "
            "grand public utilisable dès maintenant. Explique ce que ça change concrètement pour le lecteur. "
            "Si aucune ne s'y prête, ignore la liste et traite le format avec une idée ci-dessous "
            "(source_lien vide)."
        )
    else:
        consigne_actu = (
            "Aujourd'hui, pas d'actualité : traite un sujet intemporel (source_lien vide). "
            "La liste d'actualités ne sert qu'à t'inspirer."
        )
    demande = (
        f"FORMAT DU JOUR : {fmt['nom']}\n{fmt['consigne']}\n\n"
        f"{consigne_actu}\n\n"
        "Pistes d'idées (tu peux en choisir une, les combiner ou trouver mieux) :\n- "
        + "\n- ".join(idees)
        + f"\n{a_eviter}\n\nActualités récentes :\n{liste}\n\n"
        "Imagine d'abord 5 accroches très différentes, retiens la plus forte, puis rédige le carrousel "
        "avec l'outil « carrousel »."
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
    sujets = sujets_recents() + [post["titre_court"]]
    SUJETS.write_text(json.dumps(sujets[-100:], ensure_ascii=False, indent=1), encoding="utf-8")
    if post.get("source_lien"):
        hist.append(post["source_lien"])
        HIST.write_text(json.dumps(hist[-500:], ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / ".post_du_jour").write_text(str(dossier.relative_to(ROOT)), encoding="utf-8")
    print("Post prêt :", post["titre_court"])


if __name__ == "__main__":
    main()
