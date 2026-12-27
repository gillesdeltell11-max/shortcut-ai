"""Transforme post.json en images JPEG 1080x1350 (format carrousel Instagram)."""
import datetime
import json
import pathlib
import re
import shutil
import subprocess
import sys

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Une palette par jour de la semaine (lundi -> dimanche) : a et b = dégradé, acc = accent, mk = surligneur
PALETTES = [
    {"a": "#5b2bff", "b": "#ff3d8b", "acc": "#5b2bff", "mk": "#ffe14d", "mk2": "#ffe14d"},  # lundi : violet-rose
    {"a": "#ff6a00", "b": "#ee0979", "acc": "#e8590c", "mk": "#fff3a3", "mk2": "#ffd8a8"},  # mardi : orange-framboise
    {"a": "#0f9b8e", "b": "#1e5eff", "acc": "#0f8a7e", "mk": "#c6ff4d", "mk2": "#c6ff4d"},  # mercredi : turquoise-bleu
    {"a": "#16131f", "b": "#3a2d5c", "acc": "#7b3dff", "mk": "#ffe14d", "mk2": "#ffe14d"},  # jeudi : nuit-jaune
    {"a": "#1e3cff", "b": "#00c2ff", "acc": "#1e3cff", "mk": "#ffd84d", "mk2": "#ffd84d"},  # vendredi : bleu électrique
    {"a": "#ff5f6d", "b": "#ffb347", "acc": "#e8434f", "mk": "#ffffff", "mk2": "#ffd3b0"},  # samedi : corail-soleil
    {"a": "#0b8a6f", "b": "#38c172", "acc": "#0b8a6f", "mk": "#fff176", "mk2": "#fff176"},  # dimanche : vert
]


def style_du_jour(date_txt):
    try:
        d = datetime.date.fromisoformat(date_txt[:10])
    except (TypeError, ValueError):
        d = datetime.date.today()
    # 7 palettes x 3 couvertures : la même combinaison ne revient que toutes les 3 semaines
    return PALETTES[d.weekday()], d.toordinal() % 3


def accent(texte):
    """*mot* -> mot mis en couleur orange."""
    t = str(escape(texte or ""))
    return Markup(re.sub(r"\*(.+?)\*(\u202f?[.,!?…:;]?)", r"<em>\1\2</em>", t))


def creer_reel(dossier: pathlib.Path, images, cfg):
    """Vidéo verticale 1080x1920 : chaque diapo centrée sur un fond flou, transitions glissées."""
    reglages = cfg.get("reel", {})
    if not reglages.get("actif", True) or len(images) < 2:
        return None
    if not shutil.which("ffmpeg"):
        print("ffmpeg absent : pas de Reel cette fois.")
        return None
    duree = float(reglages.get("secondes_par_diapo", 3.5))
    fondu = 0.5
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for img in images:
        cmd += ["-loop", "1", "-t", str(duree), "-framerate", "30", "-i", str(dossier / img)]
    musique = reglages.get("musique")
    if musique and (ROOT / musique).exists():
        cmd += ["-stream_loop", "-1", "-i", str(ROOT / musique)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    n = len(images)
    filtres = []
    for i in range(n):
        filtres.append(
            f"[{i}:v]split[f{i}][b{i}];"
            f"[b{i}]scale=-2:1920,crop=1080:1920,boxblur=30:3,eq=brightness=-0.18[fb{i}];"
            f"[fb{i}][f{i}]overlay=(W-w)/2:(H-h)/2,format=yuv420p,setsar=1[v{i}]"
        )
    precedent, decalage = "v0", duree - fondu
    for i in range(1, n):
        sortie = f"x{i}"
        filtres.append(f"[{precedent}][v{i}]xfade=transition=slideleft:duration={fondu}:offset={decalage:.2f}[{sortie}]")
        precedent, decalage = sortie, decalage + duree - fondu
    total = duree * n - fondu * (n - 1)
    cmd += ["-filter_complex", ";".join(filtres), "-map", f"[{precedent}]", "-map", f"{n}:a",
            "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
            "-movflags", "+faststart", str(dossier / "reel.mp4")]
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        print(f"Création du Reel impossible ({e}) : le carrousel reste prêt.")
        return None
    print(f"Reel créé ({total:.0f} s)")
    return "reel.mp4"


def typo_fr(valeur):
    """Espaces insécables de la typographie française : le « ? » ne part plus seul à la ligne."""
    if isinstance(valeur, str):
        valeur = re.sub(r"\s+([?!:;»%€])", "\u202f\\1", valeur)
        valeur = re.sub(r"«\s+", "«\u202f", valeur)
        return valeur
    if isinstance(valeur, list):
        return [typo_fr(v) for v in valeur]
    if isinstance(valeur, dict):
        return {k: typo_fr(v) for k, v in valeur.items()}
    return valeur


def render(dossier: pathlib.Path):
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    post = json.loads((dossier / "post.json").read_text(encoding="utf-8"))
    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=select_autoescape(["html", "j2"]))
    env.filters["accent"] = accent
    palette, variante = style_du_jour(post.get("date", ""))
    html = env.get_template("carrousel.html.j2").render(
        slides=typo_fr(post["slides"]), compte=cfg["compte"]["nom"], p=palette, v=variante)
    page_html = dossier / "carrousel.html"
    page_html.write_text(html, encoding="utf-8")

    images = []
    with sync_playwright() as p:
        nav = p.chromium.launch()
        page = nav.new_page(viewport={"width": 1080, "height": 1350})
        page.goto(page_html.resolve().as_uri())
        page.wait_for_timeout(400)
        for i in range(1, len(post["slides"]) + 1):
            nom = f"slide-{i}.jpg"
            page.locator(f"#s{i}").screenshot(path=str(dossier / nom), type="jpeg", quality=92)
            images.append(nom)
        nav.close()
    page_html.unlink()
    post["images"] = images
    post["reel"] = creer_reel(dossier, images, cfg)
    (dossier / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(images)} images créées dans {dossier}")


if __name__ == "__main__":
    render(pathlib.Path(sys.argv[1]))
