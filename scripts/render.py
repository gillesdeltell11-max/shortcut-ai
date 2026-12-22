"""Transforme post.json en images JPEG 1080x1350 (format carrousel Instagram)."""
import datetime
import json
import pathlib
import re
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
    return Markup(re.sub(r"\*(.+?)\*", r"<em>\1</em>", t))


def render(dossier: pathlib.Path):
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    post = json.loads((dossier / "post.json").read_text(encoding="utf-8"))
    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=select_autoescape(["html", "j2"]))
    env.filters["accent"] = accent
    palette, variante = style_du_jour(post.get("date", ""))
    html = env.get_template("carrousel.html.j2").render(
        slides=post["slides"], compte=cfg["compte"]["nom"], p=palette, v=variante)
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
    (dossier / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(images)} images créées dans {dossier}")


if __name__ == "__main__":
    render(pathlib.Path(sys.argv[1]))
