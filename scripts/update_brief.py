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
RECENT_PENALTY_DAYS = 3
MAX_DISASTER_PER_REGION = 2
JA_MIN_PER_REGION = 1
JA_MAX_PER_REGION = 2

THUMB_POOLS = {
    "tokyo": [
        "https://images.unsplash.com/photo-1540959733332-eab4deabeeaf?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1503899036084-c55cdd92da26?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1513407030348-c983a97b98d8?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1536098561742-ca998e48cbcc?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1542051841857-5f90071e7989?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1492571350019-22de08371fd3?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1526481280693-3bfa7568e0f3?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1554797589-7241bb691973?auto=format&fit=crop&w=900&q=80",
    ],
    "hokkaido": [
        "https://images.unsplash.com/photo-1548777123-e216912df7d5?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1517299321609-52687d1bc55a?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1491002052546-bf38f186af56?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1578271887552-5ac3a72752bc?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1516466723877-e4ec1d736c8a?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1483664852095-d6cc6870702d?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1457269449834-928af64c684d?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1518182170546-07661fd94a44?auto=format&fit=crop&w=900&q=80",
    ],
    "transport": [
        "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1569154941061-e231b4725ef1?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1506012787146-f92b2d7d6d96?auto=format&fit=crop&w=900&q=80",
    ],
    "quake": [
        "https://images.unsplash.com/photo-1504711434969-e33886168f5c?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1495020689067-958852a7765e?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1585829365295-ab7cd400c167?auto=format&fit=crop&w=900&q=80",
    ],
}


def build_queries(window: str) -> dict:
    return {
        "tokyo": {
            "ko_main": (
                f"(도쿄 OR 간토 OR 나리타 OR 하네다) (항공 OR 노선 OR 적설 OR 결항 OR 회항 OR 운휴 OR 입국 OR 치안 OR 정책) "
                f"-호텔추천 -숙소추천 -브런치 -인터뷰 -증시 -마감 -코스피 -닛케이 -공동연구 -연구협약 -양자 "
                f"-고향납세 -반례품 -투어 -하토버스 -샌프란시스코 -미국본토 -북미노선 "
                f"-부산 -김해 -영남권 -해킹 -유출 -콘서트 -버스킹 -팬미팅 -성료 -기고 -여행기 -에세이 -베트남 -하노이 -호치민 when:{window}"
            ),
            "ko_disaster": (
                f"(도쿄 OR 간토 OR 난카이) (지진 OR 후발지진 OR 주의정보 OR 쓰나미 OR 화재 OR 사고 OR 탈선) "
                f"-해킹 -유출 -기고 -여행기 -인터뷰 when:{window}"
            ),
            "ja": (
                f"(東京 OR 関東 OR 成田 OR 羽田) (空港 OR 運休 OR 欠航 OR 雪 OR 地震 OR 津波 OR 政策 OR 脱線) "
                f"-ハッキング -情報漏洩 -東電 -インタビュー -株式 -株価 -ふるさと納税 -ツアー when:{window}"
            ),
        },
        "hokkaido": {
            "ko_main": (
                f"(북해도 OR 홋카이도 OR 삿포로 OR 신치토세 OR 오타루 OR 아사히카와) (항공 OR 노선 OR 폭설 OR 결항 OR 운휴 OR 입국 OR 안전 OR 정책) "
                f"-호텔추천 -숙소추천 -브런치 -인터뷰 -증시 -마감 -코스피 -닛케이 -공동연구 -연구협약 -양자 "
                f"-고향납세 -반례품 -투어 -샌프란시스코 -미국본토 -북미노선 "
                f"-부산 -김해 -영남권 -해킹 -유출 -콘서트 -버스킹 -기고 -여행기 -에세이 -베트남 -하노이 -호치민 when:{window}"
            ),
            "ko_disaster": (
                f"(북해도 OR 홋카이도 OR 구시로) (지진 OR 후발지진 OR 주의정보 OR 쓰나미 OR 화재 OR 사고 OR 탈선) "
                f"-해킹 -유출 -기고 -여행기 -인터뷰 when:{window}"
            ),
            "ja": (
                f"(北海道 OR 札幌 OR 新千歳) (空港 OR 運休 OR 欠航 OR 雪 OR 地震 OR 津波 OR 政策 OR 脱線) "
                f"-ハッキング -情報漏洩 -インタビュー -株式 -株価 -ふるさと納税 -ツアー when:{window}"
            ),
        },
    }


