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
MAX_AGE_DAYS = 3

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
        "quake_ko": "(도쿄 OR 간토 OR 난카이) (후발지진 OR 주의정보 OR 대피 OR 대비 OR 매뉴얼 OR 복구) when:4d",
        "quake_ja": "(東京 OR 関東 OR 南海トラフ) (後発地震 OR 注意情報 OR 避難 OR 対策 OR 復旧) when:4d",
        "ops_ko": "(도쿄 OR 나리타 OR 하네다 OR 청주) (적설 OR 결빙 OR 결항 OR 운휴 OR 통제 OR 사고 OR 화재) -부산 -김해 -영남권 -아시아나 when:4d",
    },
    "hokkaido": {
        "quake_ko": "(북해도 OR 홋카이도 OR 구시로 OR 네무로) (후발지진 OR 주의정보 OR 대피 OR 난방 OR 복구 OR 피해) when:4d",
        "quake_ja": "(北海道 OR 釧路 OR 根室 OR 札幌) (後発地震 OR 注意情報 OR 避難 OR 対策 OR 運休) when:4d",
        "ops_ko": "(북해도 OR 홋카이도 OR 삿포로 OR 청주) (폭설 OR 한파 OR 화재 OR 침몰 OR 결항 OR 도로통제) -부산 -김해 -영남권 -아시아나 when:4d",
    },
}

JAPAN_ANCHOR_TERMS = {
    "tokyo": [
        "도쿄", "동경", "관동", "나리타", "하네다", "요코하마", "치바", "가나가와",
        "사이타마", "후지산", "하코네", "닛코", "난카이", "東京", "関東", "成田", "羽田",
    ],
    "hokkaido": [
        "북해도", "홋카이도", "삿포로", "신치토세", "오타루", "구시로", "네무로",
        "요이치", "아사히카와", "하코다테", "노보리베츠", "北海道", "札幌", "釧路", "根室",
    ],
}

FOREIGN_NON_JAPAN_TERMS = [
    "독일", "포츠담", "프랑스", "영국", "미국", "중국", "대만", "싱가포르", "베트남",
    "수곡동", "청주시", "부산광역시", "대구광역시", "광주광역시",
]

BLOCK_TERMS = [
    "열애", "결혼", "이혼", "화보", "티저", "시청률", "포토월",
    "부산~", "부산-", "김해~", "김해-", "부산 출발", "김해 출발",
    "영남권", "대구~", "광주~", "무안~", "제주~", "아시아나",
]

