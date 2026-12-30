import datetime
import hashlib
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

DATA_PATH = Path("data.json")
MAX_ARCHIVE_DAYS = 30
RECENT_PENALTY_DAYS = 7
TARGET_PER_REGION = 4
MAX_DISASTER_PER_REGION = 2
MAX_PER_CATEGORY_TOTAL = 2
JA_TOTAL_MIN = 1
JA_TOTAL_MAX = 2

BLOCKED_URLS: set[str] = set()
BLOCKED_TITLE_KEYS: set[str] = {
    "홋카이도관광버스화재40여명대피한국인확인안돼",
}

MEGA_EVENT_ALLOW_TERMS = (
    "도쿄돔",
    "삿포로돔",
    "국립경기장",
    "돔투어",
    "페스티벌",
    "급락",
    "폭락",
    "서킷브레이커",
    "전면 중단",
    "휴장",
    "대규모 정전",
    "비상사태",
)

THUMB_POOLS = {
    "tokyo": [
        "https://images.unsplash.com/photo-1513407030348-c983a97b98d8?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1542051841857-5f90071e7989?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1492571350019-22de08371fd3?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1526481280693-3bfa7568e0f3?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1554797589-7241bb691973?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1536098561742-ca998e48cbcc?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1540959733332-eab4deabeeaf?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1503899036084-c55cdd92da26?auto=format&fit=crop&w=900&q=80",
    ],
    "hokkaido": [
        "https://images.unsplash.com/photo-1517299321609-52687d1bc55a?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1578271887552-5ac3a72752bc?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1483664852095-d6cc6870702d?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1491002052546-bf38f186af56?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1457269449834-928af64c684d?auto=format&fit=crop&w=900&q=80",
    ],
    "transport": [
        "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1569154941061-e231b4725ef1?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1506012787146-f92b2d7d6d96?auto=format&fit=crop&w=900&q=80",
    ],
    "quake": [
        "https://images.unsplash.com/photo-1504711434969-e33886168f5c?auto=format&fit=crop&w=900&q=80",
        "https://images.unsplash.com/photo-1495020689067-958852a7765e?auto=format&fit=crop&w=900&q=80",
    ],
}

SAFE_FALLBACK_THUMB = {
    "tokyo": "https://images.unsplash.com/photo-1513407030348-c983a97b98d8?auto=format&fit=crop&w=900&q=80",
    "hokkaido": "https://images.unsplash.com/photo-1517299321609-52687d1bc55a?auto=format&fit=crop&w=900&q=80",
}


