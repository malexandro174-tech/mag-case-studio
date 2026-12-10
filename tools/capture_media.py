"""Rebuild client exhibits with a local Chromium browser and Pillow."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from PIL import Image
from evidence_cards import build as render_cards

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT/"docs/media"
DEST = MEDIA/"proposals"

def capture(chrome, profile, html, out, width, height):
    result = subprocess.run([str(chrome), "--headless", "--disable-gpu", "--disable-extensions",
        "--disable-background-networking", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
        f"--user-data-dir={profile}", f"--window-size={width},{height}", "--timeout=5000",
        "--virtual-time-budget=1200", f"--screenshot={out}", html.resolve().as_uri()],
        capture_output=True,timeout=55)
    if result.returncode or not out.is_file():
        raise RuntimeError(f"Could not render {html.name} (exit {result.returncode})")


def build(chrome):
    DEST.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        work=Path(tmp)
        profile=work/"browser"
        render_cards(work/"cards")
        for html in sorted((work/"cards").glob("*.html")):
            if html.stem.startswith("case-intake-classifier-"):
                continue
            shot=work/(html.stem+".png")
            capture(chrome,profile,html,shot,1050,660)
            with Image.open(shot) as pic:
                pic.convert("RGB").save(DEST/(html.stem+".webp"),quality=80)
        for key in ("intake","community"):
            capture(chrome,profile,ROOT/"docs"/(key+".html"),MEDIA/(key+".png"),1320,920)
        with Image.open(MEDIA/"community.png") as pic:
            pic.convert("RGB").save(DEST/"community-overview.webp",quality=80)
        html=(ROOT/"docs/community.html").read_text(encoding="utf-8")
        proof=work/"community-proof.html"
        action="""<script>window.addEventListener('load',()=>document.querySelector('.sample .part:last-child a.cite').click())</script>"""
        proof.write_text(html.replace("</body>",action+"</body>"),encoding="utf-8")
        capture(chrome,profile,proof,work/"proof.png",1320,920)
        with Image.open(work/"proof.png") as pic:
            pic.convert("RGB").save(DEST/"community-detail.webp",quality=80)
    visuals=json.loads((ROOT/"portfolio/profiles.json").read_text(encoding="utf-8"))["case-intake-classifier"]["visuals"]
    for v in visuals:
        with urlopen(Request(v["origin"],headers={"User-Agent":"MAG-Case-Studio"}),timeout=30) as response:
            raw=response.read(3_000_001)
        if len(raw)>3_000_000 or hashlib.sha256(raw).hexdigest()!=v["origin_sha256"]:
            raise ValueError(f"Public image differs from the reviewed revision: {v['label']}")
        with Image.open(BytesIO(raw)) as pic:
            pic.convert("RGB").save(ROOT/v["path"],quality=84)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome",type=Path,required=True)
    build(parser.parse_args().chrome)
