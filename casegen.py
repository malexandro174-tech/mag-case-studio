"""Assemble a verified portfolio page with Python 3.10+ and the standard library."""
import argparse
import json
import re
import sys
import tempfile
from html import escape
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import URLError
from string import Template

ROOT = Path(__file__).resolve().parent
SECTIONS = {"task", "ai", "flow", "input", "output", "limits", "plan"}
KINDS = {"implementation", "example", "documentation", "plan"}
TYPES = {"implementation": "Реализация", "example": "Пример", "documentation": "Документация", "plan": "Планы"}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def plain(value):
    return isinstance(value, str) and bool(value.strip())

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as out:
        out.write(data)
    Path(out.name).replace(path)

def validate(case):
    require(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*/[A-Za-z0-9_-][A-Za-z0-9_.-]*", case["repo"]), "Некорректное имя репозитория")
    require(re.fullmatch(r"[a-f0-9]{40}", case["ref"]), "Нужен полный SHA коммита")
    require(plain(case["title"]) and plain(case["domain"]), "Нужны заголовок и область применения")
    require(case["result_type"] in {"Ожидаемый результат", "Пример отчёта", "Проверенный запуск"}, "Укажите статус примера")
    sources = {}
    for s in case["sources"]:
        key, path = s["id"], s["path"]
        require(re.fullmatch(r"S[1-9][0-9]*", key) and key not in sources, f"Неверный или повторный ID {key}")
        require(plain(path) and all(p not in {"", ".", ".."} for p in path.split("/")) and "\\" not in path and ":" not in path, "Нужен относительный путь файла")
        require(s["kind"] in KINDS and plain(s["quote"]), f"Проверьте вид источника и цитату {key}")
        require(type(s["start"]) is int and type(s["end"]) is int and 1 <= s["start"] <= s["end"] <= s["start"]+19, f"Проверьте диапазон строк {key}")
        sources[key] = s
    sections = []
    for c in case["claims"]:
        area, refs = c["section"], c["refs"]
        require(area in SECTIONS and plain(c["title"]) and plain(c["text"]), "Неполное утверждение")
        require(isinstance(refs,list) and refs and all(r in sources for r in refs), "У каждого утверждения должна быть существующая ссылка")
        require(area in {"plan","limits"} or all(sources[r]["kind"] != "plan" for r in refs), "Планы допустимы только в разделе планов или ограничений")
        sections.append(area)
    for area in ("task","ai","input","output"):
        require(sections.count(area)==1, f"Нужен ровно один раздел {area}")
    require("flow" in sections and "limits" in sections, "Нужны процесс и границы проверки")
    used = {r for c in case["claims"] for r in c["refs"]}
    require(used==set(sources), "Есть неиспользованный источник")
    return sources

def local_text(root, path):
    file = (root / path).resolve()
    require(file.is_relative_to(root.resolve()), "Путь за пределами входного каталога")
    return file.read_text(encoding="utf-8-sig")

def markdown_sections(lines):
    """Keep heading ancestry per line; headings inside fenced examples are literal."""
    parents, result = [], []
    fence = None
    for line in lines:
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            marker = marker.group(1)
            if not fence:
                fence = marker
            elif marker.startswith(fence):
                fence = None
        elif not fence:
            heading = re.match(r"^ {0,3}(#{1,6}) +(.+)", line)
            if heading:
                level = len(heading.group(1))
                parents = [pair for pair in parents if pair[0] < level]
                parents.append((level,heading.group(2).strip()))
        result.append(" / ".join(value for _,value in parents))
    return result

def check_context(source, sections):
    is_plan = any(re.search(r"\b(roadmap|planned|future work|планы|план развития|дорожная карта)\b", value, re.I) for value in sections)
    require(not is_plan or source["kind"]=="plan", f"Источник {source['id']} относится к разделу планов")

def collect(case, root=None):
    validate(case)
    cache, records, headings = {}, {}, {}
    for s in case["sources"]:
        path = s["path"]
        if path not in cache:
            if root is not None:
                raw = local_text(root, path)
            else:
                url = f"https://raw.githubusercontent.com/{case['repo']}/{case['ref']}/{quote(path)}"
                with urlopen(Request(url, headers={"User-Agent": "MAG-Case-Studio"}), timeout=25) as response:
                    content = response.read(8_000_001)
                require(len(content)<=8_000_000, "Файл превышает 8 МБ")
                raw = content.decode("utf-8-sig")
            cache[path] = raw.splitlines()
            headings[path] = markdown_sections(cache[path]) if path.lower().endswith((".md", ".markdown")) else []
        lines = cache[path]
        require(s["end"]<=len(lines), f"За концом файла: {s['id']}")
        snippet = "\n".join(lines[s["start"]-1:s["end"]])
        require(s["quote"] in snippet, f"Цитата расходится со строками: {s['id']}")
        sections = list(dict.fromkeys(headings[path][s["start"]-1:s["end"]]))
        check_context(s,sections)
        records[s["id"]] = {"sections":sections, "path":path, "start":s["start"], "end":s["end"], "text":snippet}
    return {"repo":case["repo"],"ref":case["ref"],"records":records}

def verify(case, snapshot):
    sources = validate(case)
    require((case["repo"],case["ref"]) == (snapshot["repo"],snapshot["ref"]), "Ревизии карточки и снимка различаются")
    require(set(sources)==set(snapshot["records"]), "Набор источников изменился")
    for key, s in sources.items():
        rec = snapshot["records"][key]
        check_context(s,rec["sections"])
        require(all(rec[k]==s[k] for k in ("path","start","end")) and len(rec["text"].split("\n"))==s["end"]-s["start"]+1 and s["quote"] in rec["text"], f"Проверьте цитату и адрес {key}")

def render(case, snapshot):
    verify(case,snapshot)
    esc = escape
    base = f"https://github.com/{case['repo']}"
    def citations(c):
        return " ".join(f'<a class="cite" href="#{r}" aria-label="Источник {r}">{r}</a>' for r in c["refs"])
    def paragraphs(area):
        return [c for c in case["claims"] if c["section"]==area]
    def wording(c):
        return f'{esc(c["text"])} <span class="refs">{citations(c)}</span>'
    def single(area):
        return wording(paragraphs(area)[0])
    def blocks(area):
        return "".join(f'<article class="item"><h3>{esc(c["title"])}</h3><p>{wording(c)}</p></article>' for c in paragraphs(area))
    def source(s):
        anchor = f'#L{s["start"]}' + (f'-L{s["end"]}' if s["end"]!=s["start"] else '')
        url = f'{base}/blob/{case["ref"]}/{quote(s["path"])}{anchor}'
        sections = [v for v in snapshot["records"][s["id"]]["sections"] if v]
        heading = f'<p class="scope">{esc(sections[-1])}</p>' if sections else ""
        return f'<article id="{s["id"]}" class="source"><b>{s["id"]}</b><div><small>{TYPES[s["kind"]]}</small>{heading}<blockquote>{esc(s["quote"])}</blockquote><a href="{esc(url)}">{esc(s["path"])} · строки {s["start"]}–{s["end"]} ↗</a></div></article>'
    limits = blocks("limits")
    if paragraphs("plan"):
        limits += '<h3 class="plan">В планах</h3>'+blocks("plan")
    template = Template((ROOT/"templates"/"case.html").read_text(encoding="utf-8"))
    return template.substitute(title=esc(case["title"]), domain=esc(case["domain"]), task=single("task"),
        role=single("ai"), initial=single("input"), result=single("output"), status=esc(case["result_type"]), flow=blocks("flow"),
        limits=limits, sources="".join(source(s) for s in case["sources"]), repo=esc(case["repo"]), repo_url=base,
        rev=case["ref"][:8], commit_url=base+"/commit/"+case["ref"], count=len(case["sources"]),
        theme="blue" if case.get("theme")=="blue" else "green")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action",required=True)
    snap = subs.add_parser("snapshot",help="Сверить цитаты и записать sources.json из исходных файлов")
    snap.add_argument("case_dir",type=Path)
    snap.add_argument("files",type=Path,nargs="?",help="Каталог файлов с GitHub. Без аргумента читается публичная закреплённая ревизия.")
    build = subs.add_parser("build",help="Проверить сохранённые фрагменты и собрать HTML офлайн")
    build.add_argument("case_dir",type=Path)
    build.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    case = read(args.case_dir/"case.json")
    if args.action=="snapshot":
        dest = args.case_dir/"sources.json"
        write(dest,json.dumps(collect(case,args.files),ensure_ascii=False,indent=2)+"\n")
    else:
        dest = args.out
        require(dest.suffix.lower()==".html","Выходной файл должен иметь расширение .html")
        write(dest,render(case,read(args.case_dir/"sources.json")))
    print(f"{dest}: {case['repo']} @ {case['ref'][:8]} — {len(case['sources'])} источников")

if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,OSError,URLError) as error:
        sys.exit(f"Ошибка сборки: {error}")
