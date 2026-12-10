"""Render public Consultant facts as HTML exhibits suitable for screenshots."""
from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def render(case, sections, label):
    evidence = []
    for s in sections:
        url=f"{case['source']}#L{s['start']}-L{s['end']}"
        evidence.append(f"<section><h2>{escape(s['heading'])}</h2><p>{escape(s['text'])}</p><a href='{escape(url)}'>Исходный документ · строки {s['start']}–{s['end']}</a></section>")
    return f"""<!DOCTYPE html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(case['title'])}</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#f6f5ef;color:#18362f;font:17px/1.43 Inter,Arial,sans-serif}}main{{width:min(100%,1050px);margin:auto;padding:27px 42px}}header{{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #c0c9bd;padding-bottom:10px;font-size:13px}}h1{{font:normal 39px/1.06 Georgia,serif;letter-spacing:-.035em;margin:15px 0}}section{{border-top:1px solid #c0c9bd;padding:10px 0 7px}}h2{{font-size:17px;margin:0 0 4px}}p{{margin:0}}a{{font-size:13px;color:#325f4b}}footer{{margin-top:12px;font:12px monospace;color:#4c655a}}</style><main><header><b>MAG Case Studio</b><span>Карточка портфолио · {label}</span></header><h1>{escape(case['title'])}</h1>{''.join(evidence)}<footer>Portfolio Consultant · {escape(case['case_id'])}</footer></main></html>"""


def build(destination):
    destination.mkdir(parents=True,exist_ok=True)
    for case in json.loads((ROOT/"portfolio/consultant.json").read_text(encoding="utf-8"))["cases"]:
        sections=case["sections"]
        for suffix,label,shown in [("overview","задача и решение",sections[:2]),("detail","подробности и ограничения",sections[2:])]:
            if shown:
                (destination/f"{case['case_id']}-{suffix}.html").write_text(render(case,shown,label),encoding="utf-8")

if __name__=="__main__":
    build(Path(sys.argv[1]))