def build_queries(window: str) -> dict:
    return {
        "tokyo": {
            "ko_main": (
                f"(도쿄 OR 관동 OR 나리타 OR 하네다) (항공 OR 노선 OR 관광 OR 여행 OR 결항 OR 운휴 OR 입국 OR 정책 OR 폭설 OR 돔투어 OR 페스티벌) "
                f"-부산 -김해 -증시 -닛케이 -아시아나 -화천 -산천어 -가상자산 -파생상품 -토큰포스트 "
                f"-타히티 -파페에테 -고독사 -도시농업 -서울시 -학회 -대학원 -수상 -표창 -아파트 -주주 -보관처 "
                f"-엔하이픈 -스타뉴스 -팸타임스 -데이트 -화과자 -말차 -러시아구속 -영사면회 "
                f"-다이몬 -다몬스 -위버스 -weverse -단독공연 -임나영 "
                f"-첫해외여행 -가족여행 -초호화호텔 -선물로예약 when:{window}"
            ),
            "ko_disaster": (
                f"(도쿄 OR 관동 OR 난카이) (지진 OR 쓰나미 OR 화재 OR 사고 OR 탈선 OR 경보) "
                f"-부산 -김해 -해킹 -화천 -가상자산 -타히티 -파페에테 -고독사 -도시농업 -서울시 "
                f"-엔하이픈 -스타뉴스 -다이몬 -다몬스 -위버스 -weverse when:{window}"
            ),
            "ja": (
                f"(東京 OR 関東 OR 成田 OR 羽田) (空港 OR 運休 OR 欠航 OR 雪 OR 地震 OR 観光 OR 脱線) "
                f"-株価 -ハッキング -東電 -米国本土 -学会 -受賞 when:{window}"
            ),
        },
        "hokkaido": {
            "ko_main": (
                f"(북해도 OR 홋카이도 OR 삿포로 OR 신치토세 OR 오타루) (항공 OR 노선 OR 관광 OR 여행 OR 폭설 OR 결항 OR 운휴 OR 숙박 OR 페스티벌) "
                f"-부산 -김해 -증시 -아시아나 -제주도의회 -화천 -산천어 -가상자산 "
                f"-타히티 -파페에테 -고독사 -도시농업 -서울시 -학회 -대학원 -수상 -표창 -주주 "
                f"-엔하이픈 -스타뉴스 -팸타임스 -데이트 -러시아구속 -영사면회 "
                f"-다이몬 -다몬스 -위버스 -weverse -단독공연 -임나영 "
                f"-첫해외여행 -가족여행 -초호화호텔 -선물로예약 when:{window}"
            ),
            "ko_disaster": (
                f"(북해도 OR 홋카이도 OR 삿포로 OR 구시로) (지진 OR 후발지진 OR 쓰나미 OR 화재 OR 폭설 OR 사고) "
                f"-부산 -김해 -제주도의회 -화천 -타히티 -파페에테 -고독사 -도시농업 -서울시 "
                f"-러시아구속 -다이몬 -다몬스 -위버스 -weverse when:{window}"
            ),
            "ja": (
                f"(北海道 OR 札幌 OR 新千歳) (空港 OR 運休 OR 欠航 OR 大雪 OR 地震 OR 観光 OR 脱線) "
                f"-株価 -ハッキング -米国本土 -サンフランシスコ -学会 -受賞 when:{window}"
            ),
        },
    }


REGION_STRICT_TERMS = {
    "tokyo": ["도쿄", "동경", "관동", "간토", "나리타", "하네다", "요코하마", "치바", "시부야", "신주쿠", "게이세이", "東京", "関東", "成田", "羽田", "京成"],
    "hokkaido": ["북해도", "홋카이도", "삿포로", "신치토세", "오타루", "구시로", "네무로", "아사히카와", "니세코", "하코다테", "北海道", "札幌", "新千歳", "釧路", "根室"],
}

MAJOR_DISASTER_FOLLOWUP = [
    "후발지진", "주의정보", "거대지진", "초거대", "대규모 지진", "쓰나미", "대피 권고", "비상사태",
    "後発地震", "注意情報", "巨大地震", "津波",
]

HARD_BLOCK_TERMS = [
    "부산", "김해", "부산시", "부산관광공사", "영남권", "하츠웨이브", "쇼케이스", "팬콘", "팬콘서트",
    "단독 공연", "단독공연", "임나영", "다이몬", "dxmon", "다몬스", "위버스", "weverse",
    "커뮤니티 포스트", "커뮤니티 게시",
    "첫 해외여행", "가족여행", "네 식구", "초호화 호텔", "선물로 예약",
    "여행 영상", "육아 일상", "브이로그",
    "아시아나", "스타얼라이언스", "라운지", "단거리", "맥주", "폴스타", "polestar", "fathom",
    "미국본토", "미국 본토", "米国本土", "サンフランシスコ", "샌프란시스코", "유나이티드항공", "ユナイテッド航空",
    "제주도의회", "우박 피해", "도의회", "시의회",
    "화천", "산천어", "전광판", "reporternside",
    "가상자산", "파생상품", "토큰포스트", "금융거래소",
    "타히티", "파페에테", "고독사", "고독감", "도시농업", "치유농업", "서울시",
    "수상", "표창", "발표상", "석사", "수산 증식", "학회", "대학원", "国立大学法人", "구두 발표",
    "아파트", "부동산", "주주", "tsx:", "simply wall", "보관처", "분실물",
    "엔하이픈", "스타뉴스", "팸타임스", "데이트", "화과자", "말차",
    "러시아 구속", "영사 면회", "신문기자", "북방영토",
]

