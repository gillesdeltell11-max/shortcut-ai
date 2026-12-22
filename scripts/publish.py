"""Publie sur Instagram les posts validés (fusionnés dans main) et pas encore publiés.

Variables d'environnement : IG_TOKEN, IG_USER_ID, IMAGE_BASE_URL
(IMAGE_BASE_URL = https://raw.githubusercontent.com/<utilisateur>/<depot>/main)
"""
import datetime
import json
import os
import pathlib
import sys
import time

import requests
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
VERSION = CFG['instagram']['version_api']
TOKEN = os.environ["IG_TOKEN"]
UID = os.environ["IG_USER_ID"]
BASE = os.environ["IMAGE_BASE_URL"].rstrip("/")


def detecter_hote():
    """Connexion unifiée -> graph.facebook.com ; ancienne connexion Instagram -> graph.instagram.com."""
    for hote in ("graph.facebook.com", "graph.instagram.com"):
        r = requests.get(f"https://{hote}/{VERSION}/{UID}",
                         params={"fields": "id,username", "access_token": TOKEN}, timeout=30)
        if r.status_code == 200:
            print(f"Compte {r.json().get('username', UID)} joint via {hote}")
            return f"https://{hote}/{VERSION}"
        print(f"{hote} : refusé ({r.status_code}) {r.text[:200]}")
    raise RuntimeError("Jeton ou identifiant Instagram invalide : vérifiez les secrets IG_TOKEN et IG_USER_ID")


API = None


def appel(methode, chemin, **params):
    params["access_token"] = TOKEN
    r = requests.request(methode, f"{API}/{chemin}", data=params if methode == "POST" else None,
                         params=params if methode == "GET" else None, timeout=60)
    if r.status_code >= 400:
        # on n'affiche jamais le jeton
        raise RuntimeError(f"Erreur Instagram {r.status_code} : {r.text[:500]}")
    return r.json()


def attendre(conteneur, essais=30):
    for _ in range(essais):
        etat = appel("GET", conteneur, fields="status_code").get("status_code")
        if etat == "FINISHED":
            return
        if etat in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Conteneur {conteneur} en état {etat}")
        time.sleep(5)
    raise RuntimeError("Instagram n'a pas fini de traiter les images à temps")


def publier(dossier: pathlib.Path):
    post = json.loads((dossier / "post.json").read_text(encoding="utf-8"))
    rel = dossier.relative_to(ROOT).as_posix()
    urls = [f"{BASE}/{rel}/{img}" for img in post["images"]]
    legende = post["legende_finale"]

    if len(urls) == 1:
        conteneur = appel("POST", f"{UID}/media", image_url=urls[0], caption=legende)["id"]
    else:
        enfants = []
        for u in urls:
            enfants.append(appel("POST", f"{UID}/media", image_url=u, is_carousel_item="true")["id"])
        for e in enfants:
            attendre(e)
        conteneur = appel("POST", f"{UID}/media", media_type="CAROUSEL",
                          children=",".join(enfants), caption=legende)["id"]
    attendre(conteneur)
    media = appel("POST", f"{UID}/media_publish", creation_id=conteneur)["id"]

    post["publie"] = {"id": media, "le": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    print(f"Carrousel publié : {post['titre_court']} (id {media})")

    # Reel : en plus du carrousel. Un échec du Reel n'annule jamais le carrousel.
    if post.get("reel") and CFG.get("reel", {}).get("publier", False):
        try:
            conteneur_v = appel("POST", f"{UID}/media", media_type="REELS",
                                video_url=f"{BASE}/{rel}/{post['reel']}", caption=legende,
                                share_to_feed="true" if CFG["reel"].get("dans_le_fil") else "false")["id"]
            attendre(conteneur_v, essais=60)
            post["publie"]["reel_id"] = appel("POST", f"{UID}/media_publish", creation_id=conteneur_v)["id"]
            print("Reel publié")
        except Exception as e:
            print(f"Reel non publié (le carrousel, lui, est en ligne) : {e}")
    (dossier / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    global API
    a_publier = []
    for f in sorted((ROOT / "posts").glob("*/post.json")):
        post = json.loads(f.read_text(encoding="utf-8"))
        if not post.get("publie"):
            a_publier.append(f.parent)
    if not a_publier:
        print("Rien à publier.")
        return
    API = detecter_hote()
    # sécurité : un seul post par validation, le plus récent
    publier(a_publier[-1])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(e)
        sys.exit(1)
