"""Match a brief to public portfolio evidence and prepare a private draft."""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from casegen import verify as verify_case

ROOT = Path(__file__).resolve().parent
PUBLIC = "https://github.com/malexandro174-tech/mag-case-studio/blob/main/"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def normalized(text):
    return " ".join(re.findall(r"[a-zа-я0-9]+", text.casefold().replace("ё","е")))


def matches(text, term):
    term = normalized(term)
    return bool(term) and re.search(r"(?:^| )"+re.escape(term),text) is not None


def portfolio(catalog):
    if catalog.get("schema") != 1 or catalog.get("repository") != "malexandro174-tech/ai-automation-portfolio-consultant":
        raise ValueError("Нужен экспорт Portfolio Consultant, схема 1.")
    if not re.fullmatch("[a-f0-9]{40}",catalog["revision"]):
        raise ValueError("Не указана ревизия каталога.")
    cases = {}
    for c in catalog["cases"]:
        if c["case_id"] in cases or not c["source"].startswith(f"https://github.com/{catalog['repository']}/blob/{catalog['revision']}/knowledge/public/"):
            raise ValueError("Неоднозначный идентификатор или источник карточки.")
        cases[c["case_id"]] = c
    folder = ROOT/"examples"/"community"
    case, snapshot = read(folder/"case.json"), read(folder/"sources.json")
    verify_case(case, snapshot)
    source = next(s for s in case["sources"] if s["id"] == next(x for x in case["claims"] if x["section"]=="output")["refs"][0])
    cases["case-community"] = {
        "case_id":"case-community", "title":case["title"],
        "source":f"https://github.com/{case['repo']}/blob/{case['ref']}/{source['path']}",
        "sections":[{"heading":x["title"],"text":x["text"],"start":source["start"],"end":source["end"]}
                    for x in case["claims"] if x["section"]=="output"]}
    return cases


def confirmed_section(case, profile):
    return next((s for s in case["sections"] if profile["anchor"].casefold() in s["text"].casefold()), None)


def choose(brief, cases, profiles, prior):
    text = normalized(brief)
    ranked = []
    for cid, p in profiles.items():
        if cid not in cases or not confirmed_section(cases[cid],p):
            continue
        if cid=="case-n8n-engineering" and not any(matches(text,t) for t in ("n8n","workflow","воркфлоу")):
            continue
        strong=[t for t in p["primary"] if matches(text,t)]
        weak=[t for t in p["secondary"] if matches(text,t)]
        if not strong:
            continue
        score=4*len(strong) + min(3,len(weak)) + (2 if cid in prior else 0)
        ranked.append((score,cid,strong+weak))
    return sorted(ranked,key=lambda x:(-x[0],x[1]))


def deal(brief, catalog, profiles, matcher=None):
    if not brief.strip():
        raise ValueError("Передайте текст заказа.")
    prior=set()
    if matcher and not matcher.get("fallback",False):
        prior={item["case_id"] for item in matcher.get("matched_cases",[]) if isinstance(item,dict) and isinstance(item.get("case_id"),str)}
    cases=portfolio(catalog)
    ranked=choose(brief,cases,profiles,prior)
    if not ranked or (len(ranked)>1 and ranked[0][0]==ranked[1][0]):
        return {"status":"clarify","candidates":[cases[cid]["title"] for _,cid,_ in ranked[:3]],"attachments":[],
                "message":"Уточните основную задачу и результат, который должен получить заказчик. Уникальный подтверждённый кейс пока не выбран."}
    _, cid, reasons=ranked[0]
    p,case=profiles[cid],cases[cid]
    section=confirmed_section(case,p)
    source=f"{case['source']}#L{section['start']}-L{section['end']}"
    text=normalized(brief)
    visuals=sorted(p["visuals"],key=lambda v:-sum(matches(text,k) for k in v["keywords"]))[:2]
    attachments=[]
    for v in visuals:
        path=Path(v["path"])
        if not path.is_relative_to("docs/media") or ".." in path.parts or not (ROOT/path).is_file():
            raise ValueError(f"Проверьте изображение {path}")
        attachments.append({"label":v["label"],"path":path.as_posix(),"url":PUBLIC+quote(path.as_posix())+"?raw=true"})
    draft=f"Здравствуйте! Меня зовут Александр. {p['fact']}\n\n{p['offer']} {p['questions']}"
    return {"status":"draft","case_id":cid,"title":case["title"],"matched_terms":reasons,"source":source,
            "quote":section["text"],"draft":draft,"attachments":attachments,"auto_send":False}


def markdown(result):
    if result["status"]=="clarify":
        return result["message"]+("\n\nВозможные кейсы: "+", ".join(result["candidates"]) if result["candidates"] else "")+"\n"
    links="\n".join(f"- [{v['label']}]({v['url']})" for v in result["attachments"])
    return (f"# {result['title']}\n\n## Черновик отклика\n\n{result['draft']}\n\n"
            f"## Материалы для заказчика\n\n{links}\n\n## Основание для автора\n\n"
            f"Совпадения с заказом: {', '.join(result['matched_terms'])}.\n\n"
            f"[Открыть источник]({result['source']})\n\n{result['quote']}\n")


def save_pack(directory, result):
    if directory.exists():
        raise ValueError("Для комплекта укажите новый каталог.")
    directory.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as temp:
        stage=Path(temp)/"packet"
        stage.mkdir()
        (stage/"proposal.md").write_text(markdown(result),encoding="utf-8")
        if result["status"]=="draft":
            (stage/"reply.txt").write_text(result["draft"]+"\n",encoding="utf-8")
        for index,visual in enumerate(result["attachments"],1):
            path=ROOT/visual["path"]
            shutil.copyfile(path,stage/f"{index:02d}-{path.name}")
        stage.rename(directory)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--brief",help="Текст заказа. По умолчанию используется stdin.")
    group.add_argument("--file",type=Path,help="Файл UTF-8 с текстом заказа.")
    parser.add_argument("--catalog",type=Path,default=ROOT/"portfolio/consultant.json")
    parser.add_argument("--matcher-result",type=Path,help="Сохранённый JSON ответа Solution Matcher с matched_cases.")
    parser.add_argument("--out",type=Path,help="Новый локальный каталог для черновика и двух изображений.")
    parser.add_argument("--json",action="store_true")
    args=parser.parse_args()
    brief=args.file.read_text(encoding="utf-8-sig") if args.file else args.brief
    if brief is None:
        brief=sys.stdin.read()
    result=deal(brief,read(args.catalog),read(ROOT/"portfolio/profiles.json"),read(args.matcher_result) if args.matcher_result else None)
    if args.out:
        save_pack(args.out,result)
    print(json.dumps(result,ensure_ascii=False,indent=2) if args.json else markdown(result))

if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError) as e:
        sys.exit(f"Ошибка: {e}")