BLOCK_TERMS = [
    *HARD_BLOCK_TERMS,
    "증시", "시황", "마감", "닛케이", "사수", "상한가", "하한가", "주가", "배당", "주식", "株価",
    "공동연구", "국제공동연구", "연구협약", "논문", "학술", "양자", "양자내성암호", "백신", "감염병 연구", "임상",
    "호텔 추천", "숙소 추천", "리조트 추천", "브런치", "인터뷰", "관계인구", "우호협력", "교류 방문",
    "고향 납세", "고향납세", "반례품", "하토 버스", "기내식 포함 투어", "북미 노선",
    "팬미팅", "토크쇼", "열애", "결혼", "김필", "버스킹", "화보", "가십", "예능", "드라마",
    "해킹", "유출", "명단", "도쿄전력", "법률사무소", "핵물질", "ハッキング", "漏洩", "東電",
    "독자 기고", "독자기고", "기고", "여행기", "수필", "에세이", "칼럼",
    "내슈빌", "테네시", "애틀랜타", "베트남", "하노이", "호치민", "다낭", "인사이드비나", "OAG",
]

BLOCK_DOMAINS = {
    "brunch.co.kr",
    "medium.com",
    "domingo.ne.jp",
    "fathomjournal.com",
    "reporternside.com",
    "vietnam.vn",
    "simplywall.st",
    "starnewskorea.com",
    "famtimes.co.kr",
    "weverse.io",
}

TOKEN_STOPWORDS = {
    "일본", "도쿄", "동경", "관동", "간토", "나리타", "하네다", "홋카이도", "북해도", "삿포로", "신치토세",
    "현지", "뉴스", "속보", "특보", "최근", "오늘", "이번", "주말", "내년", "올해", "기자", "한국", "한국인",
    "정부", "경고", "발표", "관련", "이유", "가능성", "초점", "단독", "종합", "영상", "포토", "다시", "까지",
}

DAYS_KR = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,ja;q=0.8,en;q=0.7",
}

TRANSLATE_CACHE: dict[str, str] = {}
IMAGE_OK_CACHE: dict[str, bool] = {}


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


def full_title_key(title: str) -> str:
    t = re.sub(r"^[日\s]+", "", (title or "").lower())
    return re.sub(r"[^가-힣a-zA-Z0-9]", "", t)


def norm_title(title: str) -> str:
    return full_title_key(title)[:18]


def extract_content_tokens(title: str) -> set[str]:
    t = re.sub(r"^[日\s]+", "", (title or "").lower())
    toks = re.findall(r"[가-힣]{2,}|[a-z0-9]{3,}", t)
    return {tok for tok in toks if tok not in TOKEN_STOPWORDS}


def is_similar_title(title: str, existing_token_sets: list[set[str]]) -> bool:
    cur = extract_content_tokens(title)
    if len(cur) < 2:
        return False
    for prev in existing_token_sets:
        if not prev:
            continue
        common = cur & prev
        if len(common) >= 2:
            return True
        union = cur | prev
        if union and (len(common) / len(union)) >= 0.35:
            return True
    return False


def extract_domain(url: str) -> str:
    try:
        host = urllib.parse.urlparse(url or "").netloc.lower()
        return host.removeprefix("www.")
    except Exception:
        return ""


