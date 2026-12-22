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
    "ent": [
        "https://images.unsplash.com/photo-1540039155733-5bb30b53aa14?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?auto=format&fit=crop&w=900&q=80",
    ],
    "biz": [
        "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?auto=format&fit=crop&w=900&q=80",
    ],
}

RSS_QUERIES = {
    "tokyo": {
        "quake_ko": "(도쿄 OR 간토 OR 홋카이도) (후발지진 OR 주의정보 OR 지진 OR 대피) when:4d",
        "quake_ja": "(東京 OR 関東 OR 北海道) (後発地震 OR 注意情報 OR 地震 OR 避難) when:4d",
        "ops_ko": "(도쿄 OR 나리타 OR 하네다 OR 아시아나 OR 델타항공) (운항 OR 회항 OR 교신 OR 콘서트 OR 삿포로) -부산 -김해 -영남권 when:5d",
    },
    "hokkaido": {
        "quake_ko": "(북해도 OR 홋카이도 OR 삿포로) (후발지진 OR 주의정보 OR 지진 OR 눈축제 OR 에어로케이) -부산 -김해 -영남권 when:5d",
        "quake_ja": "(北海道 OR 札幌 OR 新千歳) (後発地震 OR 注意情報 OR 地震 OR 運休) when:5d",
        "ops_ko": "(북해도 OR 홋카이도 OR 삿포로 OR 에어로케이) (협약 OR 방한 OR 항공 OR 눈축제) -부산 -김해 -영남권 when:5d",
    },
}

QUAKE_FOLLOWUP_TERMS = [
    "후발지진", "주의정보", "대피", "대비", "복구", "난방", "점검",
    "後発地震", "注意情報", "避難", "対策",
]

