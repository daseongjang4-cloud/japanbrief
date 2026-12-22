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
        "ko": "(도쿄 OR 간토 OR 나리타 OR 하네다) (지진 OR 후발지진 OR 주의정보 OR 항공 OR 회항 OR 돔투어 OR 월드투어) -부산 -김해 -영남권 when:4d",
        "ja": "(東京 OR 関東 OR 成田 OR 羽田) (地震 OR 後発地震 OR 注意情報 OR 空港 OR 予約 OR 運休) when:4d",
    },
    "hokkaido": {
        "ko": "(북해도 OR 홋카이도 OR 삿포로 OR 신치토세) (지진 OR 후발지진 OR 주의정보 OR 항공 OR 눈축제 OR 돔투어) -부산 -김해 -영남권 when:4d",
        "ja": "(北海道 OR 札幌 OR 新千歳) (地震 OR 後発地震 OR 注意情報 OR 観光 OR 年末年始 OR 運休) when:4d",
    },
}

EXCLUDE_EVENT_TERMS = {
    "팬미팅", "토크쇼", "live & talk", "live&talk", "쇼케이스", "사인회", "팬콘",
    "소극장", "클럽공연", "버스킹", "강연회", "열애", "결혼", "이혼", "화보", "티저",
    "ファンミ", "トークショー", "ミニライブ", "熱愛", "グラビア",
}
BLACKLIST_ARTISTS = {"김필", "kim feel"}

SUPERSTAR_TERMS = {
    "빅뱅", "bigbang", "방탄", "bts", "블랙핑크", "blackpink", "세븐틴", "seventeen",
    "아이유", "iu", "트와이스", "twice", "뉴진스", "newjeans", "에스파", "aespa",
}
MEGA_VENUE_TERMS = {
    "돔투어", "돔 투어", "월드투어", "월드 투어", "스타디움", "도쿄돔", "도쿄 돔",
    "국립경기장", "아레나", "내한", "ドームツアー", "ワールドツアー", "東京ドーム", "スタジアム",
}
ENT_TERMS = {"공연", "콘서트", "내한", "투어", "연예", "가수", "아이돌", "ライブ", "コンサート", "ツアー"}

BLOCK_NOISE_TERMS = [
    "부산~", "부산-", "김해~", "김해-", "부산 출발", "김해 출발",
    "영남권", "대구~", "광주~", "무안~", "제주~",
    "단수", "생활고", "sos", "의회", "출장 논란", "의원", "독일", "포츠담", "싱가포르", "수곡동",
]
JAPAN_ANCHOR_TERMS = {
    "tokyo": ["도쿄", "동경", "관동", "나리타", "하네다", "요코하마", "치바", "난카이", "東京", "関東", "成田", "羽田"],
    "hokkaido": ["북해도", "홋카이도", "삿포로", "신치토세", "오타루", "구시로", "네무로", "요이치", "北海道", "札幌", "千歳"],
}
FOLLOWUP_TERMS = ["후발지진", "주의정보", "대피", "대비", "복구", "난방", "점검", "운휴", "예약", "後発地震", "注意情報", "避難"]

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


def has_japanese_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", text or ""))


def _contains_any(text: str, terms: set[str] | list[str]) -> bool:
    low = text.lower()
    return any(t.lower() in low for t in terms)


def translate_ja_to_ko_fallback(text: str) -> str:
    if not text or not has_japanese_kana(text):
        return text
    try:
        q = urllib.parse.quote(text[:400])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=ko&dt=t&q={q}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        translated = "".join(part[0] for part in data[0] if part and part[0]).strip()
        return translated or text
    except Exception:
        return text


