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
MAX_AGE_DAYS = 2
MAX_EVENT_AGE_DAYS = 5

THUMB_POOLS = {
    "tokyo": [
        "https://images.unsplash.com/photo-1540959733332-eab4deabeeaf?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1503899036084-c55cdd92da26?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1513407030348-c983a97b98d8?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1536098561742-ca998e48cbcc?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1493976040374-85c8e12f0c0e?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1524413840807-0c3cb6fa808d?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1542640244-7e672d6cef4e?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1504109586057-7a2ae83d1338?auto=format&fit=crop&w=900&q=80",
    ],
    "hokkaido": [
        "https://images.unsplash.com/photo-1548777123-e216912df7d5?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1517299321609-52687d1bc55a?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1542051841857-5f90071e7989?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1491002052546-bf38f186af56?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1578271887552-5ac3a72752bc?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1545569341-9eb8b30979d9?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1516466723877-e4ec1d736c8a?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1483921020237-2ff51e8e4b22?auto=format&fit=crop&w=900&q=80",
    ],
    "quake": [
        "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1504711434969-e33886168f5c?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1529107386315-e1a2ed48a620?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1544620347-c4fd4a3d5957?auto=format&fit=crop&w=900&q=80",
    ],
    "ent": [
        "https://images.unsplash.com/photo-1540039155733-5bb30b53aa14?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1470229722913-7c0e2dbbafd3?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1501281668745-f7f57925c3b4?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1459749411175-04bf5292ceea?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1464375117522-1311d6a5b81f?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1533174072545-7a4b6ad7a6c3?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1506157786151-b8491531f063?auto=format&fit=crop&w=900&q=80",
    ],
    "biz": [
        "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1526304640581-d334cdbbf45e?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1554224155-6726b3ff858f?auto=format&fit=crop&w=900&q=80",
    ],
    "pol": [
        "https://images.unsplash.com/photo-1529107386315-e1a2ed48a620?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1541872703-74c5e44368f9?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1507679799987-c73779587ccf?auto=format&fit=crop&w=900&q=80",
    ],
}

RSS_QUERIES = {
    "tokyo": {
        "incident_ko": "(도쿄 OR 간토 OR 나리타 OR 하네다 OR 요코하마) (지진 OR 쓰나미 OR 화재 OR 사고 OR 사망 OR 부상 OR 결항 OR 운휴 OR 통제) -부산 -김해 -영남권 -아시아나 when:2d",
        "incident_ja": "(東京 OR 関東 OR 成田 OR 羽田) (地震 OR 津波 OR 火災 OR 事故 OR 死傷 OR 運休 OR 通行止め) when:2d",
        "ops_ko": "(도쿄 OR 청주) (폭설 OR 결빙 OR 지연 OR 대피 OR 경보 OR 휴장) -부산 -김해 -아시아나 when:2d",
        "event_ko": "(도쿄 OR 도쿄돔 OR 국립경기장 OR 마쿠하리) (내한 OR 돔투어 OR 월드투어 OR 페스티벌 OR 콘서트) -열애 -화보 when:5d",
        "event_ja": "(東京ドーム OR 国立競技場 OR 幕張メッセ OR さいたまスーパーアリーナ) (来日 OR ワールドツアー OR フェス OR スタジアム) -熱愛 -グラビア when:5d",
    },
    "hokkaido": {
        "incident_ko": "(북해도 OR 홋카이도 OR 삿포로 OR 신치토세 OR 오타루) (지진 OR 후발지진 OR 쓰나미 OR 화재 OR 사고 OR 침몰 OR 조난 OR 운휴) -부산 -김해 -아시아나 when:2d",
        "incident_ja": "(北海道 OR 札幌 OR 新千歳 OR 釧路 OR 根室) (地震 OR 後発地震 OR 津波 OR 火災 OR 事故 OR 運休 OR 避難) when:2d",
        "ops_ko": "(북해도 OR 홋카이도 OR 청주) (폭설 OR 한파 OR 결항 OR 도로통제 OR 휴장) -부산 -김해 -아시아나 when:2d",
        "event_ko": "(삿포로 OR 홋카이도 OR 북해도) (돔투어 OR 월드투어 OR 페스티벌 OR 눈축제 OR 콘서트) -열애 -화보 when:5d",
        "event_ja": "(プレミストドーム OR 札幌ドーム OR 真駒内セキスイハイムアイスアリーナ OR さっぽろ雪まつり) (来日 OR ツアー OR フェス) -熱愛 -グラビア when:5d",
    },
}