REGION_STRICT_TERMS = {
    "tokyo": ["도쿄", "동경", "관동", "나리타", "하네다", "요코하마", "치바", "東京", "関東", "成田", "羽田"],
    "hokkaido": ["북해도", "홋카이도", "삿포로", "신치토세", "오타루", "구시로", "네무로", "아사히카와", "北海道", "札幌", "釧路", "根室"],
}

MAJOR_EVENT_TERMS = ["급락", "폭락", "서킷브레이커", "전면 중단", "휴장", "대규모 정전", "비상사태"]

MAJOR_DISASTER_FOLLOWUP = [
    "후발지진", "주의정보", "거대지진", "초거대", "대규모 지진", "쓰나미", "대피 권고", "비상사태",
    "後発地震", "注意情報", "巨大地震", "津波",
]

BLOCK_TERMS = [
    # 단순 증시/시황
    "증시", "시황", "마감", "닛케이", "사수", "상한가", "하한가", "주가", "배당", "주식", "株価",
    # 과학·연구·학술 성과
    "공동연구", "국제공동연구", "연구협약", "논문", "학술", "양자", "양자내성암호", "백신", "감염병 연구", "임상",
    # 호텔·숙박 추천 / 체험·고향납세·장거리 노선 잡음
    "호텔 추천", "숙소 추천", "리조트 추천", "브런치", "인터뷰", "관계인구", "우호협력", "교류 방문",
    "고향 납세", "고향납세", "반례품", "하토 버스", "기내식 포함 투어", "샌프란시스코", "미국 본토", "북미 노선",
    # 기존 차단
    "부산~", "부산-", "김해~", "김해-", "영남권", "팬미팅", "토크쇼", "열애", "결혼", "김필",
    "콘서트", "버스킹", "성료", "내한", "아이돌", "팬콘", "하츠웨이브", "박형식",
    "해킹", "유출", "명단", "도쿄전력", "법률사무소", "핵물질", "ハッキング", "漏洩", "東電",
    "독자 기고", "독자기고", "기고", "여행기", "수필", "에세이", "칼럼",
    "내슈빌", "테네시", "애틀랜타",
    "베트남", "하노이", "호치민", "다낭", "인사이드비나", "OAG",
]

BLOCK_DOMAINS = {"brunch.co.kr", "medium.com", "domingo.ne.jp"}

DAYS_KR = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,ja;q=0.8,en;q=0.7",
}


def now_kst() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))


def format_issue_label(dt: datetime.date) -> str:
    return f"{dt.year}년 {dt.month:02d}월 {dt.day:02d}일 {DAYS_KR[dt.weekday()]}"


