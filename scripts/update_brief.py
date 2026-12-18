import datetime
import hashlib
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

DATA_PATH = Path("data.json")
MAX_ARCHIVE_DAYS = 30

# 테마별 고화질 기본 사진 풀 (총 38장 — 하루 내 중복 없이 자동 배정)
THUMB_POOLS = {
    # 1. 도쿄·관동 (도심·관광지·근교)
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
    # 2. 북해도·홋카이도 (설경·오타루·온천)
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
    # 3. 연예·공연·페스티벌 (K팝 전반, 해외 가수 월드투어, 연말 콘서트·시상식)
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
    # 4. 스포츠·경기장 (J리그, B리그, 야구, 마라톤, 경마, 국제대회)
    "sports": [
        "https://images.unsplash.com/photo-1508098682722-e99c43a406b2?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1522778119026-d647f0596c20?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1551958219-acbc608c6377?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1540747913346-19e32dc3e97e?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1638569775042-ad07849118a0?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1575361204480-aadea25e6e68?auto=format&fit=crop&w=900&q=80",
    ],
    # 5. 경제·시사·항공·환율
    "biz": [
        "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1526304640581-d334cdbbf45e?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1554224155-6726b3ff858f?auto=format&fit=crop&w=900&q=80",
    ],
    # 6. 정치·안보·외교
    "pol": [
        "https://images.unsplash.com/photo-1529107386315-e1a2ed48a620?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1541872703-74c5e44368f9?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1507679799987-c73779587ccf?auto=format&fit=crop&w=900&q=80",
    ],
}

# 범용 키워드: 여행·경제·정치 + K팝·해외가수·연말 페스티벌 + 스포츠
RSS_QUERIES = {
    "tokyo": {
        "ko": "(도쿄 OR 동경 OR 요코하마 OR 하코네 OR 닛코) (여행 OR 관광 OR 경제 OR 정치 OR 축제 OR 엔화 OR 일루미네이션 OR 연말) when:7d",
        "ent_ko": "(도쿄 OR 도쿄돔 OR 요코하마 OR 일본) (콘서트 OR 월드투어 OR K팝 OR 케이팝 OR 아이돌 OR 내한 OR 방일 OR 팝스타 OR 페스티벌 OR 뮤직뱅크 OR 홍백가합전 OR 카운트다운 OR 공연) when:7d",
        "sports_ko": "(도쿄 OR 일본 OR 요코하마 OR 사이타마 OR 치바) (스포츠 OR 야구 OR 축구 OR 농구 OR J리그 OR B리그 OR 마라톤 OR 경마 OR 스타디움 OR 개막 OR 결승 OR 올림픽 OR 월드컵) when:7d",
    },
    "hokkaido": {
        "ko": "(북해도 OR 홋카이도 OR 삿포로 OR 오타루) (여행 OR 관광 OR 폭설 OR 항공 OR 경제 OR 안보 OR 축제 OR 콘서트 OR 공연 OR 스키 OR 스포츠 OR J리그 OR 농구) when:7d",
    },
}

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
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return "".join(part[0] for part in data[0] if part and part[0]).strip()


def translate_with_mymemory(chunk: str) -> str:
    q = urllib.parse.quote(chunk)
    url = f"https://api.mymemory.translated.net/get?q={q}&langpair=ja|ko"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=12) as resp:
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
        with urllib.request.urlopen(req, timeout=10) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype:
                return ""
            raw_html = resp.read(250000).decode("utf-8", errors="ignore")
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


def fetch_google_rss(query: str, lang: str = "ko", max_items: int = 12) -> list[dict]:
    encoded = urllib.parse.quote(query)
    if lang == "ja":
        url = f"https://news.google.com/rss/search?q={encoded}&hl=ja&gl=JP&ceid=JP:ja"
    else:
        url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    req = urllib.request.Request(url, headers=HEADERS)
    items = []
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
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
    items.sort(key=lambda x: x["date"], reverse=True)
    return items


