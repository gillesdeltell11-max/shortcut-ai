"""Transforme post.json en images JPEG 1080x1350 (format carrousel Instagram)."""
import json
import pathlib
import re
import sys

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent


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
    html = env.get_template("carrousel.html.j2").render(
        slides=post["slides"], compte=cfg["compte"]["nom"])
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