HIGH_PRIORITY_TERMS = [
    "사망", "부상", "인명", "화재", "침몰", "추락", "충돌", "탈선", "대피", "조난",
    "후발지진", "쓰나미", "결항", "운휴", "통제", "휴장", "死傷", "火災", "運休", "避難",
]

BLOCK_GOSSIP_TERMS = [
    "열애", "결혼", "이혼", "논란", "악플", "화보", "티저", "컴백쇼케이스",
    "시청률", "포토월", "예능게스트", "이적료", "부상복귀", "은퇴", "시구",
    "熱愛", "グラビア", "結婚", "離婚",
]

BLOCK_DEPARTURE_TERMS = [
    "부산~", "부산-", "김해~", "김해-", "부산 출발", "김해 출발",
    "영남권", "대구~", "대구 출발", "광주~", "무안~", "제주~", "아시아나",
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


def is_fresh_article(pub_date_str: str, max_days: int = MAX_AGE_DAYS) -> bool:
    try:
        art_date = datetime.date.fromisoformat(pub_date_str)
        return (now_kst().date() - art_date).days <= max_days
    except Exception:
        return True


def has_japanese_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", text or ""))


def has_cjk_kanji(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def needs_translation(text: str, lang: str = "ko") -> bool:
    if not text:
        return False
    if has_japanese_kana(text):
        return True
    return lang == "ja" and has_cjk_kanji(text)


def translate_with_google(chunk: str) -> str:
    q = urllib.parse.quote(chunk)
    url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=ko&dt=t&q={q}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return "".join(part[0] for part in data[0] if part and part[0]).strip()


def translate_with_mymemory(chunk: str) -> str:
    q = urllib.parse.quote(chunk)
    url = f"https://api.mymemory.translated.net/get?q={q}&langpair=ja|ko"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = (data.get("responseData") or {}).get("translatedText", "").strip()
    if "MYMEMORY WARNING" in text.upper():
        return ""
    return text


def translate_ja_to_ko_fallback(text: str) -> str:
    if not text:
        return text
    chunks = [text[i:i + 350] for i in range(0, len(text), 350)]
    results = []
    for chunk in chunks:
        translated = ""
        try:
            translated = translate_with_google(chunk)
        except Exception:
            pass
        if not translated or translated == chunk:
            try:
                translated = translate_with_mymemory(chunk)
            except Exception:
                pass
        results.append(translated or chunk)
    return " ".join(results).strip()


def is_usable_image_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    lower = url.lower()
    blocked = ["googleusercontent.com", "news.google.com", "gstatic.com", "logo", "favicon", "1x1", "sprite", "banner_default"]
    return not any(b in lower for b in blocked)


def extract_og_image(article_url: str) -> str:
    if not article_url or not article_url.startswith("http") or "news.google.com" in article_url:
        return ""
    try:
        req = urllib.request.Request(article_url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=5) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype:
                return ""
            raw_html = resp.read(150000).decode("utf-8", errors="ignore")
        patterns = [
            r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image|twitter:image:src)["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image|twitter:image:src)["\']',
        ]
        for pat in patterns:
            m = re.search(pat, raw_html, re.IGNORECASE)
            if m:
                candidate = urllib.parse.urljoin(article_url, html.unescape(m.group(1).strip()))
                if is_usable_image_url(candidate):
                    return candidate
    except Exception:
        pass
    return ""


def is_blocked_article(title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    if any(term.lower() in blob for term in BLOCK_GOSSIP_TERMS):
        return True
    if any(term.lower() in blob for term in BLOCK_DEPARTURE_TERMS):
        return True
    return False


def normalize_url(url: str) -> str:
    p = urllib.parse.urlparse(url or "")
    return f"{p.netloc}{p.path}".rstrip("/").lower()


def extract_topic_key(title: str, summary: str = "") -> str:
    blob = f"{title} {summary}".lower()
    clusters = [
        ("earthquake_hokkaido", r"지진|후발지진|강진|여진|쓰나미|地震|津波|後発地震"),
        ("airline_trinity_haneda", r"트리니티항공|부산.{0,8}하네다|신규 취항"),
        ("fire_accident_hokkaido", r"화재|침몰|사고|충돌|탈선|조난|火災"),
        ("transport_shutdown", r"결항|운휴|통제|휴장|運休|通行止め"),
        ("ai_basic_act", r"ai기본법|규제|과태료"),
    ]
    for key, pat in clusters:
        if re.search(pat, blob):
            return key
    t = re.sub(r"\[[^\]]*\]|\([^\)]*\)", " ", title or "")
    t = re.sub(r"[-|–—]\s*[가-힣A-Za-z0-9·\s]+$", "", t)
    toks = re.findall(r"[가-힣a-z0-9]{2,}|[一-龥ぁ-ゔァ-ヴー]{2,}", t.lower())
    stop = {"일본", "홋카이도", "북해도", "도쿄", "동경", "삿포로", "기사", "단독", "주의", "일주일", "규모"}
    core = sorted({x for x in toks if x not in stop})[:3]
    return "topic:" + "_".join(core) if core else ""


def fetch_google_rss(query: str, lang: str = "ko", max_items: int = 12, max_days: int = MAX_AGE_DAYS) -> list[dict]:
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
            if is_blocked_article(raw_title, desc):
                continue
            source_el = node.find("source")
            source_clean = strip_html(source_el.text) if source_el is not None and source_el.text else ""
            source = source_clean or ("일본 언론" if lang == "ja" else "주요 언론")
            if lang == "ja" and "[일본 현지]" not in source:
                source = f"[일본 현지] {source}"
            if source_clean and raw_title.endswith(f" - {source_clean}"):
                title = raw_title[: -(len(source_clean) + 3)].strip()
            elif " - " in raw_title:
                title = re.sub(r"\s*-\s*[^-]+$", "", raw_title).strip()
            else:
                title = raw_title
            if desc and source_clean and desc.endswith(source_clean):
                desc = desc[: -len(source_clean)].strip()
            try:
                pub_date = parsedate_to_datetime(pub_raw).strftime("%Y-%m-%d")
            except Exception:
                pub_date = now_kst().strftime("%Y-%m-%d")
            if not is_fresh_article(pub_date, max_days=max_days):
                continue
            if title and link:
                items.append({
                    "title": title,
                    "url": link,
                    "source": source,
                    "date": pub_date,
                    "desc": desc,
                    "rss_image": "",
                    "lang": lang,
                })
    except Exception as exc:
        print(f"[WARN] Google RSS 수집 실패 ({lang}): {type(exc).__name__}")
    return items


def fetch_yahoo_jp_rss(rss_url: str, max_items: int = 12, max_days: int = MAX_AGE_DAYS) -> list[dict]:
    req = urllib.request.Request(rss_url, headers=HEADERS)
    items = []
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
        for node in root.findall("./channel/item")[:max_items]:
            title = strip_html(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = strip_html(node.findtext("description") or "")
            if is_blocked_article(title, desc):
                continue
            try:
                pub_date = parsedate_to_datetime(pub_raw).strftime("%Y-%m-%d")
            except Exception:
                pub_date = now_kst().strftime("%Y-%m-%d")
            if not is_fresh_article(pub_date, max_days=max_days):
                continue
            if title and link:
                items.append({
                    "title": title,
                    "url": link,
                    "source": "[일본 현지] Yahoo!ニュース",
                    "date": pub_date,
                    "desc": desc,
                    "rss_image": "",
                    "lang": "ja",
                })
    except Exception as exc:
        print(f"[WARN] Yahoo JP RSS 수집 실패: {type(exc).__name__}")
    return items


def rank_incident_priority(items: list[dict]) -> list[dict]:
    def score(item: dict) -> tuple[str, int]:
        blob = f"{item.get('title', '')} {item.get('desc', '')}".lower()
        hits = sum(1 for kw in HIGH_PRIORITY_TERMS if kw.lower() in blob)
        return (item.get("date", ""), hits)
    return sorted(items, key=score, reverse=True)


def pick_unique_thumbnail(region: str, seed_text: str, used_thumbs: set[str], extracted_url: str, category: str = "") -> str:
    if extracted_url and extracted_url not in used_thumbs and is_usable_image_url(extracted_url):
        used_thumbs.add(extracted_url)
        return extracted_url

    text = seed_text.lower()
    if any(k in text for k in ["지진", "후발지진", "쓰나미", "대피", "여진", "낙석", "화재", "침몰", "사고", "地震", "津波", "避難", "火災"]):
        pool = THUMB_POOLS["quake"] + THUMB_POOLS[region]
    elif any(k in text for k in ["콘서트", "공연", "투어", "페스티벌", "라이브", "내한", "ライブ", "コンサート"]):
        pool = THUMB_POOLS["ent"] + THUMB_POOLS[region]
    elif category == "경제·시사" or any(k in text for k in ["항공", "운휴", "환율", "엔화", "공항", "결항"]):
        pool = THUMB_POOLS["biz"] + THUMB_POOLS[region]
    elif category == "정치·안보":
        pool = THUMB_POOLS["pol"] + THUMB_POOLS[region]
    else:
        pool = THUMB_POOLS["tokyo"] + THUMB_POOLS["hokkaido"] if region == "tokyo" else THUMB_POOLS["hokkaido"] + THUMB_POOLS["tokyo"]

    start_idx = int(hashlib.md5(seed_text.encode("utf-8")).hexdigest(), 16) % len(pool)
    for offset in range(len(pool)):
        candidate = pool[(start_idx + offset) % len(pool)]
        if candidate not in used_thumbs:
            used_thumbs.add(candidate)
            return candidate
    return pool[start_idx]


def classify_category(text: str) -> str:
    if any(k in text for k in ["지진", "후발지진", "쓰나미", "대피", "여진", "화재", "침몰", "사고", "사망", "부상", "地震", "津波", "避難", "火災"]):
        return "정치·안보"
    if any(k in text for k in ["환율", "엔화", "물가", "항공", "운휴", "결항", "통제", "휴장", "경제", "経済", "運休"]):
        return "경제·시사"
    return "관광·이벤트"


def default_point(region: str, category: str) -> str:
    if category == "정치·안보":
        return "사건·사고 및 재난 후속 경보·대피 동선과 현장 통제 변동을 즉시 확인해 고객 안내에 반영하세요."
    if category == "경제·시사":
        return "결항·운휴·도로 통제 및 환율 변동을 점검해 출발 임박 팀의 대체 노선과 안내를 준비하세요."
    if region == "tokyo":
        return "도쿄·수도권 안전·교통 이슈 및 대형 행사 주변 혼잡을 반영해 이동 버퍼를 안내하세요."
    return "북해도·삿포로 안전·기상·JR 운행 이슈를 상품 상담 및 현장 가이드에 즉시 공유하세요."


def dedupe_and_pick(
    items: list[dict],
    existing_titles: set[str],
    seen_urls: set[str],
    topic_counts: dict[str, int],
    limit: int = 2,
    max_per_topic: int = 1,
) -> list[dict]:
    picked = []
    for item in items:
        if is_blocked_article(item.get("title", ""), item.get("desc", "")):
            continue
        norm = re.sub(r"[^가-힣ぁ-んァ-ン一-龥a-zA-Z0-9]", "", item["title"])[:20]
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
        "당신은 모두투어 일본 3팀 에디터입니다. 각 기사를 한국어 JSON 배열로 반환하세요. "
        "반드시 제공된 title과 desc에 있는 사실만 사용하고 없는 사실·숫자·업체명·일정은 절대 지어내지 마세요. "
        "사건·사고·재해·교통차질의 핵심 팩트(원인, 피해, 통제 여부)를 속도감 있게 작성하세요. "
        "lang이 'ja'인 일본 현지 뉴스는 title, summary, point 모두 자연스러운 한국어로 번역하세요. "
        '형식: [{"id":"...","title":"한국어 제목","category":"정치·안보|경제·시사|관광·이벤트","summary":"사실 중심 1~2문장 한국어 요약","point":"실무 관점 1문장 인사이트"}]'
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
        text = result["candidates"][0]["content"]["parts"][0]["text"]
        enriched = json.loads(text)
        by_id = {e["id"]: e for e in enriched if isinstance(e, dict) and "id" in e}
        for a in articles:
            e = by_id.get(a["id"])
            if not e:
                continue
            if e.get("title"):
                a["title"] = e["title"].strip()
            if e.get("category") in {"정치·안보", "경제·시사", "관광·이벤트"}:
                a["category"] = e["category"]
            if e.get("summary"):
                a["summary"] = e["summary"].strip()
            if e.get("point"):
                a["point"] = e["point"].strip()
        print("[INFO] Gemini 번역 및 요약 완료")
    except Exception as exc:
        print(f"[WARN] Gemini 호출 실패(백업 번역 사용): {type(exc).__name__}")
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
            norm = re.sub(r"[^가-힣ぁ-んァ-ン一-龥a-zA-Z0-9]", "", art.get("title", ""))[:20]
            if norm:
                existing_titles.add(norm)

    seen_urls: set[str] = set()
    topic_counts: dict[str, int] = {}

    # 동경 4건: 사건·사고/재해(ko/ja) 우선 + 교통/통제 + 빅이벤트 보조
    tokyo_incident = (
        rank_incident_priority(fetch_google_rss(RSS_QUERIES["tokyo"]["incident_ko"], "ko", 12, MAX_AGE_DAYS))
        + rank_incident_priority(fetch_google_rss(RSS_QUERIES["tokyo"]["incident_ja"], "ja", 12, MAX_AGE_DAYS))
    )
    tokyo_ops = (
        fetch_google_rss(RSS_QUERIES["tokyo"]["ops_ko"], "ko", 10, MAX_AGE_DAYS)
        + fetch_yahoo_jp_rss("https://news.yahoo.co.jp/rss/topics/domestic.xml", 10, MAX_AGE_DAYS)
    )
    tokyo_events = (
        fetch_google_rss(RSS_QUERIES["tokyo"]["event_ko"], "ko", 8, MAX_EVENT_AGE_DAYS)
        + fetch_google_rss(RSS_QUERIES["tokyo"]["event_ja"], "ja", 8, MAX_EVENT_AGE_DAYS)
    )

    tokyo_picked = (
        dedupe_and_pick(tokyo_incident, existing_titles, seen_urls, topic_counts, limit=2, max_per_topic=1)
        + dedupe_and_pick(tokyo_ops, existing_titles, seen_urls, topic_counts, limit=1, max_per_topic=1)
        + dedupe_and_pick(tokyo_events, existing_titles, seen_urls, topic_counts, limit=1, max_per_topic=1)
    )
    if len(tokyo_picked) < 4:
        tokyo_picked += dedupe_and_pick(tokyo_incident + tokyo_ops + tokyo_events, existing_titles, seen_urls, topic_counts, limit=4 - len(tokyo_picked), max_per_topic=2)
    tokyo_picked = tokyo_picked[:4]

    # 북해도 4건: 사건·사고/재해(ko/ja) 우선 + 기상/도로·JR 통제 + 이벤트 보조
    hok_incident = (
        rank_incident_priority(fetch_google_rss(RSS_QUERIES["hokkaido"]["incident_ko"], "ko", 12, MAX_AGE_DAYS))
        + rank_incident_priority(fetch_google_rss(RSS_QUERIES["hokkaido"]["incident_ja"], "ja", 12, MAX_AGE_DAYS))
    )
    hok_ops = (
        fetch_google_rss(RSS_QUERIES["hokkaido"]["ops_ko"], "ko", 10, MAX_AGE_DAYS)
        + fetch_yahoo_jp_rss("https://news.yahoo.co.jp/rss/topics/local.xml", 10, MAX_AGE_DAYS)
    )
    hok_events = (
        fetch_google_rss(RSS_QUERIES["hokkaido"]["event_ko"], "ko", 8, MAX_EVENT_AGE_DAYS)
        + fetch_google_rss(RSS_QUERIES["hokkaido"]["event_ja"], "ja", 8, MAX_EVENT_AGE_DAYS)
    )

    hokkaido_picked = (
        dedupe_and_pick(hok_incident, existing_titles, seen_urls, topic_counts, limit=2, max_per_topic=1)
        + dedupe_and_pick(hok_ops, existing_titles, seen_urls, topic_counts, limit=1, max_per_topic=1)
        + dedupe_and_pick(hok_events, existing_titles, seen_urls, topic_counts, limit=1, max_per_topic=1)
    )
    if len(hokkaido_picked) < 4:
        hokkaido_picked += dedupe_and_pick(hok_incident + hok_ops + hok_events, existing_titles, seen_urls, topic_counts, limit=4 - len(hokkaido_picked), max_per_topic=2)
    hokkaido_picked = hokkaido_picked[:4]

    if not tokyo_picked and not hokkaido_picked:
        print("[WARN] 수집된 기사가 없어 기존 데이터를 유지합니다.")
        return

    new_articles = []
    used_thumbs: set[str] = set()

    for region, picked in [("tokyo", tokyo_picked), ("hokkaido", hokkaido_picked)]:
        for idx, item in enumerate(picked, start=1):
            cat = classify_category(f"{item['title']} {item['desc']}")
            extracted_img = item.get("rss_image") or extract_og_image(item["url"])
            thumb = pick_unique_thumbnail(region, f"{today_str}-{region}-{item['title']}", used_thumbs, extracted_img, cat)
            region_name = "동경·관동" if region == "tokyo" else "북해도(총괄)"
            summary = item["desc"] if len(item["desc"]) >= 35 else f"{item['title']}. {item['source']} 보도 기준 주요 {region_name} 지역 이슈입니다."
            new_articles.append({
                "id": f"{region}-{today_str.replace('-', '')}-{idx:02d}",
                "region": region,
                "category": cat,
                "lead": region == "tokyo" and idx == 1,
                "title": item["title"],
                "summary": summary,
                "point": default_point(region, cat),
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
        lang = art.get("lang", "ko")
        if needs_translation(art.get("title", ""), lang):
            art["title"] = translate_ja_to_ko_fallback(art["title"])
        if needs_translation(art.get("summary", ""), lang):
            art["summary"] = translate_ja_to_ko_fallback(art["summary"])
        if needs_translation(art.get("point", ""), lang):
            art["point"] = translate_ja_to_ko_fallback(art["point"])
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