def fetch_yahoo_jp_rss(rss_url: str, max_items: int = 12) -> list[dict]:
    req = urllib.request.Request(rss_url, headers=HEADERS)
    items = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
        for node in root.findall("./channel/item")[:max_items]:
            title = strip_html(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = strip_html(node.findtext("description") or "")
            try:
                pub_date = parsedate_to_datetime(pub_raw).strftime("%Y-%m-%d")
            except Exception:
                pub_date = now_kst().strftime("%Y-%m-%d")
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


def pick_unique_thumbnail(region: str, seed_text: str, used_thumbs: set[str], extracted_url: str, category: str = "") -> str:
    # 1순위: 실제 기사 og:image 추출 성공 시 최우선 사용
    if extracted_url and extracted_url not in used_thumbs and is_usable_image_url(extracted_url):
        used_thumbs.add(extracted_url)
        return extracted_url

    text = seed_text.lower()

    sports_kw = [
        "스포츠", "야구", "축구", "농구", "배구", "테니스", "골프", "마라톤", "경마", "복싱", "격투기",
        "j리그", "j-league", "b리그", "b.league", "npb", "mlb", "월드컵", "올림픽", "챔피언", "결승", "개막", "우승",
        "스타디움", "경기장", "에스콘", "콘사도레", "아리마", "스키", "スキー", "サッカー", "野球", "バスケ", "競馬",
        "スポーツ", "試合", "大会", "マラソン", "スタジアム", "リーグ", "五輪",
    ]
    ent_kw = [
        "콘서트", "공연", "투어", "월드투어", "페스티벌", "라이브", "팬미팅", "시상식", "가요제", "홍백",
        "카운트다운", "뮤직뱅크", "아레나", "도쿄돔", "내한", "방일", "해외가수", "팝스타", "밴드", "싱어",
        "k팝", "케이팝", "k-pop", "j팝", "아이돌", "연예", "가수", "무대", "매진", "티켓", "연말 공연",
        "ライブ", "コンサート", "ツアー", "フェス", "ドーム", "アリーナ", "来日", "紅白", "音楽", "エンタメ", "公演",
    ]

    # 2순위: 키워드·카테고리별 전용 사진 풀 선택 (돔/스타디움 중복 대비 스포츠 우선)
    if any(k in text for k in sports_kw):
        pool = THUMB_POOLS["sports"] + THUMB_POOLS[region]
    elif any(k in text for k in ent_kw):
        pool = THUMB_POOLS["ent"] + THUMB_POOLS[region]
    elif category == "경제·시사" or any(k in text for k in ["항공", "운휴", "환율", "엔화", "공항", "물가"]):
        pool = THUMB_POOLS["biz"] + THUMB_POOLS[region]
    elif category == "정치·안보":
        pool = THUMB_POOLS["pol"] + THUMB_POOLS[region]
    else:
        pool = THUMB_POOLS["tokyo"] + THUMB_POOLS["hokkaido"] if region == "tokyo" else THUMB_POOLS["hokkaido"] + THUMB_POOLS["tokyo"]

    # 하루 내 중복 없이 배정
    start_idx = int(hashlib.md5(seed_text.encode("utf-8")).hexdigest(), 16) % len(pool)
    for offset in range(len(pool)):
        candidate = pool[(start_idx + offset) % len(pool)]
        if candidate not in used_thumbs:
            used_thumbs.add(candidate)
            return candidate
    return pool[start_idx]


def classify_category(text: str) -> str:
    if any(k in text for k in ["미사일", "안보", "정부", "외교", "군사", "총리", "의회", "북한", "러시아", "대만", "政府", "安全", "外交", "首相"]):
        return "정치·안보"
    if any(k in text for k in ["환율", "엔화", "엔저", "무역", "물가", "소비세", "적자", "유가", "증시", "금리", "경제", "経済", "物価", "円安", "航空", "運休"]):
        return "경제·시사"
    return "관광·이벤트"


def default_point(region: str, category: str) -> str:
    if category == "정치·안보":
        return "지정학적 이슈가 고객 심리에 미칠 수 있어 항공 운항 및 현지 안전 동향을 수시로 점검할 필요가 있습니다."
    if category == "경제·시사":
        return "환율·물가·항공 변동은 현지 지상비와 고객 소비 여력에 직접 영향을 미치는 핵심 변수입니다."
    if region == "tokyo":
        return "도쿄 도심·공연·스포츠 이슈와 요코하마·하코네·닛코 등 근교 연계 일정 기획·상담에 참고하기 좋은 소식입니다."
    return "계절별 북해도 수요 흐름과 현지 공연·스포츠·이벤트 정보를 상품 구성 및 고객 안내에 반영해 볼 수 있습니다."


def dedupe_and_pick(items: list[dict], existing_titles: set[str], limit: int = 2) -> list[dict]:
    picked = []
    for item in items:
        norm = re.sub(r"[^가-힣ぁ-んァ-ン一-龥a-zA-Z0-9]", "", item["title"])[:20]
        if not norm or norm in existing_titles:
            continue
        picked.append(item)
        existing_titles.add(norm)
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
        "lang이 'ja'인 일본 현지 뉴스는 title, summary, point 모두 자연스러운 한국어로 번역하세요. "
        '형식: [{"id":"...","title":"한국어 제목","category":"정치·안보|경제·시사|관광·이벤트","summary":"사실 중심 1~3문장 한국어 요약","point":"실무 관점 1~2문장 인사이트"}]'
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": json.dumps(prompt_items, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=50) as resp:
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

    # 동경: 여행·경제 2건 + 공연·연예 1건 + 스포츠 1건 + Yahoo 재팬 현지 1건 (총 5건)
    tokyo_picked = (
        dedupe_and_pick(fetch_google_rss(RSS_QUERIES["tokyo"]["ko"], "ko", 12), existing_titles, limit=2)
        + dedupe_and_pick(fetch_google_rss(RSS_QUERIES["tokyo"]["ent_ko"], "ko", 12), existing_titles, limit=1)
        + dedupe_and_pick(fetch_google_rss(RSS_QUERIES["tokyo"]["sports_ko"], "ko", 10), existing_titles, limit=1)
        + dedupe_and_pick(fetch_yahoo_jp_rss("https://news.yahoo.co.jp/rss/topics/domestic.xml", 12), existing_titles, limit=1)
    )
    # 북해도: 한국어 2건 + Yahoo 재팬 현지 1건 (총 3건)
    hokkaido_picked = (
        dedupe_and_pick(fetch_google_rss(RSS_QUERIES["hokkaido"]["ko"], "ko", 12), existing_titles, limit=2)
        + dedupe_and_pick(fetch_yahoo_jp_rss("https://news.yahoo.co.jp/rss/topics/local.xml", 12), existing_titles, limit=1)
    )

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
