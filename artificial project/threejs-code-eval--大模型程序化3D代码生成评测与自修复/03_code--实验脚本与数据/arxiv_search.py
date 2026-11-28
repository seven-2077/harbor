# -*- coding: utf-8 -*-
"""真实调用 arXiv API 检索程序化 3D 生成 / 代码自修复相关论文，保存原始返回数据。"""
import json, os, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET

BASE = "http://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom"}

QUERIES = [
    ("procedural 3D generation LLM",
     'all:"procedural 3D" AND all:"large language model"'),
    ("LLM scene synthesis Three.js",
     'all:"scene generation" AND all:"large language model" AND all:"3D"'),
    ("code generation self-repair",
     'all:"self-repair" AND all:"code generation"'),
    ("program repair LLM execution feedback",
     'all:"program repair" AND all:"large language model" AND all:"feedback"'),
]


def fetch(q, max_results=12):
    url = BASE + "?" + urllib.parse.urlencode({
        "search_query": q,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    req = urllib.request.Request(url, headers={"User-Agent": "research-agent/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return raw


def parse(raw):
    root = ET.fromstring(raw)
    out = []
    for e in root.findall("a:entry", NS):
        aid = e.findtext("a:id", default="", namespaces=NS).strip()
        title = " ".join((e.findtext("a:title", default="", namespaces=NS) or "").split())
        summ = " ".join((e.findtext("a:summary", default="", namespaces=NS) or "").split())
        pub = e.findtext("a:published", default="", namespaces=NS)
        authors = [a.findtext("a:name", default="", namespaces=NS) for a in e.findall("a:author", NS)]
        out.append({"id": aid, "title": title, "published": pub, "summary": summ,
                    "authors": authors})
    return out


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    rec = {}
    for name, q in QUERIES:
        raw = fetch(q)
        with open(os.path.join(here, f"raw_arxiv_{name.replace(' ', '_')}.xml"), "wb") as f:
            f.write(raw)
        parsed = parse(raw)
        rec[name] = {"query": q, "count": len(parsed), "entries": parsed}
        print(f"[OK] {name}: {len(parsed)} 条")
        time.sleep(3.5)  # 遵守 arXiv 3 秒限速
    with open(os.path.join(here, "arxiv_raw_results.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    print("已保存 arxiv_raw_results.json")


if __name__ == "__main__":
    main()
