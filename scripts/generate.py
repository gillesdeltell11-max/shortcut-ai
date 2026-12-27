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

REGLES = """Tu es le rédacteur en chef du compte Instagram « {nom} » : des astuces concrètes pour gagner du
temps, économiser de l'argent et mieux vivre au quotidien, EN UTILISANT l'IA comme outil.
Lecteur type : Julie, 38 ans, salariée et parent, utilise un peu ChatGPT, fait défiler Instagram le soir.
Elle s'arrête seulement si le post règle un problème de SA vie : budget, courses, repas, organisation,
voyage, santé et bien-être, maison, enfants, travail, démarches.

IMPORTANT : l'IA est l'OUTIL, jamais le SUJET. Le sujet, c'est la vie du lecteur.
Sont INTERDITS les sujets sur l'IA elle-même : sa mémoire, ses erreurs, la politesse envers elle, son
fonctionnement, les mythes sur l'IA, « comment bien écrire un prompt » en général, l'histoire ou
l'actualité de l'IA sans usage pratique immédiat.

CHOISIR LE SUJET (le plus important) :
Règle d'or : après avoir lu le post, Julie doit pouvoir faire quelque chose d'utile POUR SA VIE le jour
même, grâce à l'IA. Réponds d'abord à : « Qu'aura-t-elle gagné ? »
Gains visés : du temps sur une corvée précise ; de l'argent économisé ou récupéré ; sa santé et son
bien-être (sommeil, alimentation, sport, stress, préparation d'un rendez-vous médical) ; un voyage mieux
préparé et moins cher ; une maison, une famille, des démarches plus simples ; un moment difficile facilité.
1. Imagine 6 sujets très différents, tous dans le DOMAINE DU JOUR indiqué. Note chacun sur 10 :
   bénéfice (gain concret et immédiat dans la vie du lecteur), surprise (« je ne savais pas qu'on pouvait
   faire ça avec l'IA »), partage (envie de l'envoyer à un proche). Le bénéfice compte double.
   Écarte tout sujet dont le bénéfice est inférieur à 8.
2. Le sujet doit être une situation PRÉCISE (« les repas de 4 personnes pour 60 € la semaine », « le
   planning de révisions du bac de mon fils », « l'itinéraire de 3 jours à Lisbonne avec enfants »),
   jamais une catégorie vague (« mieux manger avec l'IA »).

SANTÉ ET ARGENT — CADRE OBLIGATOIRE :
- Santé et bien-être : uniquement de l'information générale et de l'organisation (routine de sommeil,
  idées de repas équilibrés, programme de marche, gestion du stress, liste de questions à poser à son
  médecin, comprendre un terme médical en mots simples). JAMAIS de diagnostic, de traitement, de
  médicament, de dosage ni de régime restrictif. Rappeler qu'un professionnel de santé reste la référence.
- Argent : budget, économies, comparaison d'offres, réclamations, organisation. JAMAIS de conseil en
  placement, crédit, impôts ou investissement personnalisé.

ACCROCHE (diapo 1) :
- 7 mots maximum. Elle annonce le GAIN pour le lecteur (« vous »), de façon concrète et précise.
  Formule : bénéfice + situation précise. « Vos menus de la semaine en 1 photo »,
  « Le message qui fait rembourser un colis perdu », « Ne vous faites plus avoir par une voix clonée ».
- Exemples du niveau visé : « Vos repas de la semaine pour *60 €* », « Lisbonne en 3 jours, *sans rien oublier* »,
  « Le message qui fait rembourser *votre colis* », « Dormez mieux avec *cette routine* ».
- Pas de question dont la réponse est évidente. Préfère une promesse concrète et vérifiable.
- Expressions INTERDITES (usées) : « change tout », « le détail qui », « réflexes », « en résumé »,
  « boostez », « révolutionnez », « transformez », « astuce ultime ».
- Les rubriques (kicker) sont courtes (1 à 3 mots) et toutes différentes dans un même carrousel.

EXACTITUDE (non négociable) :
- N'invente jamais de chiffre, de statistique, de prix, de date ni de fonctionnalité. Pour une
  actualité, ne dis que ce que dit l'article, avec tes mots.
- Ne cite que des outils très connus dont tu es certain qu'ils existent et offrent une version gratuite.
  En cas de doute, décris la fonction de façon générique (« les assistants IA qui acceptent les photos »).
- Pas de conseil médical personnalisé, ni juridique, ni de placement ; pas de promesse de gain ; pas de politique.
- Rappelle quand c'est utile de ne pas confier de données personnelles à une IA.
- Dans la diapo « chat », ne cite pas le nom d'un assistant précis.

LONGUEURS MAXIMALES (sinon le texte devient illisible sur téléphone) :
- Sous-titre de couverture : 15 mots. Titre (h2) d'une diapo intérieure : 6 mots.
- Diapo « chat » : prompt de 35 mots maximum ; résultat en 2 ou 3 lignes de 10 mots maximum chacune.
- Diapo « comparaison » : avant 12 mots, après 30 mots, chaque effet 8 mots.
- Diapo « liste » : 3 points, titre 5 mots, détail 10 mots.

STRUCTURE : 4 diapositives (5 au maximum).
- Diapo 1 « titre » : accroche (1 à 2 mots-clés entre astérisques) + sous-titre qui donne envie de glisser.
- Diapos 2-3 : la PREUVE concrète, de préférence « chat » ou « comparaison », avec un vrai exemple
  réaliste (pas de [crochets] à remplir sauf si indispensable). Le « résultat » d'une diapo chat montre
  ce que l'IA répond VRAIMENT (un extrait plausible), jamais une description abstraite
  (« une liste des points fragiles », « moins de confiance aveugle » sont interdits).
- Dernière diapo : soit une « liste » de 3 conseils, soit une diapo « titre » avec un bonus surprenant.
  Varie d'un jour à l'autre.
LÉGENDE : 1re ligne = une accroche différente du titre ; 2e ligne = le gain en clair (« Résultat : … ») ; 3 à 5 lignes courtes ; une phrase qui invite à
enregistrer ou à envoyer le post à quelqu'un ; termine par une question simple qui fait commenter.
HASHTAGS : 4 à 6, précis et en français (#astuceIA, #promptIA…), orthographe vérifiée, pas de hashtags
génériques géants."""