def has_kana(text: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", text or ""))


def is_celebrity_travel_gossip(text: str) -> bool:
    low = (text or "").lower()
    gossip_signals = (
        "네 식구", "가족여행", "첫 해외여행", "초호화 호텔", "선물로 예약",
        "여행 영상", "만 조회", "조회", "브이로그", "육아 일상", "부부", "화보", "열애",
    )
    travel_signals = ("도쿄", "동경", "홋카이도", "북해도", "호텔", "여행", "리조트")
    return any(g in low for g in gossip_signals) and any(t in low for t in travel_signals)


def is_blocked(text: str, url: str = "") -> bool:
    if url and url in BLOCKED_URLS:
        return True
    if is_celebrity_travel_gossip(text):
        return True
    low = (text or "").lower()
    if any(k.lower() in low for k in HARD_BLOCK_TERMS):
        return True
    dom = extract_domain(url)
    if any(dom == bd or dom.endswith("." + bd) for bd in BLOCK_DOMAINS):
        return True
    if any(k.lower() in low for k in MEGA_EVENT_ALLOW_TERMS):
        return False
    return any(b.lower() in low for b in BLOCK_TERMS)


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
    if age_days < 0 or age_days > 5:
        return False
    blob = f"{title} {desc}".lower()
    if any(k in blob for k in ["예보", "적설", "강설", "폭설", "눈이", "눈의 가능성", "날씨", "기온", "警報", "雪"]):
        return age_days <= 1
    if cat == "재난·안전" or is_disaster_item(title, desc):
        if any(k.lower() in blob for k in MAJOR_DISASTER_FOLLOWUP):
            return age_days <= 3
        return age_days <= 1
    if cat == "상품·채널":
        return age_days <= 4
    return age_days <= 3


def normalize_source(source: str, lang: str) -> str:
    src = re.sub(r"[\u3040-\u30ff\u4e00-\u9fff]+", " ", clean_text(source)).strip()
    src = re.sub(r"[!！]+$", "", src).strip()
    src = re.sub(r"\s+", " ", src)
    if not src or src.startswith("http"):
        src = "일본 언론" if lang == "ja" else "주요 언론"
    if lang == "ja" and "[일본 현지]" not in src:
        src = f"[일본 현지] {src}"
    return src


def event_cluster_key(title: str) -> str:
    t = re.sub(r"^[日\s]+", "", (title or "").lower())
    if any(k in t for k in ["지진", "강진", "여진", "후발지진", "거대지진", "쓰나미", "地震", "津波", "後発地震"]) or (
        "대피" in t and ("초긴장" in t or "큰 게 온다" in t)
    ):
        return "cluster:earthquake"
    if ("열차" in t or "지하철" in t or "전철" in t) and ("탈선" in t or "脱線" in t):
        return "cluster:tokyo_train_derailment"
    if ("오시아게" in t or "게이세이" in t or "京成" in t) and ("탈선" in t or "脱線" in t):
        return "cluster:keisei_derailment"
    if ("수도권" in t or "도쿄" in t or "首都圏" in t) and ("눈" in t or "적설" in t or "폭설" in t or "雪" in t):
        return "cluster:tokyo_snow"
    if "전용기" in t and "도쿄" in t:
        return "cluster:tokyo_private_jet"
    if "제주도의회" in t:
        return "cluster:jeju_council"
    toks = sorted(extract_content_tokens(t))[:3]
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
    if other_hits > own_hits and any(k in blob for k in ["강진", "화재", "탈선", "地震", "脱線"]):
        return False
    return True


def fetch_google_rss(query: str, lang: str = "ko", max_items: int = 25) -> list[dict]:
    encoded = urllib.parse.quote(query)
    url = (
        f"https://news.google.com/rss/search?q={encoded}&hl=ja&gl=JP&ceid=JP:ja"
        if lang == "ja"
        else f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    )
    req = urllib.request.Request(url, headers=HEADERS)
    items = []
    kst_tz = datetime.timezone(datetime.timedelta(hours=9))
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            root = ET.fromstring(resp.read())
        for node in root.findall("./channel/item")[:max_items]:
            raw_title = clean_text(node.findtext("title") or "")
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = clean_text(node.findtext("description") or "")
            title = re.sub(r"\s*-\s*[^-]+$", "", raw_title).strip() if " - " in raw_title else raw_title
            if full_title_key(title) in BLOCKED_TITLE_KEYS:
                continue
            if is_blocked(f"{raw_title} {desc}", link):
                continue
            source_el = node.find("source")
            source = normalize_source(source_el.text if source_el is not None else "", lang)
            try:
                pub_date = parsedate_to_datetime(pub_raw).astimezone(kst_tz).strftime("%Y-%m-%d")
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
    if any(k in low for k in ["대설", "기상 경보", "적설", "폭설", "결항", "회항", "운휴", "지연", "공항 폐쇄", "노선 변동", "탈선", "운행 중단"]):
        return "날씨·교통"
    if any(k in low for k in ["안보", "외교", "대사관", "치안", "제재"]):
        return "지정학·안보"
    if any(k in low for k in ["예약", "할인", "패키지", "프로모션", "특가", "모객"]):
        return "상품·채널"
    return "관광·수요"


def default_point_by_category(cat: str) -> str:
    return {
        "재난·안전": "현지 기상·재난 속보와 대피 동선을 확인해 출발 전·체류 중 안전 안내에 반영하세요.",
        "날씨·교통": "결항·지연·운휴 가능성을 점검해 공항 이동 및 현지 일정 안내에 반영하세요.",
        "상품·채널": "노선·예약 수요 변화와 현지 프로모션 동향을 상품 운영에 참고하세요.",
        "지정학·안보": "출입국·외교·안전 공지 변동을 확인해 현지 운영 리스크에 참고하세요.",
        "관광·수요": "현지 관광 트렌드와 계절 이슈를 고객 상담 및 일정 제안에 참고하세요.",
    }.get(cat, "관련 현지 동향을 확인해 업무에 참고하세요.")


def verify_image_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    if url in IMAGE_OK_CACHE:
        return IMAGE_OK_CACHE[url]
    ok = False
    try:
        req = urllib.request.Request(url, headers=HEADERS, method="HEAD")
        with urllib.request.urlopen(req, timeout=6) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            ok = resp.status == 200 and ("image" in ctype or not ctype)
    except Exception:
        try:
            req = urllib.request.Request(url, headers={**HEADERS, "Range": "bytes=0-0"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                ok = resp.status in (200, 206) and ("image" in ctype or not ctype)
        except Exception:
            ok = False
    IMAGE_OK_CACHE[url] = ok
    return ok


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
        if cand not in used and cand not in historical_thumbs and verify_image_url(cand):
            used.add(cand)
            return cand
    for i in range(len(all_pool)):
        cand = all_pool[(idx + i) % len(all_pool)]
        if cand not in used and verify_image_url(cand):
            used.add(cand)
            return cand
    for cand in all_pool:
        if verify_image_url(cand):
            return cand
    return SAFE_FALLBACK_THUMB.get(region, SAFE_FALLBACK_THUMB["tokyo"])


def gemini_translate_single(text: str, api_key: str) -> str:
    if not api_key or not text:
        return text
    payload = {
        "contents": [{"parts": [{"text": f"다음 일본어 뉴스 문장을 자연스러운 한국어 한 문장으로만 번역하세요. 다른 설명 금지:\n{text[:300]}"}]}],
    }
    for model in ("gemini-2.5-flash", "gemini-2.0-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            out = clean_text(res["candidates"][0]["content"]["parts"][0]["text"])
            if out and not has_kana(out):
                return out
        except Exception:
            continue
    return text


def translate_ja_to_ko(text: str, api_key: str = "") -> str:
    if not text or not has_kana(text):
        return text
    src = text[:350]
    if src in TRANSLATE_CACHE:
        return TRANSLATE_CACHE[src]

    q = urllib.parse.quote(src)

    try:
        url = f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl=ja&tl=ko&q={q}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = ""
        if isinstance(data, list) and data:
            if isinstance(data[0], str):
                out = data[0]
            elif isinstance(data[0], list) and data[0] and isinstance(data[0][0], str):
                out = data[0][0]
        out = clean_text(out)
        if out and not has_kana(out):
            TRANSLATE_CACHE[src] = out
            return out
    except Exception:
        pass

    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=ko&dt=t&q={q}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, list) and data and isinstance(data[0], list):
            out = clean_text("".join(part[0] for part in data[0] if part and part[0]))
            if out and not has_kana(out):
                TRANSLATE_CACHE[src] = out
                return out
    except Exception:
        pass

    try:
        url = f"https://api.mymemory.translated.net/get?q={q}&langpair=ja|ko"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = clean_text((data.get("responseData") or {}).get("translatedText") or "")
        if out and "MYMEMORY WARNING" not in out.upper() and not has_kana(out):
            TRANSLATE_CACHE[src] = out
            return out
    except Exception:
        pass

    if api_key:
        out = gemini_translate_single(src, api_key)
        if out and not has_kana(out):
            TRANSLATE_CACHE[src] = out
            return out

    time.sleep(0.2)
    return text


def gemini_translate_and_summarize(articles: list[dict], api_key: str) -> list[dict]:
    if not api_key or not articles:
        return articles
    payload = {
        "systemInstruction": {
            "parts": [{
                "text": (
                    "일본 3팀 브리핑 에디터입니다. 일본어·영어 제목/요약은 모두 자연스러운 한국어로 번역·요약하고, "
                    "title, summary, point에 히라가나/가타카나를 절대 남기지 마세요. "
                    '반드시 JSON 배열만 반환: [{"id":"...","title":"...","category":"재난·안전|날씨·교통|관광·수요|상품·채널|지정학·안보","summary":"...","point":"..."}]'
                )
            }]
        },
        "contents": [{"parts": [{"text": json.dumps(articles, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    for model in ("gemini-2.5-flash", "gemini-2.0-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            raw_text = res["candidates"][0]["content"]["parts"][0]["text"].strip()
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text)
            enriched = json.loads(raw_text)
            by_id = {e["id"]: e for e in enriched if isinstance(e, dict) and "id" in e}
            for a in articles:
                e = by_id.get(a["id"])
                if e:
                    for k in ("title", "category", "summary", "point"):
                        if e.get(k):
                            a[k] = clean_text(e[k])
            return articles
        except Exception as exc:
            print(f"[WARN] Gemini 호출 실패 ({model}): {type(exc).__name__} - {exc}")
    return articles


def score_priority(item: dict, today_str: str) -> int:
    blob = f"{item['title']} {item['desc']}".lower()
    score = 0
    if item.get("date") == today_str:
        score += 30
    if any(k in blob for k in ["지진", "강진", "후발지진", "쓰나미", "탈선", "결항", "운휴", "폭설", "대피", "脱線", "欠航", "大雪"]):
        score += 10
    if item.get("lang") == "ko":
        score += 4
    return score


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
    if kst_today.weekday() >= 5:
        print("[SKIP] 주말에는 발행하지 않습니다.")
        return

    today_str = kst_today.strftime("%Y-%m-%d")
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    data = load_existing_data()
    issues = data["issues"]

    recent_dates = sorted([d for d in issues.keys() if d != today_str], reverse=True)[:RECENT_PENALTY_DAYS]
    past_titles, past_urls, past_clusters, past_domains, historical_thumbs = set(), set(), set(), set(), set()
    past_token_sets: list[set[str]] = []
    for d_key in recent_dates:
        for art in issues[d_key].get("articles", []):
            title_prev = art.get("title", "")
            nt = norm_title(title_prev)
            if nt:
                past_titles.add(nt)
            toks = extract_content_tokens(title_prev)
            if toks:
                past_token_sets.append(toks)
            if art.get("url"):
                past_urls.add(art["url"])
                dom = extract_domain(art["url"])
                if dom:
                    past_domains.add(dom)
            ck = event_cluster_key(title_prev)
            if ck:
                past_clusters.add(ck)
            if art.get("thumbnail"):
                historical_thumbs.add(art["thumbnail"])

    q1 = build_queries("1d")
    q2 = build_queries("2d")
    q5 = build_queries("5d")
    pools = {
        "tokyo": (
            fetch_google_rss(q1["tokyo"]["ko_main"], "ko", 25)
            + fetch_google_rss(q2["tokyo"]["ko_main"], "ko", 25)
            + fetch_google_rss(q2["tokyo"]["ko_disaster"], "ko", 12)
            + fetch_google_rss(q5["tokyo"]["ko_main"], "ko", 25)
            + fetch_google_rss(q2["tokyo"]["ja"], "ja", 12)
        ),
        "hokkaido": (
            fetch_google_rss(q1["hokkaido"]["ko_main"], "ko", 25)
            + fetch_google_rss(q2["hokkaido"]["ko_main"], "ko", 25)
            + fetch_google_rss(q2["hokkaido"]["ko_disaster"], "ko", 12)
            + fetch_google_rss(q5["hokkaido"]["ko_main"], "ko", 25)
            + fetch_google_rss(q2["hokkaido"]["ja"], "ja", 12)
        ),
    }

    seen_titles = set(past_titles)
    seen_urls = set(past_urls) | set(BLOCKED_URLS)
    seen_clusters = set(past_clusters)
    seen_token_sets = list(past_token_sets)
    cat_counts = {}
    ja_total = 0
    disaster_by_region = {"tokyo": 0, "hokkaido": 0}
    picked_by_region = {"tokyo": [], "hokkaido": []}

    def try_add(region: str, item: dict, check_fresh: bool, check_cat_cap: bool, check_ja_cap: bool, check_region: bool) -> bool:
        nonlocal ja_total
        if len(picked_by_region[region]) >= TARGET_PER_REGION:
            return False
        try:
            pub_dt = datetime.date.fromisoformat(item["date"])
            age_days = (kst_today - pub_dt).days
            if age_days > 5 or age_days < 0:
                return False
        except Exception:
            return False
        if full_title_key(item["title"]) in BLOCKED_TITLE_KEYS:
            return False
        raw_blob = f"{item['title']} {item['desc']}".lower()
        if ("단독 공연" in raw_blob or "단독공연" in raw_blob) and not any(
            k in raw_blob for k in ("도쿄돔", "삿포로돔", "국립경기장", "돔투어", "페스티벌")
        ):
            return False
        if item["url"] in seen_urls or is_blocked(f"{item['title']} {item['desc']}", item["url"]):
            return False
        is_ja = item["lang"] == "ja"
        if check_ja_cap and is_ja and ja_total >= JA_TOTAL_MAX:
            return False

        if check_region and not is_region_match(region, item["title"], item["desc"]):
            return False

        if is_ja:
            title_ko = translate_ja_to_ko(item["title"], gemini_key)
            if has_kana(title_ko):
                return False
            desc_ko = translate_ja_to_ko(item["desc"], gemini_key)
            if has_kana(desc_ko):
                desc_ko = title_ko
        else:
            title_ko = item["title"]
            desc_ko = item["desc"]

        if full_title_key(title_ko) in BLOCKED_TITLE_KEYS:
            return False
        if is_blocked(f"{item['title']} {item['desc']} {title_ko} {desc_ko}", item["url"]):
            return False
        if check_region and not is_region_match(region, f"{item['title']} {title_ko}", f"{item['desc']} {desc_ko}"):
            return False

        cat = classify_category(f"{title_ko} {desc_ko}")
        if check_fresh and not is_fresh_by_category(item["date"], cat, title_ko, desc_ko, kst_today):
            return False
        if check_cat_cap and cat_counts.get(cat, 0) >= MAX_PER_CATEGORY_TOTAL:
            return False
        is_dis = is_disaster_item(title_ko, desc_ko)
        if check_fresh and is_dis and disaster_by_region[region] >= MAX_DISASTER_PER_REGION:
            return False

        nt = norm_title(title_ko)
        cluster = event_cluster_key(title_ko)
        if not nt or nt in seen_titles:
            return False
        if cluster and cluster in seen_clusters:
            return False
        if is_similar_title(title_ko, seen_token_sets):
            return False

        seen_urls.add(item["url"])
        seen_titles.add(nt)
        if cluster:
            seen_clusters.add(cluster)
        toks = extract_content_tokens(title_ko)
        if toks:
            seen_token_sets.append(toks)
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        if is_ja:
            ja_total += 1
        if is_dis:
            disaster_by_region[region] += 1
        picked_by_region[region].append({**item, "title_ko": title_ko, "desc_ko": desc_ko, "cat": cat})
        return True

    for region in ("tokyo", "hokkaido"):
        if ja_total >= JA_TOTAL_MIN:
            break
        for item in sorted(pools[region], key=lambda x: (-score_priority(x, today_str), 1 if extract_domain(x["url"]) in past_domains else 0)):
            if item["lang"] == "ja" and try_add(region, item, True, True, True, True):
                break

    for region in ("tokyo", "hokkaido"):
        for item in sorted(pools[region], key=lambda x: (-score_priority(x, today_str), 1 if x["lang"] == "ja" else 0, 1 if extract_domain(x["url"]) in past_domains else 0)):
            if len(picked_by_region[region]) >= TARGET_PER_REGION:
                break
            try_add(region, item, True, True, True, True)

    for region in ("tokyo", "hokkaido"):
        for item in sorted(pools[region], key=lambda x: (-score_priority(x, today_str), 1 if x["lang"] == "ja" else 0)):
            if len(picked_by_region[region]) >= TARGET_PER_REGION:
                break
            try_add(region, item, True, False, True, True)

    for region in ("tokyo", "hokkaido"):
        for item in sorted(pools[region], key=lambda x: (-score_priority(x, today_str), 1 if x["lang"] == "ja" else 0)):
            if len(picked_by_region[region]) >= TARGET_PER_REGION:
                break
            try_add(region, item, False, False, True, True)

    new_articles = []
    used_thumbs = set()
    for region in ("tokyo", "hokkaido"):
        for idx, item in enumerate(picked_by_region[region][:TARGET_PER_REGION], start=1):
            cat = item["cat"]
            summary = item["desc_ko"] if len(item["desc_ko"]) >= 25 else f"{item['title_ko']} ({item['source']})"
            thumb = pick_thumbnail(region, f"{today_str}-{region}-{item['title_ko']}", used_thumbs, cat, historical_thumbs)
            new_articles.append({
                "id": f"{region}-{today_str.replace('-', '')}-{idx:02d}",
                "region": region,
                "lang": item["lang"],
                "category": cat,
                "lead": region == "tokyo" and idx == 1,
                "title": item["title_ko"],
                "summary": summary,
                "point": default_point_by_category(cat),
                "source": item["source"],
                "date": item["date"],
                "url": item["url"],
                "thumbnail": thumb,
            })

    if gemini_key and new_articles:
        new_articles = gemini_translate_and_summarize(new_articles, gemini_key)

    clean_articles = []
    for a in new_articles:
        if has_kana(a.get("title", "")):
            a["title"] = translate_ja_to_ko(a["title"], gemini_key)
        if has_kana(a.get("summary", "")):
            a["summary"] = translate_ja_to_ko(a["summary"], gemini_key)
        if full_title_key(a.get("title", "")) in BLOCKED_TITLE_KEYS:
            continue
        blob = f"{a.get('title', '')} {a.get('summary', '')}".lower()
        if ("단독 공연" in blob or "단독공연" in blob) and not any(
            k in blob for k in ("도쿄돔", "삿포로돔", "국립경기장", "돔투어", "페스티벌")
        ):
            continue
        if is_blocked(f"{a.get('title', '')} {a.get('summary', '')}", a.get("url", "")):
            continue
        if has_kana(a.get("title", "")):
            continue
        if has_kana(a.get("summary", "")):
            a["summary"] = a["title"]
        a["source"] = normalize_source(a.get("source", ""), a.get("lang", "ko"))
        clean_articles.append(a)

    if not clean_articles:
        print("[WARN] 조건을 만족하는 신규 기사가 없어 기존 데이터를 유지합니다.")
        return

    clean_articles[0]["lead"] = True
    issues[today_str] = {
        "issueLabel": format_issue_label(kst_today),
        "articles": clean_articles,
    }
    sorted_dates = sorted(issues.keys(), reverse=True)[:MAX_ARCHIVE_DAYS]
    data["defaultDate"] = sorted_dates[0]
    data["issues"] = {d: issues[d] for d in sorted_dates}

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] {today_str} 업데이트 완료 (총 {len(clean_articles)}건, 일본현지 {ja_total}건)")


if __name__ == "__main__":
    main()