def is_allowed_article(region: str, title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    if _contains_any(blob, BLOCK_NOISE_TERMS):
        return False
    if _contains_any(blob, BLACKLIST_ARTISTS) or _contains_any(blob, EXCLUDE_EVENT_TERMS):
        return False
    if not _contains_any(blob, JAPAN_ANCHOR_TERMS.get(region, [])):
        return False
    if _contains_any(blob, ENT_TERMS):
        return _contains_any(blob, SUPERSTAR_TERMS) and _contains_any(blob, MEGA_VENUE_TERMS)
    return True


def normalize_url(url: str) -> str:
    p = urllib.parse.urlparse(url or "")
    return f"{p.netloc}{p.path}".rstrip("/").lower()


def extract_topic_key(title: str, summary: str = "") -> str:
    blob = f"{title} {summary}".lower()
    if "에어로케이" in blob and ("교육" in blob or "협약" in blob or "방한" in blob):
        return "cluster:aerok_edu"
    if "아시아나" in blob and ("교신" in blob or "기장" in blob or "조종사" in blob):
        return "cluster:asiana_comm"
    if re.search(r"지진|후발지진|강진|여진|쓰나미|地震|津波|後発地震", blob):
        return "cluster:earthquake_followup"
    toks = [
        t for t in re.findall(r"[가-힣a-z0-9]{2,}", blob)
        if t not in {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "발표", "보도"}
    ]
    return "topic:" + "_".join(sorted(set(toks))[:3]) if toks else ""


def is_near_duplicate(title: str, seen_sigs: list[set[str]], threshold: float = 0.55) -> bool:
    toks = {
        t for t in re.findall(r"[가-힣a-z0-9]{2,}", (title or "").lower())
        if t not in {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "발표", "보도"}
    }
    if not toks:
        return False
    for prev in seen_sigs:
        if len(toks & prev) / len(toks | prev) >= threshold:
            return True
    return False


def fetch_google_rss(query: str, lang: str = "ko", max_items: int = 12) -> list[dict]:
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
            raw_title = strip_html(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = strip_html(node.findtext("description") or "")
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
        hits = sum(1 for kw in FOLLOWUP_TERMS if kw.lower() in blob)
        return (item.get("date", ""), hits)
    return sorted(items, key=score, reverse=True)


def pick_thumbnail(region: str, seed_text: str, used: set[str], cat: str) -> str:
    if any(k in seed_text for k in ["지진", "후발지진", "주의정보", "대피"]):
        pool = THUMB_POOLS["quake"] + THUMB_POOLS[region]
    elif cat == "관광·수요":
        pool = THUMB_POOLS["ent"] + THUMB_POOLS[region]
    elif cat == "날씨·교통":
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
    if any(k in text for k in ["지진", "후발지진", "주의정보", "대피", "화재", "침몰", "사고"]):
        return "재난·안전"
    if any(k in text for k in ["회항", "결항", "운휴", "항공", "예약", "직항"]):
        return "날씨·교통"
    if any(k in text for k in ["돔투어", "월드투어", "콘서트", "눈축제", "bts", "빅뱅"]):
        return "관광·수요"
    return "상품·채널"


def pick_region_4(
    region: str,
    ko_items: list[dict],
    ja_items: list[dict],
    existing_titles: set[str],
    seen_urls: set[str],
    seen_sigs: list[set[str]],
    topic_counts: dict[str, int],
    ja_quota: int = 1,
    max_per_topic: int = 2,
) -> list[dict]:
    picked: list[dict] = []

    def try_add(pool: list[dict], limit: int) -> int:
        added = 0
        for item in pool:
            if added >= limit:
                break
            if not is_allowed_article(region, item.get("title", ""), item.get("desc", "")):
                continue
            norm = re.sub(r"[^가-힣a-zA-Z0-9]", "", item["title"])[:20]
            if not norm or norm in existing_titles:
                continue
            u = normalize_url(item.get("url", ""))
            if u and u in seen_urls:
                continue
            if is_near_duplicate(item.get("title", ""), seen_sigs):
                continue
            tkey = extract_topic_key(item.get("title", ""), item.get("desc", ""))
            if tkey and topic_counts.get(tkey, 0) >= max_per_topic:
                continue

            picked.append(item)
            existing_titles.add(norm)
            if u:
                seen_urls.add(u)
            toks = {
                t for t in re.findall(r"[가-힣a-z0-9]{2,}", (item.get("title", "")).lower())
                if t not in {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "발표", "보도"}
            }
            if toks:
                seen_sigs.append(toks)
            if tkey:
                topic_counts[tkey] = topic_counts.get(tkey, 0) + 1
            added += 1
        return added

    try_add(ja_items, ja_quota)
    try_add(ko_items, 4 - len(picked))
    if len(picked) < 4:
        try_add(ja_items + ko_items, 4 - len(picked))
    return picked[:4]


def summarize_with_gemini(articles: list[dict], api_key: str) -> list[dict]:
    if not api_key or not articles:
        return articles
    prompt_items = [
        {"id": a["id"], "region": a["region"], "lang": a.get("lang", "ko"), "title": a["title"], "source": a["source"], "desc": a.get("desc", "")}
        for a in articles
    ]
    system_prompt = (
        "당신은 모두투어 일본 3팀 에디터입니다. 제공된 사실만 사용해 한국어 JSON 배열로 반환하세요. "
        "lang이 'ja'인 일본 현지 뉴스는 title, summary, point 모두 자연스러운 한국어로 번역하세요. "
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
            for k in ("title", "category", "summary", "point"):
                if e.get(k):
                    a[k] = e[k].strip()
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
    seen_sigs: list[set[str]] = []
    topic_counts: dict[str, int] = {}

    tokyo_ko = rank_followup_priority(fetch_google_rss(RSS_QUERIES["tokyo"]["ko"], "ko", 14))
    tokyo_ja = rank_followup_priority(fetch_google_rss(RSS_QUERIES["tokyo"]["ja"], "ja", 10))
    hok_ko = rank_followup_priority(fetch_google_rss(RSS_QUERIES["hokkaido"]["ko"], "ko", 14))
    hok_ja = rank_followup_priority(fetch_google_rss(RSS_QUERIES["hokkaido"]["ja"], "ja", 10))

    tokyo_picked = pick_region_4("tokyo", tokyo_ko, tokyo_ja, existing_titles, seen_urls, seen_sigs, topic_counts, ja_quota=1, max_per_topic=2)
    hokkaido_picked = pick_region_4("hokkaido", hok_ko, hok_ja, existing_titles, seen_urls, seen_sigs, topic_counts, ja_quota=1, max_per_topic=2)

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

    final_articles = []
    for art in new_articles:
        for k in ("title", "summary", "point"):
            if has_japanese_kana(art.get(k, "")):
                art[k] = translate_ja_to_ko_fallback(art[k])
        art.pop("desc", None)
        art.pop("lang", None)
        # 번역 후에도 가나가 남아 있으면 제외
        if has_japanese_kana(art.get("title", "")):
            continue
        final_articles.append(art)

    if not final_articles:
        print("[WARN] 번역 완료된 기사가 없어 기존 데이터를 유지합니다.")
        return

    issues[today_str] = {
        "issueLabel": format_issue_label(kst_today),
        "articles": final_articles,
    }

    sorted_dates = sorted(issues.keys(), reverse=True)[:MAX_ARCHIVE_DAYS]
    data["defaultDate"] = sorted_dates[0]
    data["issues"] = {d: issues[d] for d in sorted_dates}

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] {today_str} 브리핑 업데이트 완료 (총 {len(final_articles)}건)")


if __name__ == "__main__":
    main()