BLOCK_DEPARTURE_TERMS = [
    "부산~", "부산-", "김해~", "김해-", "부산 출발", "김해 출발",
    "영남권", "대구~", "대구 출발", "광주~", "무안~", "제주~",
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


def strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", html.unescape(text))
    return re.sub(r"\s+", " ", cleaned).strip()


def is_blocked_departure(title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    return any(term.lower() in blob for term in BLOCK_DEPARTURE_TERMS)


def normalize_url(url: str) -> str:
    p = urllib.parse.urlparse(url or "")
    return f"{p.netloc}{p.path}".rstrip("/").lower()


def extract_topic_key(title: str, summary: str = "") -> str:
    blob = f"{title} {summary}".lower()
    if re.search(r"지진|후발지진|강진|여진|쓰나미|地震|津波|後発地震", blob):
        return "cluster:earthquake_followup"
    if re.search(r"에어로케이.{0,24}(교육|협약|방한)", blob):
        return "cluster:aerok_edu_agreement"
    if re.search(r"아시아나.{0,20}(교신|기장|마지막)", blob):
        return "cluster:asiana_farewell"
    if re.search(r"bts.{0,24}(국립경기장|삿포로|콘서트)", blob):
        return "cluster:bts_japan_tour"
    t = re.sub(r"\[[^\]]*\]|\([^\)]*\)", " ", title or "")
    t = re.sub(r"[-|–—]\s*[가-힣A-Za-z0-9·\s]+$", "", t)
    toks = re.findall(r"[가-힣a-z0-9]{2,}|[一-龥ぁ-ゔァ-ヴー]{2,}", t.lower())
    stop = {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "주의", "보도", "발표", "현장영상"}
    core = sorted({x for x in toks if x not in stop})[:3]
    return "topic:" + "_".join(core) if core else ""


def is_near_duplicate(title: str, seen_signatures: list[set[str]]) -> bool:
    toks = {
        x for x in re.findall(r"[가-힣a-z0-9]{2,}", (title or "").lower())
        if x not in {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "발표", "보도"}
    }
    if not toks:
        return False
    for prev in seen_signatures:
        overlap = len(toks & prev) / max(1, min(len(toks), len(prev)))
        if overlap >= 0.65:
            return True
    return False


def fetch_google_rss(query: str, lang: str = "ko", max_items: int = 12) -> list[dict]:
    encoded = urllib.parse.quote(query)
    if lang == "ja":
        url = f"https://news.google.com/rss/search?q={encoded}&hl=ja&gl=JP&ceid=JP:ja"
    else:
        url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    req = urllib.request.Request(url, headers=HEADERS)
    items = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
        for node in root.findall("./channel/item")[:max_items]:
            raw_title = strip_html(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = strip_html(node.findtext("description") or "")
            if is_blocked_departure(raw_title, desc):
                continue
            source_el = node.find("source")
            source_clean = strip_html(source_el.text) if source_el is not None and source_el.text else ""
            source = source_clean or ("일본 언론" if lang == "ja" else "주요 언론")
            if lang == "ja" and "[일본 현지]" not in source:
                source = f"[일본 현지] {source}"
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
        print(f"[WARN] Google RSS 수집 실패 ({lang}): {type(exc).__name__}")
    return items


def rank_quake_priority(items: list[dict]) -> list[dict]:
    def score(item: dict) -> tuple[str, int]:
        blob = f"{item.get('title', '')} {item.get('desc', '')}".lower()
        hits = sum(1 for kw in QUAKE_FOLLOWUP_TERMS if kw.lower() in blob)
        return (item.get("date", ""), hits)
    return sorted(items, key=score, reverse=True)


def pick_thumbnail(region: str, seed_text: str, used: set[str], cat: str) -> str:
    if any(k in seed_text for k in ["지진", "후발지진", "주의정보", "대피"]):
        pool = THUMB_POOLS["quake"] + THUMB_POOLS[region]
    elif any(k in seed_text for k in ["콘서트", "공연", "눈축제", "BTS"]):
        pool = THUMB_POOLS["ent"] + THUMB_POOLS[region]
    elif cat == "상품·채널" or any(k in seed_text for k in ["항공", "협약", "회항"]):
        pool = THUMB_POOLS["biz"] + THUMB_POOLS[region]
    else:
        pool = THUMB_POOLS[region]
    idx = int(hashlib.md5(seed_text.encode("utf-8")).hexdigest(), 16) % len(pool)
    for offset in range(len(pool)):
        cand = pool[(idx + offset) % len(pool)]
        if cand not in used:
            used.add(cand)
            return cand
    return pool[idx]


def classify_category(text: str) -> str:
    if any(k in text for k in ["지진", "후발지진", "주의정보", "대피", "화재", "사고"]):
        return "재난·안전"
    if any(k in text for k in ["회항", "결항", "운휴", "항공", "공항", "교통"]):
        return "날씨·교통"
    if any(k in text for k in ["콘서트", "공연", "눈축제", "관광"]):
        return "관광·수요"
    return "상품·채널"


def dedupe_and_pick(
    items: list[dict],
    existing_titles: set[str],
    seen_urls: set[str],
    seen_signatures: list[set[str]],
    topic_counts: dict[str, int],
    limit: int,
    max_per_topic: int = 2,
) -> list[dict]:
    picked = []
    for item in items:
        if is_blocked_departure(item.get("title", ""), item.get("desc", "")):
            continue
        norm = re.sub(r"[^가-힣a-zA-Z0-9]", "", item["title"])[:20]
        if not norm or norm in existing_titles:
            continue
        u = normalize_url(item.get("url", ""))
        if u and u in seen_urls:
            continue
        if is_near_duplicate(item.get("title", ""), seen_signatures):
            continue
        topic = extract_topic_key(item.get("title", ""), item.get("desc", ""))
        if topic and topic_counts.get(topic, 0) >= max_per_topic:
            continue

        picked.append(item)
        existing_titles.add(norm)
        if u:
            seen_urls.add(u)
        toks = {
            x for x in re.findall(r"[가-힣a-z0-9]{2,}", (item.get("title", "")).lower())
            if x not in {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "발표", "보도"}
        }
        if toks:
            seen_signatures.append(toks)
        if topic:
            topic_counts[topic] = topic_counts.get(topic, 0) + 1
        if len(picked) >= limit:
            break
    return picked


def summarize_with_gemini(articles: list[dict], api_key: str) -> list[dict]:
    if not api_key or not articles:
        return articles
    prompt_items = [
        {"id": a["id"], "region": a["region"], "lang": a.get("lang", "ko"), "title": a["title"], "source": a["source"], "desc": a.get("desc", "")}
        for a in articles
    ]
    system_prompt = (
        "당신은 모두투어 일본 3팀 에디터입니다. 제공된 사실만 사용해 한국어 JSON 배열로 반환하세요. "
        "지진 기사는 대책·후속보도·주의정보 영향을 우선 반영하세요. "
        '형식: [{"id":"...","title":"한국어 제목","category":"재난·안전|날씨·교통|관광·수요|상품·채널","summary":"1~2문장 요약","point":"실무 포인트 1문장"}]'
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": json.dumps(prompt_items, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        enriched = json.loads(result["candidates"][0]["content"]["parts"][0]["text"])
        by_id = {e["id"]: e for e in enriched if isinstance(e, dict) and "id" in e}
        for a in articles:
            e = by_id.get(a["id"])
            if not e:
                continue
            if e.get("title"):
                a["title"] = e["title"].strip()
            if e.get("category"):
                a["category"] = e["category"].strip()
            if e.get("summary"):
                a["summary"] = e["summary"].strip()
            if e.get("point"):
                a["point"] = e["point"].strip()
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

    existing_titles = set()
    for d_key, issue in issues.items():
        if d_key == today_str:
            continue
        for art in issue.get("articles", []):
            norm = re.sub(r"[^가-힣a-zA-Z0-9]", "", art.get("title", ""))[:20]
            if norm:
                existing_titles.add(norm)

    seen_urls: set[str] = set()
    seen_signatures: list[set[str]] = []
    topic_counts: dict[str, int] = {}

    # 동경 4건: 동일 클러스터 최대 2건 제한
    tokyo_quake = rank_quake_priority(
        fetch_google_rss(RSS_QUERIES["tokyo"]["quake_ko"], "ko", 10)
        + fetch_google_rss(RSS_QUERIES["tokyo"]["quake_ja"], "ja", 10)
    )
    tokyo_ops = fetch_google_rss(RSS_QUERIES["tokyo"]["ops_ko"], "ko", 12)
    tokyo_picked = dedupe_and_pick(
        tokyo_ops + tokyo_quake, existing_titles, seen_urls, seen_signatures, topic_counts, limit=4, max_per_topic=2
    )
    if len(tokyo_picked) < 4:
        tokyo_picked += dedupe_and_pick(
            tokyo_quake + tokyo_ops, existing_titles, seen_urls, seen_signatures, topic_counts, limit=4 - len(tokyo_picked), max_per_topic=2
        )
    tokyo_picked = tokyo_picked[:4]

    # 북해도 4건: 동일 클러스터 최대 2건 제한(전체 지진·에어로케이 중복 방지)
    hok_quake = rank_quake_priority(
        fetch_google_rss(RSS_QUERIES["hokkaido"]["quake_ko"], "ko", 12)
        + fetch_google_rss(RSS_QUERIES["hokkaido"]["quake_ja"], "ja", 12)
    )
    hok_ops = fetch_google_rss(RSS_QUERIES["hokkaido"]["ops_ko"], "ko", 12)
    hokkaido_picked = dedupe_and_pick(
        hok_ops + hok_quake, existing_titles, seen_urls, seen_signatures, topic_counts, limit=4, max_per_topic=2
    )
    if len(hokkaido_picked) < 4:
        hokkaido_picked += dedupe_and_pick(
            hok_quake + hok_ops, existing_titles, seen_urls, seen_signatures, topic_counts, limit=4 - len(hokkaido_picked), max_per_topic=2
        )
    hokkaido_picked = hokkaido_picked[:4]

    if not tokyo_picked and not hokkaido_picked:
        print("[WARN] 수집된 기사가 없어 기존 데이터를 유지합니다.")
        return

    new_articles = []
    used_thumbs: set[str] = set()

    for region, picked in [("tokyo", tokyo_picked), ("hokkaido", hokkaido_picked)]:
        for idx, item in enumerate(picked, start=1):
            cat = classify_category(f"{item['title']} {item['desc']}")
            thumb = pick_thumbnail(region, f"{today_str}-{region}-{item['title']}", used_thumbs, cat)
            region_name = "동경·관동" if region == "tokyo" else "북해도(총괄)"
            summary = item["desc"] if len(item["desc"]) >= 30 else f"{item['title']}. {item['source']} 보도 기준 주요 {region_name} 지역 이슈입니다."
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
                "thumbnail": thumb,
                "desc": item["desc"],
                "lang": item["lang"],
            })

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        new_articles = summarize_with_gemini(new_articles, gemini_key)

    for art in new_articles:
        art.pop("desc", None)
        art.pop("lang", None)

    issues[today_str] = {
        "issueLabel": format_issue_label(kst_today),
        "articles": new_articles,
    }

    sorted_dates = sorted(issues.keys(), reverse=True)[:MAX_ARCHIVE_DAYS]
    data["defaultDate"] = sorted_dates[0]
    data["issues"] = {d: issues[d] for d in sorted_dates}

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] {today_str} 브리핑 업데이트 완료 (총 {len(new_articles)}건)")


if __name__ == "__main__":
    main()
