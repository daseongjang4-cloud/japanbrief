import datetime
import hashlib
import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

DATA_PATH = Path("data.json")
MAX_ARCHIVE_DAYS = 30

THUMB_POOLS = {
    "tokyo": [
        "https://images.unsplash.com/photo-1540959733332-eab4deabeeaf?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1503899036084-c55cdd92da26?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1513407030348-c983a97b98d8?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1536098561742-ca998e48cbcc?auto=format&fit=crop&w=900&q=80",
    ],
    "hokkaido": [
        "https://images.unsplash.com/photo-1548777123-e216912df7d5?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1517299321609-52687d1bc55a?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1542051841857-5f90071e7989?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1491002052546-bf38f186af56?auto=format&fit=crop&w=900&q=80",
    ],
    "quake": [
        "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1504711434969-e33886168f5c?auto=format&fit=crop&w=900&q=80",
    ],
    "biz": [
        "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?auto=format&fit=crop&w=900&q=80",
    ],
}

RSS_QUERIES = {
    "tokyo": {
        "ko": "(도쿄 OR 간토 OR 나리타 OR 하네다) (적설 OR 항공 OR 회항 OR 돔투어 OR 월드투어 OR 난카이) -부산 -김해 -영남권 -해킹 -유출 -도쿄전력 when:5d",
        "ja": "(東京 OR 関東 OR 成田 OR 羽田) (雪 OR 地震 OR 注意情報 OR 空港 OR 運休) -ハッキング -情報漏洩 -東電 when:5d",
    },
    "hokkaido": {
        "ko": "(북해도 OR 홋카이도 OR 삿포로 OR 신치토세) (지진 OR 후발지진 OR 주의정보 OR 화재 OR 눈축제 OR 항공) -부산 -김해 -영남권 -해킹 -유출 when:5d",
        "ja": "(北海道 OR 札幌 OR 新千歳) (地震 OR 後発地震 OR 注意情報 OR 観光 OR 運休) -ハッキング -情報漏洩 when:5d",
    },
}

REGION_STRICT_TERMS = {
    "tokyo": ["도쿄", "동경", "관동", "나리타", "하네다", "요코하마", "치바", "東京", "関東", "成田", "羽田"],
    "hokkaido": ["북해도", "홋카이도", "삿포로", "신치토세", "오타루", "구시로", "네무로", "北海道", "札幌", "釧路", "根室"],
}

BLOCK_TERMS = [
    "부산~", "부산-", "김해~", "김해-", "영남권", "팬미팅", "토크쇼", "열애", "결혼", "김필",
    "해킹", "유출", "명단", "도쿄전력", "법률사무소", "핵물질", "ハッキング", "漏洩", "東電",
]

DAYS_KR = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,ja;q=0.8,en;q=0.7",
}


def now_kst() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))


def format_issue_label(dt: datetime.date) -> str:
    return f"{dt.year}년 {dt.month:02d}월 {dt.day:02d}일 {DAYS_KR[dt.weekday()]}"