QUAKE_FOLLOWUP_TERMS = [
    "후발지진", "주의정보", "대피", "대비", "매뉴얼", "복구", "난방", "점검", "통제",
    "後発地震", "注意情報", "避難", "対策", "復旧", "運休",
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


def is_blocked(title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    return any(term.lower() in blob for term in BLOCK_TERMS)


def is_valid_japan_brief_item(region: str, title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    has_anchor = any(t.lower() in blob for t in JAPAN_ANCHOR_TERMS.get(region, []))
    has_foreign = any(t.lower() in blob for t in FOREIGN_NON_JAPAN_TERMS)
    if has_foreign and not ("일본" in blob and any(k in blob for k in ["항공", "관광", "노선", "대사관"])):
        return False
    return has_anchor


def normalize_url(url: str) -> str:
    p = urllib.parse.urlparse(url or "")
    return f"{p.netloc}{p.path}".rstrip("/").lower()


def extract_topic_key(title: str, summary: str = "") -> str:
    blob = f"{title} {summary}".lower()
    clusters = [
        ("earthquake_followup", r"지진|후발지진|강진|여진|쓰나미|난카이|地震|津波|後発地震"),
        ("aerok_edu", r"에어로케이.*(교육|협약|방한)"),
        ("marine_fire", r"화재|침몰|조난|火災"),
        ("transport_ops", r"결항|운휴|통제|적설|폭설|運休"),
    ]
    for key, pat in clusters:
        if re.search(pat, blob):
            return key
    toks = re.findall(r"[가-힣a-z0-9]{2,}", title.lower())
    stop = {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "주의", "보도"}
    core = sorted({x for x in toks if x not in stop})[:3]
    return "topic:" + "_".join(core) if core else ""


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
            if is_blocked(raw_title, desc):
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
        print(f"[WARN] Google RSS 실패 ({lang}): {type(exc).__name__}")
    return items


def rank_followup_priority(items: list[dict]) -> list[dict]:
    def score(item: dict) -> tuple[str, int]:
        blob = f"{item.get('title', '')} {item.get('desc', '')}".lower()
        hits = sum(1 for kw in QUAKE_FOLLOWUP_TERMS if kw.lower() in blob)
        return (item.get("date", ""), hits)
    return sorted(items, key=score, reverse=True)


def pick_thumbnail(region: str, seed_text: str, used: set[str], cat: str) -> str:
    if "지진" in seed_text or "후발지진" in seed_text or "대피" in seed_text:
        pool = THUMB_POOLS["quake"] + THUMB_POOLS[region]
    elif cat == "경제·시사":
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
    if any(k in text for k in ["지진", "후발지진", "대피", "화재", "침몰", "사고", "주의정보"]):
        return "재난·안전"
    if any(k in text for k in ["결항", "운휴", "적설", "폭설", "통제", "공항"]):
        return "날씨·교통"
    return "관광·수요"


def dedupe_and_pick(
    region: str,
    items: list[dict],
    existing_titles: set[str],
    seen_urls: set[str],
    topic_counts: dict[str, int],
    limit: int,
    max_per_topic: int = 2,
) -> list[dict]:
    picked = []
    for item in items:
        if is_blocked(item.get("title", ""), item.get("desc", "")):
            continue
        if not is_valid_japan_brief_item(region, item.get("title", ""), item.get("desc", "")):
            continue
        norm = re.sub(r"[^가-힣a-zA-Z0-9]", "", item["title"])[:20]
        if not norm or norm in existing_titles:
            continue
        u = normalize_url(item.get("url", ""))
        if u and u in seen_urls:
            continue
        topic = extract_topic_key(item.get("title", ""), item.get("desc", ""))
        if topic and topic_counts.get(topic, 0) >= max_per_topic:
            continue
        picked.append(item)
        existing_titles.add(norm)
        if u:
            seen_urls.add(u)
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
        "지진 기사는 대책·후속보도·대피/교통 영향을 우선 반영하세요. "
        '형식: [{"id":"...","title":"한국어 제목","category":"재난·안전|날씨·교통|관광·수요","summary":"1~2문장 요약","point":"실무 대응 1문장"}]'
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
    topic_counts: dict[str, int] = {}

    tokyo_quake = rank_followup_priority(
        fetch_google_rss(RSS_QUERIES["tokyo"]["quake_ko"], "ko", 10)
        + fetch_google_rss(RSS_QUERIES["tokyo"]["quake_ja"], "ja", 10)
    )
    tokyo_ops = fetch_google_rss(RSS_QUERIES["tokyo"]["ops_ko"], "ko", 12)
    tokyo_picked = (
        dedupe_and_pick("tokyo", tokyo_quake, existing_titles, seen_urls, topic_counts, limit=1, max_per_topic=2)
        + dedupe_and_pick("tokyo", tokyo_ops, existing_titles, seen_urls, topic_counts, limit=3, max_per_topic=2)
    )[:4]

    hok_quake = rank_followup_priority(
        fetch_google_rss(RSS_QUERIES["hokkaido"]["quake_ko"], "ko", 12)
        + fetch_google_rss(RSS_QUERIES["hokkaido"]["quake_ja"], "ja", 12)
    )
    hok_ops = fetch_google_rss(RSS_QUERIES["hokkaido"]["ops_ko"], "ko", 12)
    hokkaido_picked = (
        dedupe_and_pick("hokkaido", hok_quake, existing_titles, seen_urls, topic_counts, limit=1, max_per_topic=2)
        + dedupe_and_pick("hokkaido", hok_ops, existing_titles, seen_urls, topic_counts, limit=3, max_per_topic=2)
    )[:4]

    if not tokyo_picked and not hokkaido_picked:
        print("[WARN] 수집된 기사가 없어 기존 데이터를 유지합니다.")
        return

    new_articles = []
    used_thumbs: set[str] = set()

    for region, picked in [("tokyo", tokyo_picked), ("hokkaido", hokkaido_picked)]:
        for idx, item in enumerate(picked, start=1):
            cat = classify_category(f"{item['title']} {item['desc']}")
            thumb = pick_thumbnail(region, f"{today_str}-{region}-{item['title']}", used_thumbs, cat)
            summary = item["desc"] if len(item["desc"]) >= 30 else f"{item['title']} ({item['source']})"
            new_articles.append({
                "id": f"{region}-{today_str.replace('-', '')}-{idx:02d}",
                "region": region,
                "category": cat,
                "lead": region == "tokyo" and idx == 1,
                "title": item["title"],
                "summary": summary,
                "point": "후속 경보·대피 동선 및 교통 통제 변동 여부를 출발 전 고객 안내에 반영하세요.",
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
