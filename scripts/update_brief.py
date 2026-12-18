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

TOKYO_THUMBS = [
    "https://images.unsplash.com/photo-1540959733332-eab4deabeeaf?auto=format&fit=crop&w=900&q=80",
    "https://images.unsplash.com/photo-1503899036084-c55cdd92da26?auto=format&fit=crop&w=800&q=80",
    "https://images.unsplash.com/photo-1513407030348-c983a97b98d8?auto=format&fit=crop&w=800&q=80",
    "https://images.unsplash.com/photo-1536098561742-ca998e48cbcc?auto=format&fit=crop&w=800&q=80",
]
HOKKAIDO_THUMBS = [
    "https://images.unsplash.com/photo-1548777123-e216912df7d5?auto=format&fit=crop&w=800&q=80",
    "https://images.unsplash.com/photo-1517299321609-52687d1bc55a?auto=format&fit=crop&w=800&q=80",
    "https://images.unsplash.com/photo-1542051841857-5f90071e7989?auto=format&fit=crop&w=800&q=80",
    "https://images.unsplash.com/photo-1491002052546-bf38f186af56?auto=format&fit=crop&w=800&q=80",
]

RSS_QUERIES = {
    "tokyo": {
        "ko": "(도쿄 OR 동경 OR 요코하마 OR 하코네 OR 닛코) (여행 OR 관광 OR 경제 OR 정치 OR 축제 OR 엔화 OR 공연 OR 콘서트 OR 문화) when:7d",
        "ja": "(東京 OR 横浜 OR 箱根 OR 日光) (観光 OR 経済 OR 交通 OR イベント OR インバウンド OR ライブ OR コンサート OR 公演 OR エンタメ) when:7d",
        "ent_ko": "(도쿄 OR 도쿄돔 OR 일본) (BTS OR 방탄 OR 방탄소년단 OR 빅뱅 OR K팝 OR 콘서트 OR 공연 OR 내한 OR 연예) when:7d",
    },
    "hokkaido": {
        "ko": "(북해도 OR 홋카이도 OR 삿포로 OR 오타루) (여행 OR 관광 OR 폭설 OR 항공 OR 경제 OR 안보 OR 축제 OR 콘서트 OR 공연) when:7d",
        "ja": "(北海道 OR 札幌 OR 小樽 OR 新千歳空港) (観光 OR 大雪 OR 航空 OR 経済 OR 交通 OR イベント OR ライブ OR コンサート OR 公演) when:7d",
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
    return (data.get("responseData") or {}).get("translatedText", "").strip()


def translate_ja_to_ko_fallback(text: str) -> str:
    """Google 번역 → MyMemory 번역 2중 백업으로 일본어를 한국어로 번역합니다."""
    if not text:
        return text
    chunks = [text[i:i + 350] for i in range(0, len(text), 350)]
    results = []
    for chunk in chunks:
        translated = ""
        try:
            translated = translate_with_google(chunk)
        except Exception as exc:
            print(f"[WARN] Google 백업 번역 실패: {exc}")
        if not translated or translated == chunk:
            try:
                translated = translate_with_mymemory(chunk)
            except Exception as exc:
                print(f"[WARN] MyMemory 백업 번역 실패: {exc}")
        results.append(translated or chunk)
    return " ".join(results).strip()


def resolve_real_url(link: str) -> str:
    """Google News RSS 링크를 실제 언론사 URL로 디코딩합니다."""
    if not link or "news.google.com" not in link:
        return link

    # 1순위: googlenewsdecoder 패키지가 설치돼 있으면 사용
    try:
        from googlenewsdecoder import new_decoderv1
        decoded = new_decoderv1(link, interval=1)
        if decoded.get("status") and decoded.get("decoded_url"):
            return decoded["decoded_url"]
    except Exception:
        pass

    # 2순위: 기본 리다이렉트 추적
    try:
        req = urllib.request.Request(link, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            final_url = resp.geturl()
            if (
                final_url
                and final_url.startswith("http")
                and "news.google.com" not in final_url
                and "google.com/sorry" not in final_url
            ):
                return final_url
    except Exception:
        pass

    return link


def is_usable_image_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    lower = url.lower()
    blocked = ["googleusercontent.com", "news.google.com", "gstatic.com", "logo", "favicon", "1x1", "sprite", "banner_default"]
    return not any(b in lower for b in blocked)


def extract_rss_image(node: ET.Element, raw_desc: str) -> str:
    for el in node.iter():
        tag = el.tag.lower()
        if tag.endswith("content") or tag.endswith("thumbnail") or tag.endswith("enclosure"):
            url = (el.attrib.get("url") or "").strip()
            media_type = (el.attrib.get("type") or "").lower()
            if is_usable_image_url(url) and (not media_type or "image" in media_type):
                return url
    match = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', raw_desc or "", re.IGNORECASE)
    if match and is_usable_image_url(match.group(1)):
        return match.group(1)
    return ""


def extract_og_image(article_url: str) -> str:
    """실제 언론사 페이지에서 og:image / twitter:image를 추출합니다."""
    if not article_url or "news.google.com" in article_url or not article_url.startswith("http"):
        return ""
    try:
        req = urllib.request.Request(article_url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype:
                return ""
            raw_html = resp.read(220000).decode("utf-8", errors="ignore")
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
    except Exception as exc:
        print(f"[WARN] og:image 추출 실패 ({article_url[:50]}): {exc}")
    return ""


def pick_unique_thumbnail(region: str, seed_text: str, used_thumbs: set[str], extracted_url: str) -> str:
    if extracted_url and extracted_url not in used_thumbs and is_usable_image_url(extracted_url):
        used_thumbs.add(extracted_url)
        return extracted_url

    pool = (TOKYO_THUMBS + HOKKAIDO_THUMBS) if region == "tokyo" else (HOKKAIDO_THUMBS + TOKYO_THUMBS)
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
        return "도쿄 도심·공연·문화 이슈와 요코하마·하코네·닛코 등 근교 연계 일정 기획·상담에 참고하기 좋은 소식입니다."
    return "계절별 북해도 수요 흐름과 현지 공연·이벤트 정보를 상품 구성 및 고객 안내에 반영해 볼 수 있습니다."


def fetch_rss_items(query: str, lang: str = "ko", max_items: int =