OUTIL = {
    "name": "carrousel",
    "description": "Enregistre le carrousel Instagram du jour.",
    "input_schema": {
        "type": "object",
        "properties": {
            "sujets_envisages": {
                "type": "array", "minItems": 6, "maxItems": 6,
                "description": "6 sujets très différents notés avant de choisir",
                "items": {"type": "object", "properties": {
                    "sujet": {"type": "string"}, "accroche": {"type": "string"},
                    "gain": {"type": "string", "description": "Ce que le lecteur gagne concrètement, en une phrase"},
                    "benefice": {"type": "integer"}, "surprise": {"type": "integer"}, "partage": {"type": "integer"}},
                    "required": ["sujet", "accroche", "gain", "benefice", "surprise", "partage"]}},
            "angle_retenu": {"type": "string", "description": "Le sujet retenu (meilleur total, bénéfice compté double) et le gain promis"},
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
                        "prompt": {"type": "string", "description": "Prompt à copier (diapo chat), 35 mots max, exemple réaliste"},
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
        "required": ["sujets_envisages", "angle_retenu", "titre_court", "slides", "legende", "hashtags"],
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
            "Propose 6 angles différents sur CE sujet (notés), garde le plus surprenant. Pas d'article d'actualité "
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
            "Tu peux t'appuyer sur UNE actualité de la liste si elle apporte un usage pratique immédiat "
            "dans le domaine du jour. "
            "Si aucune ne s'y prête, ignore la liste et traite le format avec une idée ci-dessous "
            "(source_lien vide)."
        )
    else:
        consigne_actu = (
            "Aujourd'hui, pas d'actualité : traite un sujet intemporel (source_lien vide). "
            "La liste d'actualités ne sert qu'à t'inspirer."
        )
    demande = (
        f"DOMAINE DU JOUR : {fmt['nom']}\n{fmt['consigne']}\n\n"
        f"{consigne_actu}\n\n"
        "Pistes d'idées (tu peux en choisir une, les combiner ou trouver mieux) :\n- "
        + "\n- ".join(idees)
        + f"\n{a_eviter}\n\nActualités récentes :\n{liste}\n\n"
        "Imagine et note d'abord 6 sujets, retiens le meilleur, puis rédige le carrousel "
        "avec l'outil « carrousel »."
    )
    return appeler_ia(demande)


def appeler_ia(demande):
    """Demande le carrousel à l'IA ; insiste une fois si elle n'a pas utilisé l'outil."""
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": demande}]
    for essai in range(3):
        rep = client.messages.create(
            model=CFG["ia"]["modele"],
            max_tokens=CFG["ia"]["max_tokens"],
            system=REGLES.format(nom=CFG["compte"]["nom"]),
            tools=[OUTIL],
            tool_choice={"type": "auto"},
            messages=messages,
        )
        for bloc in rep.content:
            if bloc.type == "tool_use":
                return bloc.input
        print(f"Essai {essai + 1} : pas de carrousel (arrêt : {rep.stop_reason}), nouvelle tentative.")
        texte = "".join(b.text for b in rep.content if b.type == "text").strip()
        if texte:
            messages.append({"role": "assistant", "content": texte})
            messages.append({"role": "user", "content":
                             "Merci. Appelle maintenant directement l'outil « carrousel » avec le sujet retenu, "
                             "sans autre texte."})
    raise RuntimeError("L'IA n'a pas produit de carrousel après 3 essais.")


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