def clean_title_text(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", html.unescape(text))
    cleaned = re.sub(r"\[\s*\]|【\s*】|\(\s*\)", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def has_japanese_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", text or ""))


def translate_ja_to_ko(text: str) -> str:
    if not text or not has_japanese_kana(text):
        return text
    endpoints = [
        "https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=ko&dt=t&q=",
        "https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=ja&tl=ko&q=",
    ]
    q = urllib.parse.quote(text[:400])
    for base in endpoints:
        try:
            req = urllib.request.Request(base + q, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list) and data:
                if isinstance(data[0], list):
                    out = "".join(part[0] for part in data[0] if part and part[0]).strip()
                else:
                    out = str(data[0]).strip()
                if out and not has_japanese_kana(out):
                    return out
        except Exception:
            continue
    return text


def normalize_source(source: str, lang: str) -> str:
    src = clean_title_text(source)
    if not src or src.startswith("http"):
        src = "일본 언론" if lang == "ja" else "주요 언론"
    if lang == "ja" and "[일본 현지]" not in src:
        src = f"[일본 현지] {src}"
    return src


def event_cluster_key(title: str) -> str:
    t = title.lower()
    if "버스" in t and ("화재" in t or "대피" in t):
        return "cluster:hokkaido_bus_fire"
    if "후발" in t and ("지진" in t or "주의" in t):
        return "cluster:hokkaido_quake_followup"
    if "에어로케이" in t and ("교육" in t or "협약" in t):
        return "cluster:aerok_edu"
    if "아시아나" in t and ("교신" in t or "배웅" in t):
        return "cluster:asiana_comm"
    toks = sorted(set(re.findall(r"[가-힣a-z0-9]{2,}", t)))[:3]
    return "tok:" + "_".join(toks) if toks else ""


def is_region_match(region: str, title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    if any(b.lower() in blob for b in BLOCK_TERMS):
        return False
    other = "hokkaido" if region == "tokyo" else "tokyo"
    own_hits = sum(1 for k in REGION_STRICT_TERMS[region] if k.lower() in blob)
    other_hits = sum(1 for k in REGION_STRICT_TERMS[other] if k.lower() in blob)
    if own_hits == 0:
        return False
    if other_hits > own_hits and ("강진" in blob or "화재" in blob):
        return False
    return True


def fetch_google_rss(query: str, lang: str = "ko", max_items: int = 16) -> list[dict]:
    encoded = urllib.parse.quote(query)
    url = (
        f"https://news.google.com/rss/search?q={encoded}&hl=ja&gl=JP&ceid=JP:ja"
        if lang == "ja"
        else f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    )
    req = urllib.request.Request(url, headers=HEADERS)
    items = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            root = ET.fromstring(resp.read())
        for node in root.findall("./channel/item")[:max_items]:
            raw_title = clean_title_text(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = clean_title_text(node.findtext("description") or "")
            if not is_region_match("tokyo", raw_title, desc) and not is_region_match("hokkaido", raw_title, desc):
                if any(b.lower() in f"{raw_title} {desc}".lower() for b in BLOCK_TERMS):
                    continue
            source_el = node.find("source")
            source = normalize_source(source_el.text if source_el is not None else "", lang)
            title = re.sub(r"\s*-\s*[^-]+$", "", raw_title).strip() if " - " in raw_title else raw_title
            try:
                pub_date = parsedate_to_datetime(pub_raw).strftime("%Y-%m-%d")
            except Exception:
                pub_date = now_kst().strftime("%Y-%m-%d")
            if title and link:
                items.append({
                    "title": title, "url": link, "source": source,
                    "date": pub_date, "desc": desc, "lang": lang,
                })
    except Exception as exc:
        print(f"[WARN] RSS 실패 ({lang}): {type(exc).__name__}")
    return items


def classify_category(text: str) -> str:
    if any(k in text for k in ["지진", "후발지진", "화재", "대피"]):
        return "재난·안전"
    if any(k in text for k in ["적설", "폭설", "결항", "회항", "운휴", "공항"]):
        return "날씨·교통"
    return "관광·수요"


def pick_thumbnail(region: str, seed: str, used: set[str], cat: str) -> str:
    pool = THUMB_POOLS["quake"] if cat == "재난·안전" else (THUMB_POOLS["biz"] if cat == "날씨·교통" else THUMB_POOLS[region])
    pool = pool + THUMB_POOLS[region]
    idx = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16) % len(pool)
    for i in range(len(pool)):
        cand = pool[(idx + i) % len(pool)]
        if cand not in used:
            used.add(cand)
            return cand
    return pool[idx]


def pick_region_4(region: str, ko_items: list[dict], ja_items: list[dict], seen_titles: set[str], seen_clusters: set[str]) -> list[dict]:
    picked = []
    combined = ko_items + ja_items
    for item in combined:
        if len(picked) >= 4:
            break
        title = translate_ja_to_ko(item["title"]) if (item["lang"] == "ja" or has_japanese_kana(item["title"])) else item["title"]
        desc = translate_ja_to_ko(item["desc"]) if (item["lang"] == "ja" or has_japanese_kana(item["desc"])) else item["desc"]
        if not is_region_match(region, title, desc):
            continue
        norm = re.sub(r"[^가-힣a-zA-Z0-9]", "", title)[:18]
        cluster = event_cluster_key(title)
        if not norm or norm in seen_titles or (cluster and cluster in seen_clusters):
            continue
        seen_titles.add(norm)
        if cluster:
            seen_clusters.add(cluster)
        item = dict(item)
        item["title"] = title
        item["desc"] = desc
        picked.append(item)
    return picked


def summarize_with_gemini(articles: list[dict], api_key: str) -> list[dict]:
    if not api_key or not articles:
        return articles
    payload = {
        "systemInstruction": {
            "parts": [{
                "text": (
                    "일본 3팀 브리핑 에디터입니다. 일본어 원문이 있으면 반드시 자연스러운 한국어로 번역하고 "
                    "모든 title, summary, point를 한국어로만 반환하세요. "
                    '[{"id":"...","title":"...","category":"재난·안전|날씨·교통|관광·수요","summary":"...","point":"..."}]'
                )
            }]
        },
        "contents": [{"parts": [{"text": json.dumps(articles, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        enriched = json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
        by_id = {e["id"]: e for e in enriched if isinstance(e, dict) and "id" in e}
        for a in articles:
            e = by_id.get(a["id"])
            if e:
                for k in ("title", "category", "summary", "point"):
                    if e.get(k):
                        a[k] = clean_title_text(e[k])
    except Exception as exc:
        print(f"[WARN] Gemini 요약 생략: {type(exc).__name__}")
    return articles


def load_existing_data() -> dict:
    if DATA_PATH.exists():
        try:
            data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("issues"), dict):
                return data
        except Exception:
            pass
    return {"defaultDate": "", "issues": {}}


def main() -> None:
    kst_today = now_kst().date()
    today_str = kst_today.strftime("%Y-%m-%d")
    data = load_existing_data()
    issues = data["issues"]

    seen_titles: set[str] = set()
    for d_key, issue in issues.items():
        if d_key == today_str:
            continue
        for art in issue.get("articles", []):
            norm = re.sub(r"[^가-힣a-zA-Z0-9]", "", art.get("title", ""))[:18]
            if norm:
                seen_titles.add(norm)

    seen_clusters: set[str] = set()
    tokyo_picked = pick_region_4(
        "tokyo",
        fetch_google_rss(RSS_QUERIES["tokyo"]["ko"], "ko", 16),
        fetch_google_rss(RSS_QUERIES["tokyo"]["ja"], "ja", 12),
        seen_titles,
        seen_clusters,
    )
    hokkaido_picked = pick_region_4(
        "hokkaido",
        fetch_google_rss(RSS_QUERIES["hokkaido"]["ko"], "ko", 16),
        fetch_google_rss(RSS_QUERIES["hokkaido"]["ja"], "ja", 12),
        seen_titles,
        seen_clusters,
    )

    if not tokyo_picked and not hokkaido_picked:
        print("[WARN] 수집 결과 없음 — 기존 데이터 유지")
        return

    new_articles = []
    used_thumbs: set[str] = set()
    for region, picked in [("tokyo", tokyo_picked), ("hokkaido", hokkaido_picked)]:
        for idx, item in enumerate(picked, start=1):
            cat = classify_category(f"{item['title']} {item['desc']}")
            summary = item["desc"] if len(item["desc"]) >= 25 else f"{item['title']} ({item['source']})"
            new_articles.append({
                "id": f"{region}-{today_str.replace('-', '')}-{idx:02d}",
                "region": region,
                "category": cat,
                "lead": region == "tokyo" and idx == 1,
                "title": item["title"],
                "summary": summary,
                "point": "후속 경보·대피 동선 및 항공/노선 변동을 출발 전 안내에 반영하세요.",
                "source": item["source"],
                "date": item["date"],
                "url": item["url"],
                "thumbnail": pick_thumbnail(region, f"{today_str}-{region}-{item['title']}", used_thumbs, cat),
            })

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        new_articles = summarize_with_gemini(new_articles, gemini_key)

    # 최종 가나 잔존 방지(Gemini가 실패하거나 원문을 남겼을 때 마지막 방어)
    for art in new_articles:
        for k in ("title", "summary", "point"):
            if has_japanese_kana(art.get(k, "")):
                art[k] = translate_ja_to_ko(art[k])
        art["title"] = clean_title_text(art["title"])

    # 차단 기사(도쿄전력 해킹 등)가 섞여 들어왔으면 제거
    new_articles = [
        a for a in new_articles
        if not any(b.lower() in f"{a.get('title','')} {a.get('summary','')}".lower() for b in BLOCK_TERMS)
    ]

    # 기존 issues 날짜 키는 유지하고 오늘 날짜만 갱신
    issues[today_str] = {
        "issueLabel": format_issue_label(kst_today),
        "articles": new_articles,
    }
    sorted_dates = sorted(issues.keys(), reverse=True)[:MAX_ARCHIVE_DAYS]
    data["defaultDate"] = sorted_dates[0]
    data["issues"] = {d: issues[d] for d in sorted_dates}

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] {today_str} 업데이트 완료 (총 {len(new_articles)}건)")


if __name__ == "__main__":
    main()