def clean_text(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", html.unescape(text))
    cleaned = re.sub(r"\[\s*\]|【\s*】|\(\s*\)", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def norm_title(title: str) -> str:
    return re.sub(r"[^가-힣a-zA-Z0-9]", "", (title or "").lower())[:18]


def extract_domain(url: str) -> str:
    try:
        host = urllib.parse.urlparse(url or "").netloc.lower()
        return host.removeprefix("www.")
    except Exception:
        return ""


def has_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", text or ""))


def has_untranslated_foreign(text: str) -> bool:
    if has_kana(text):
        return True
    stripped = re.sub(r"\b(?:NHK|JR|AI|KTX|LCC|JCB|SNS|ETF|USD|JPY|KRW|TV|SBS|KBS|MBC|JAL)\b", "", text or "", flags=re.I)
    return bool(re.search(r"[A-Za-z]{5,}", stripped))


def is_blocked(text: str, url: str = "") -> bool:
    low = (text or "").lower()
    if any(k in low for k in MAJOR_EVENT_TERMS):
        return False
    if any(b.lower() in low for b in BLOCK_TERMS):
        return True
    dom = extract_domain(url)
    if dom in BLOCK_DOMAINS:
        return True
    return False


def is_disaster_item(title: str, desc: str) -> bool:
    blob = f"{title} {desc}".lower()
    return any(k in blob for k in [
        "지진", "강진", "여진", "후발지진", "쓰나미", "태풍", "홍수", "산사태",
        "화재", "대피", "사고", "침몰", "추락", "탈선", "地震", "津波", "火災", "脱線",
    ])


def is_fresh_by_category(item_date_str: str, cat: str, title: str, desc: str, today_dt: datetime.date) -> bool:
    try:
        pub_dt = datetime.date.fromisoformat(item_date_str)
    except Exception:
        return False
    age_days = (today_dt - pub_dt).days
    if age_days < 0:
        return False
    blob = f"{title} {desc}".lower()
    if any(k in blob for k in ["예보", "적설", "강설", "폭설", "눈이", "눈의 가능성", "날씨", "기온", "警報", "雪"]):
        return age_days <= 1
    if cat == "재난·안전" or is_disaster_item(title, desc):
        if any(k.lower() in blob for k in MAJOR_DISASTER_FOLLOWUP):
            return True
        return age_days <= 1
    if cat == "상품·채널":
        return age_days <= 7
    return age_days <= 3


def normalize_source(source: str, lang: str) -> str:
    src = clean_text(source)
    src = re.sub(r"[\u3040-\u30ff]+", "", src).strip()
    if not src or src.startswith("http"):
        src = "일본 언론" if lang == "ja" else "주요 언론"
    if lang == "ja" and "[일본 현지]" not in src:
        src = f"[일본 현지] {src}"
    return src


def event_cluster_key(title: str) -> str:
    t = (title or "").lower()
    if ("버스" in t or "관광버스" in t) and ("화재" in t or "대피" in t or "불" in t):
        return "cluster:hokkaido_bus_fire"
    if any(k in t for k in ["지진", "강진", "여진", "후발지진", "쓰나미", "地震", "津波", "後発地震"]):
        return "cluster:earthquake"
    if "전용기" in t and "도쿄" in t:
        return "cluster:tokyo_private_jet"
    if "아시아나" in t and ("나리타" in t or "배웅" in t or "마지막" in t):
        return "cluster:asiana_narita"
    if "제주도의회" in t and "삿포로" in t:
        return "cluster:jeju_council_sapporo"
    toks = sorted(set(re.findall(r"[가-힣a-z0-9]{2,}", t)))[:3]
    return "tok:" + "_".join(toks) if toks else ""


def is_region_match(region: str, title: str, desc: str) -> bool:
    blob = f"{title} {desc}"
    if is_blocked(blob):
        return False
    other = "hokkaido" if region == "tokyo" else "tokyo"
    own_hits = sum(1 for k in REGION_STRICT_TERMS[region] if k.lower() in blob.lower())
    other_hits = sum(1 for k in REGION_STRICT_TERMS[other] if k.lower() in blob.lower())
    if own_hits == 0:
        return False
    if other_hits > own_hits and ("강진" in blob or "화재" in blob or "탈선" in blob):
        return False
    return True


def fetch_google_rss(query: str, lang: str = "ko", max_items: int = 20) -> list[dict]:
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
            raw_title = clean_text(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = clean_text(node.findtext("description") or "")
            if is_blocked(f"{raw_title} {desc}", link):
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
    low = (text or "").lower()
    if is_disaster_item(text, ""):
        return "재난·안전"
    # 투어/라운지/체험은 교통/날씨가 아니라 관광·수요/상품·채널로 분류
    if any(k in low for k in ["투어", "라운지", "반례품", "고향납세", "체험"]):
        return "상품·채널" if any(k in low for k in ["예약", "가격", "할인", "패키지", "판매", "반례품"]) else "관광·수요"
    if any(k in low for k in ["적설", "폭설", "결항", "회항", "운휴", "지연", "공항 폐쇄", "노선 변동"]):
        return "날씨·교통"
    if any(k in low for k in ["예약", "가격", "할인", "패키지", "판매", "전용기"]):
        return "상품·채널"
    if any(k in low for k in ["안보", "외교", "경보", "대사관", "치안"]) and "증시" not in low and "마감" not in low:
        return "지정학·안보"
    return "관광·수요"


def default_point_by_category(cat: str) -> str:
    return {
        "재난·안전": "현지 기상·재난 속보와 대피 동선을 확인해 출발 전·체류 중 안전 안내에 반영하세요.",
        "날씨·교통": "결항·지연·운휴 가능성을 점검해 공항 이동 및 현지 일정 안내에 반영하세요.",
        "상품·채널": "노선·예약 수요 변화와 현지 프로모션 동향을 상품 운영에 참고하세요.",
        "지정학·안보": "출입국·외교·안전 공지 변동을 확인해 현지 운영 리스크에 참고하세요.",
        "관광·수요": "현지 관광 트렌드와 계절 이슈를 고객 상담 및 일정 제안에 참고하세요.",
    }.get(cat, "관련 현지 동향을 확인해 업무에 참고하세요.")


def fetch_og_image(article_url: str) -> str:
    try:
        req = urllib.request.Request(article_url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            final_url = resp.geturl()
            html_text = resp.read(200_000).decode("utf-8", errors="ignore")
        m = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            html_text,
            re.I,
        ) or re.search(
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
            html_text,
            re.I,
        )
        if not m:
            return ""
        img_url = html.unescape(m.group(1).strip())
        if img_url.startswith("//"):
            img_url = "https:" + img_url
        elif img_url.startswith("/"):
            img_url = urllib.parse.urljoin(final_url, img_url)
        if not img_url.startswith("http"):
            return ""
        if any(x in img_url.lower() for x in ["google", "favicon", "logo", "default", "noimage", "1x1"]):
            return ""
        return img_url
    except Exception:
        return ""


def pick_thumbnail(region: str, seed: str, used: set[str], cat: str, historical_thumbs: set[str]) -> str:
    if cat == "재난·안전":
        primary = THUMB_POOLS["quake"] + THUMB_POOLS[region]
    elif cat == "날씨·교통":
        primary = THUMB_POOLS["transport"] + THUMB_POOLS[region]
    else:
        primary = THUMB_POOLS[region]

    all_pool = primary + THUMB_POOLS["tokyo"] + THUMB_POOLS["hokkaido"]
    idx = int(hashlib.md5(seed.encode("utf-8")).hexdigest(), 16) % len(all_pool)

    for i in range(len(all_pool)):
        cand = all_pool[(idx + i) % len(all_pool)]
        if cand not in used and cand not in historical_thumbs:
            used.add(cand)
            return cand
    for i in range(len(all_pool)):
        cand = all_pool[(idx + i) % len(all_pool)]
        if cand not in used:
            used.add(cand)
            return cand
    return all_pool[idx]


def resolve_thumbnail(article_url: str, region: str, seed: str, used: set[str], cat: str, historical_thumbs: set[str]) -> str:
    real_img = fetch_og_image(article_url)
    if real_img and real_img not in used:
        used.add(real_img)
        return real_img
    return pick_thumbnail(region, seed, used, cat, historical_thumbs)


def translate_ja_fallback(text: str) -> str:
    if not text or not has_kana(text):
        return text
    q = urllib.parse.quote(text[:400])
    url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=ko&dt=t&q={q}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, list) and data and isinstance(data[0], list):
            out = "".join(part[0] for part in data[0] if part and part[0]).strip()
            if out:
                return clean_text(out)
    except Exception:
        pass
    return text


def gemini_translate_and_summarize(articles: list[dict], api_key: str) -> list[dict]:
    if not api_key or not articles:
        return articles
    payload = {
        "systemInstruction": {
            "parts": [{
                "text": (
                    "일본 3팀 브리핑 에디터입니다. 일본어·영어 제목/요약은 모두 자연스러운 한국어로 번역하고, "
                    "title, summary, point에 히라가나/가타카나나 긴 영문 원문을 남기지 마세요. "
                    '[{"id":"...","title":"...","category":"재난·안전|날씨·교통|관광·수요|상품·채널|지정학·안보","summary":"...","point":"..."}]'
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
                        a[k] = clean_text(e[k])
    except Exception as exc:
        print(f"[WARN] Gemini 호출 실패: {type(exc).__name__}")
    return articles


def pick_region_balanced(
    region: str,
    ko_pool: list[dict],
    ja_pool: list[dict],
    seen_titles: set[str],
    seen_urls: set[str],
    seen_clusters: set[str],
    penalized_domains: set[str],
    today_dt: datetime.date,
) -> list[dict]:
    picked: list[dict] = []
    disaster_cnt = 0
    ja_cnt = 0
    used_cats: set[str] = set()

    def sort_pool(pool: list[dict]) -> list[dict]:
        return sorted(pool, key=lambda x: 1 if extract_domain(x.get("url", "")) in penalized_domains else 0)

    ko_sorted = sort_pool(ko_pool)
    ja_sorted = sort_pool(ja_pool)

    def can_take(item: dict, prefer_new_cat: bool) -> bool:
        nonlocal disaster_cnt, ja_cnt
        cat = classify_category(f"{item['title']} {item['desc']}")
        if not is_fresh_by_category(item["date"], cat, item["title"], item["desc"], today_dt):
            return False
        if item["url"] in seen_urls or is_blocked(f"{item['title']} {item['desc']}", item["url"]):
            return False
        if not is_region_match(region, item["title"], item["desc"]):
            return False
        is_ja = item["lang"] == "ja"
        if is_ja and ja_cnt >= JA_MAX_PER_REGION:
            return False
        is_dis = is_disaster_item(item["title"], item["desc"])
        if is_dis and disaster_cnt >= MAX_DISASTER_PER_REGION:
            return False
        if prefer_new_cat and cat in used_cats:
            return False
        nt = norm_title(item["title"])
        cluster = event_cluster_key(item["title"])
        if not nt or nt in seen_titles or (cluster and cluster in seen_clusters):
            return False
        seen_urls.add(item["url"])
        seen_titles.add(nt)
        if cluster:
            seen_clusters.add(cluster)
        if is_ja:
            ja_cnt += 1
        if is_dis:
            disaster_cnt += 1
        used_cats.add(cat)
        picked.append(dict(item))
        return True

    for item in ja_sorted:
        if ja_cnt >= JA_MIN_PER_REGION or len(picked) >= 4:
            break
        can_take(item, prefer_new_cat=False)

    for item in ko_sorted:
        if len(picked) >= 4:
            break
        can_take(item, prefer_new_cat=True)

    for item in (ko_sorted + ja_sorted):
        if len(picked) >= 4:
            break
        can_take(item, prefer_new_cat=False)

    return picked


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

    recent_dates = sorted([d for d in issues.keys() if d != today_str], reverse=True)[:RECENT_PENALTY_DAYS]
    past_titles: set[str] = set()
    past_urls: set[str] = set()
    past_clusters: set[str] = set()
    past_domains: set[str] = set()
    historical_thumbs: set[str] = set()

    for d_key in recent_dates:
        for art in issues[d_key].get("articles", []):
            nt = norm_title(art.get("title", ""))
            if nt:
                past_titles.add(nt)
            if art.get("url"):
                past_urls.add(art["url"])
                dom = extract_domain(art["url"])
                if dom:
                    past_domains.add(dom)
            ck = event_cluster_key(art.get("title", ""))
            if ck:
                past_clusters.add(ck)
            if art.get("thumbnail"):
                historical_thumbs.add(art["thumbnail"])

    seen_titles = set(past_titles)
    seen_urls = set(past_urls)
    seen_clusters = set(past_clusters)

    q2 = build_queries("2d")
    q4 = build_queries("4d")

    tokyo_ko = (
        fetch_google_rss(q2["tokyo"]["ko_main"], "ko", 20)
        + fetch_google_rss(q2["tokyo"]["ko_disaster"], "ko", 10)
    )
    tokyo_ja = fetch_google_rss(q2["tokyo"]["ja"], "ja", 15)

    hokkaido_ko = (
        fetch_google_rss(q2["hokkaido"]["ko_main"], "ko", 20)
        + fetch_google_rss(q2["hokkaido"]["ko_disaster"], "ko", 10)
    )
    hokkaido_ja = fetch_google_rss(q2["hokkaido"]["ja"], "ja", 15)

    tokyo_picked = pick_region_balanced("tokyo", tokyo_ko, tokyo_ja, seen_titles, seen_urls, seen_clusters, past_domains, kst_today)
    hokkaido_picked = pick_region_balanced("hokkaido", hokkaido_ko, hokkaido_ja, seen_titles, seen_urls, seen_clusters, past_domains, kst_today)

    new_articles = []
    used_thumbs: set[str] = set()
    for region, picked in [("tokyo", tokyo_picked), ("hokkaido", hokkaido_picked)]:
        for idx, item in enumerate(picked, start=1):
            cat = classify_category(f"{item['title']} {item['desc']}")
            summary = item["desc"] if len(item["desc"]) >= 25 else f"{item['title']} ({item['source']})"
            thumb = resolve_thumbnail(item["url"], region, f"{today_str}-{region}-{item['title']}", used_thumbs, cat, historical_thumbs)
            new_articles.append({
                "id": f"{region}-{today_str.replace('-', '')}-{idx:02d}",
                "region": region,
                "lang": item["lang"],
                "category": cat,
                "lead": region == "tokyo" and idx == 1,
                "title": item["title"],
                "summary": summary,
                "point": default_point_by_category(cat),
                "source": item["source"],
                "date": item["date"],
                "url": item["url"],
                "thumbnail": thumb,
            })

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key and new_articles:
        new_articles = gemini_translate_and_summarize(new_articles, gemini_key)

    clean_articles = []
    region_disaster_counts = {"tokyo": 0, "hokkaido": 0}
    used_clusters_final = set(past_clusters)
    used_urls_final = set(past_urls)
    used_titles_final = set(past_titles)

    for art in new_articles:
        for k in ("title", "summary", "point"):
            if has_kana(art.get(k, "")):
                art[k] = translate_ja_fallback(art[k])
        blob = f"{art.get('title', '')} {art.get('summary', '')}"
        if is_blocked(blob, art.get("url", "")) or has_untranslated_foreign(art.get("title", "")):
            continue
        nt = norm_title(art.get("title", ""))
        cluster = event_cluster_key(art.get("title", ""))
        if not nt or nt in used_titles_final or art.get("url") in used_urls_final:
            continue
        if cluster and cluster in used_clusters_final:
            continue
        reg = art.get("region", "tokyo")
        if is_disaster_item(art.get("title", ""), art.get("summary", "")):
            if region_disaster_counts.get(reg, 0) >= MAX_DISASTER_PER_REGION:
                continue
            region_disaster_counts[reg] = region_disaster_counts.get(reg, 0) + 1
        used_titles_final.add(nt)
        used_urls_final.add(art.get("url"))
        if cluster:
            used_clusters_final.add(cluster)
        clean_articles.append(art)

    by_region = {"tokyo": [], "hokkaido": []}
    for art in clean_articles:
        by_region.setdefault(art.get("region", "tokyo"), []).append(art)

    fallback_pools = {
        "tokyo": (
            fetch_google_rss(q4["tokyo"]["ko_main"], "ko", 20)
            + tokyo_ko
            + fetch_google_rss(q4["tokyo"]["ja"], "ja", 15)
            + tokyo_ja
        ),
        "hokkaido": (
            fetch_google_rss(q4["hokkaido"]["ko_main"], "ko", 20)
            + hokkaido_ko
            + fetch_google_rss(q4["hokkaido"]["ja"], "ja", 15)
            + hokkaido_ja
        ),
    }

    for region in ("tokyo", "hokkaido"):
        cur = by_region[region]
        ja_used = sum(1 for a in cur if a.get("lang") == "ja" or "[일본 현지]" in a.get("source", ""))
        pool = sorted(fallback_pools[region], key=lambda x: (0 if x["lang"] == "ko" else 1, 1 if extract_domain(x.get("url", "")) in past_domains else 0))

        for pass_idx in (0, 1):
            for item in pool:
                if len(cur) >= 4:
                    break
                if item["url"] in used_urls_final:
                    continue
                is_ja = item["lang"] == "ja"
                if pass_idx == 0 and is_ja and ja_used >= JA_MAX_PER_REGION:
                    continue
                title_ko = translate_ja_fallback(item["title"]) if has_kana(item["title"]) else item["title"]
                desc_ko = translate_ja_fallback(item["desc"]) if has_kana(item["desc"]) else item["desc"]
                cat = classify_category(f"{title_ko} {desc_ko}")
                if pass_idx == 0 and not is_fresh_by_category(item["date"], cat, title_ko, desc_ko, kst_today):
                    continue
                if not is_region_match(region, title_ko, desc_ko):
                    continue
                if is_blocked(f"{title_ko} {desc_ko}", item["url"]) or has_untranslated_foreign(title_ko):
                    continue
                nt = norm_title(title_ko)
                if not nt or nt in used_titles_final:
                    continue
                cluster = event_cluster_key(title_ko)
                if cluster and cluster in used_clusters_final:
                    continue
                is_dis = is_disaster_item(title_ko, desc_ko)
                if is_dis and region_disaster_counts.get(region, 0) >= MAX_DISASTER_PER_REGION:
                    continue
                used_urls_final.add(item["url"])
                used_titles_final.add(nt)
                if cluster:
                    used_clusters_final.add(cluster)
                if is_dis:
                    region_disaster_counts[region] = region_disaster_counts.get(region, 0) + 1
                if is_ja:
                    ja_used += 1
                thumb = resolve_thumbnail(item["url"], region, f"{today_str}-{region}-{title_ko}", used_thumbs, cat, historical_thumbs)
                cur.append({
                    "id": f"{region}-{today_str.replace('-', '')}-{len(cur)+1:02d}",
                    "region": region,
                    "lang": item["lang"],
                    "category": cat,
                    "lead": region == "tokyo" and len(cur) == 0,
                    "title": title_ko,
                    "summary": desc_ko if len(desc_ko) >= 25 else f"{title_ko} ({item['source']})",
                    "point": default_point_by_category(cat),
                    "source": item["source"],
                    "date": item["date"],
                    "url": item["url"],
                    "thumbnail": thumb,
                })

    final_articles = by_region["tokyo"][:4] + by_region["hokkaido"][:4]
    if not final_articles:
        print("[WARN] 조건을 만족하는 신규 기사가 없어 기존 데이터를 유지합니다.")
        return

    issues[today_str] = {
        "issueLabel": format_issue_label(kst_today),
        "articles": final_articles,
    }
    sorted_dates = sorted(issues.keys(), reverse=True)[:MAX_ARCHIVE_DAYS]
    data["defaultDate"] = sorted_dates[0]
    data["issues"] = {d: issues[d] for d in sorted_dates}

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] {today_str} 업데이트 완료 (총 {len(final_articles)}건)")


if __name__ == "__main__":
    main()
