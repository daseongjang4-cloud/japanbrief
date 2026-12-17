import datetime
import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

# 저장 파일 경로 (저장소 루트의 data.json)
DATA_PATH = Path("data.json")
MAX_ARCHIVE_DAYS = 30  # 최근 30일치 아카이브 유지

# 권역별 썸네일 풀 (기사 중복 느낌을 줄이기 위해 순환 배치)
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

# Google News 한국어 + 일본어(현지) RSS 검색어 (동경·관동 / 북해도 총괄)
RSS_QUERIES = {
    "tokyo": {
        "ko": "(도쿄 OR 동경 OR 요코하마 OR 하코네 OR 닛코) (여행 OR 관광 OR 경제 OR 정치 OR 축제 OR 엔화)",
        "ja": "(東京 OR 横浜 OR 箱根 OR 日光) (観光 OR 経済 OR 交通 OR イベント OR インバウンド OR ニュース)",
    },
    "hokkaido": {
        "ko": "(북해도 OR 홋카이도 OR 삿포로 OR 오타루) (여행 OR 관광 OR 폭설 OR 항공 OR 경제 OR 안보 OR 축제)",
        "ja": "(北海道 OR 札幌 OR 小樽 OR 新千歳空港) (観光 OR 大雪 OR 航空 OR 経済 OR 交通 OR イベント)",
    },
}

DAYS_KR = ["월요일", "화요일", "수요일", "목요일", "금요일"]


def now_kst() -> datetime.datetime:
    """현재 한국 시간(KST, UTC+9)을 반환합니다."""
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))


def format_issue_label(dt: datetime.date) -> str:
    """YYYY년 MM월 DD일 요일 형식으로 변환합니다."""
    return f"{dt.year}년 {dt.month:02d}월 {dt.day:02d}일 {DAYS_KR[dt.weekday()]}"


def strip_html(text: str) -> str:
    """HTML 태그 및 엔티티를 제거하고 공백을 정리합니다."""
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", html.unescape(text))
    return re.sub(r"\s+", " ", cleaned).strip()


def has_japanese(text: str) -> bool:
    """히라가나·가타카나 등 일본어 문자가 남아 있는지 확인합니다."""
    return bool(re.search(r"[\u3040-\u30ff]", text or ""))


def translate_ja_to_ko_fallback(text: str) -> str:
    """Gemini 실패 시 무료 Google 번역 API로 일본어를 한국어로 번역합니다."""
    if not text:
        return text
    try:
        q = urllib.parse.quote(text[:450])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=ko&dt=t&q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        translated = "".join(part[0] for part in data[0] if part and part[0]).strip()
        return translated or text
    except Exception as exc:
        print(f"[WARN] 백업 번역 실패: {exc}")
        return text


def resolve_real_url(link: str, original_title: str = "", lang: str = "ko") -> str:
    """Google News 경유 주소를 실제 언론사 URL로 풀고, 실패 시 네이버/야후 뉴스 검색으로 연결합니다."""
    if not link or "news.google.com" not in link:
        return link
    try:
        req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            final_url = resp.geturl()
            if final_url and "news.google.com" not in final_url and "google.com/sorry" not in final_url:
                return final_url
    except Exception:
        pass

    # 경유 주소 해석 실패 시 구글 차단/요약 페이지 대신 실제 뉴스 검색 결과로 연결
    if original_title:
        q = urllib.parse.quote(original_title)
        if lang == "ja":
            return f"https://news.yahoo.co.jp/search?p={q}"
        return f"https://search.naver.com/search.naver?where=news&query={q}"
    return link


def classify_category(text: str) -> str:
    """기사 키워드를 기반으로 카테고리를 분류합니다."""
    if any(k in text for k in ["미사일", "안보", "정부", "외교", "군사", "총리", "의회", "북한", "러시아", "대만", "政府", "安全", "外交", "首相"]):
        return "정치·안보"
    if any(k in text for k in ["환율", "엔화", "엔저", "무역", "물가", "소비세", "적자", "유가", "증시", "금리", "경제", "経済", "物価", "円安", "航空", "運休"]):
        return "경제·시사"
    return "관광·이벤트"


def default_point(region: str, category: str) -> str:
    """AI 요약 키가 없을 때 사용하는 기본 실무 포인트 문구입니다."""
    if category == "정치·안보":
        return "지정학적 헤드라인이 고객 심리에 미칠 수 있어 항공 운항 및 현지 안전 동향을 수시로 점검할 필요가 있습니다."
    if category == "경제·시사":
        return "환율·물가·항공 변동은 현지 지상비와 고객 소비 여력에 직접 영향을 미치는 핵심 변수입니다."
    if region == "tokyo":
        return "도쿄 본도심뿐 아니라 요코하마·하코네·닛코 등 근교 연계 일정 기획·상담에 참고하기 좋은 이슈입니다."
    return "계절별 북해도 수요 흐름과 현지 이벤트 정보를 상품 구성 및 고객 안내에 반영해 볼 수 있습니다."


def fetch_rss_items(query: str, lang: str = "ko", max_items: int = 12) -> list[dict]:
    """Google News RSS에서 한국어(ko) 또는 일본 현지(ja) 최신 기사를 수집합니다."""
    encoded = urllib.parse.quote(query)
    if lang == "ja":
        url = f"https://news.google.com/rss/search?q={encoded}&hl=ja&gl=JP&ceid=JP:ja"
    else:
        url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; JapanTeam3BriefBot/1.0)"},
    )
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
            source = strip_html(source_el.text) if source_el is not None and source_el.text else ("日本メディア" if lang == "ja" else "주요 언론")
            if lang == "ja" and "[일본 현지]" not in source:
                source = f"[일본 현지] {source}"

            # Google News 제목 끝의 " - 언론사" 제거
            title = re.sub(r"\s*-\s*[^-]+$", "", raw_title).strip() if " - " in raw_title else raw_title

            try:
                pub_date = parsedate_to_datetime(pub_raw).strftime("%Y-%m-%d")
            except Exception:
                pub_date = now_kst().strftime("%Y-%m-%d")

            if title and link:
                items.append({
                    "title": title,
                    "url": resolve_article_url(link),
                    "source": source,
                    "date": pub_date,
                    "desc": desc,
                    "lang": lang,
                })
    except Exception as exc:
        print(f"[WARN] RSS 수집 실패 ({lang} / {query}): {exc}")
    return items


def dedupe_and_pick(items: list[dict], existing_titles: set[str], limit: int = 2) -> list[dict]:
    """유사·중복 제목을 제외하고 권역별 상위 기사만 선별합니다."""
    picked = []
    seen_tokens = []

    for item in items:
        norm_title = re.sub(r"[^가-힣ぁ-んァ-ン一-龥a-zA-Z0-9]", "", item["title"])[:18]
        if not norm_title or norm_title in existing_titles:
            continue

        tokens = set(re.findall(r"[가-힣]{2,}", item["title"]))
        # 같은 보도 중복 방지 (핵심 단어 60% 이상 겹치면 건너뜀)
        is_dup = False
        for prev_tokens in seen_tokens:
            if tokens and prev_tokens:
                overlap = len(tokens & prev_tokens) / max(1, min(len(tokens), len(prev_tokens)))
                if overlap >= 0.6:
                    is_dup = True
                    break
        if is_dup:
            continue

        picked.append(item)
        seen_tokens.append(tokens)
        existing_titles.add(norm_title)
        if len(picked) >= limit:
            break

    return picked


def summarize_with_gemini(articles: list[dict], api_key: str) -> list[dict]:
    """GEMINI_API_KEY가 설정된 경우 일본 현지 기사 번역·요약 및 실무 포인트를 고도화합니다."""
    if not api_key or not articles:
        return articles

    prompt_items = [
        {
            "id": a["id"],
            "region": a["region"],
            "lang": a.get("lang", "ko"),
            "title": a["title"],
            "source": a["source"],
            "desc": a.get("desc", ""),
        }
        for a in articles
    ]
    system_prompt = (
        "당신은 모두투어 일본 3팀의 에디터입니다. 조선일보의 간결한 저널 문체와 맥킨지 스타일의 실무 인사이트를 결합해, "
        "주어진 각 기사에 대해 JSON 배열로 반환하세요. "
        "특히 lang이 'ja'인 일본 현지 뉴스는 제목(title)까지 반드시 자연스러운 한국어로 번역해서 넣어주세요. "
        "각 원소는 "
        '{"id": "...", "title": "한국어 기사 제목", "category": "정치·안보|경제·시사|관광·이벤트", '
        '"summary": "3~4문장의 사실 중심 한국어 요약", "point": "여행사 실무 관점 1~2문장 인사이트"} '
        "형식을 정확히 지켜야 합니다. 새로운 사실을 지어내지 마세요."
    )

    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": json.dumps(prompt_items, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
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
        print("[INFO] Gemini API 번역 및 요약 보강 완료")
    except Exception as exc:
        print(f"[WARN] Gemini 요약 건너뜀 (백업 번역 적용): {exc}")

    # Gemini가 건너뛰어졌거나 일본어가 남아 있는 경우 반드시 한국어로 번역
    for a in articles:
        if a.get("lang") == "ja" or has_japanese(a.get("title", "")):
            if has_japanese(a.get("title", "")):
                a["title"] = translate_ja_to_ko(a["title"])
            if has_japanese(a.get("summary", "")):
                a["summary"] = translate_ja_to_ko(a["summary"])
    return articles


def load_existing_data() -> dict:
    """기존 data.json을 불러옵니다."""
    if DATA_PATH.exists():
        try:
            data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("issues"), dict):
                return data
        except Exception as exc:
            print(f"[WARN] 기존 data.json 파싱 실패: {exc}")
    return {"defaultDate": "", "issues": {}}


def main() -> None:
    kst_today = now_kst().date()
    today_str = kst_today.strftime("%Y-%m-%d")

    data = load_existing_data()
    issues = data["issues"]

    # 최근 7일간 이미 수록된 기사 제목 수집 (중복 게재 방지)
    existing_titles = set()
    for d_key, issue in issues.items():
        if d_key == today_str:
            continue
        for art in issue.get("articles", []):
            norm = re.sub(r"[^가-힣ぁ-んァ-ン一-龥a-zA-Z0-9]", "", art.get("title", ""))[:18]
            if norm:
                existing_titles.add(norm)

    # 권역별 한국 뉴스 2건 + 일본 현지 뉴스 1건 = 총 3건씩 (하루 총 6건)
    tokyo_picked = (
        dedupe_and_pick(fetch_rss_items(RSS_QUERIES["tokyo"]["ko"], "ko", max_items=12), existing_titles, limit=2)
        + dedupe_and_pick(fetch_rss_items(RSS_QUERIES["tokyo"]["ja"], "ja", max_items=10), existing_titles, limit=1)
    )
    hokkaido_picked = (
        dedupe_and_pick(fetch_rss_items(RSS_QUERIES["hokkaido"]["ko"], "ko", max_items=12), existing_titles, limit=2)
        + dedupe_and_pick(fetch_rss_items(RSS_QUERIES["hokkaido"]["ja"], "ja", max_items=10), existing_titles, limit=1)
    )

    if not tokyo_picked and not hokkaido_picked:
        print("[WARN] 새로 수집된 기사가 없어 기존 data.json을 유지합니다.")
        return

    new_articles = []
    for idx, item in enumerate(tokyo_picked, start=1):
        cat = classify_category(f"{item['title']} {item['desc']}")
        real_url = resolve_real_url(item["url"], item["title"], item["lang"])
        summary = item["desc"] if len(item["desc"]) >= 40 else f"{item['title']}. {item['source']} 보도 기준 주요 동경·관동 지역 이슈입니다. 원문 기사에서 상세 내용을 확인하실 수 있습니다."
        new_articles.append({
            "id": f"tokyo-{today_str.replace('-', '')}-{idx:02d}",
            "region": "tokyo",
            "category": cat,
            "lead": idx == 1,
            "title": item["title"],
            "summary": summary,
            "point": default_point("tokyo", cat),
            "source": item["source"],
            "date": item["date"],
            "url": real_url,
            "thumbnail": TOKYO_THUMBS[(idx - 1) % len(TOKYO_THUMBS)],
            "desc": item["desc"],
            "lang": item["lang"],
        })

    for idx, item in enumerate(hokkaido_picked, start=1):
        cat = classify_category(f"{item['title']} {item['desc']}")
        real_url = resolve_real_url(item["url"], item["title"], item["lang"])
        summary = item["desc"] if len(item["desc"]) >= 40 else f"{item['title']}. {item['source']} 보도 기준 주요 북해도(총괄) 지역 이슈입니다. 원문 기사에서 상세 내용을 확인하실 수 있습니다."
        new_articles.append({
            "id": f"hokkaido-{today_str.replace('-', '')}-{idx:02d}",
            "region": "hokkaido",
            "category": cat,
            "lead": False,
            "title": item["title"],
            "summary": summary,
            "point": default_point("hokkaido", cat),
            "source": item["source"],
            "date": item["date"],
            "url": real_url,
            "thumbnail": HOKKAIDO_THUMBS[(idx - 1) % len(HOKKAIDO_THUMBS)],
            "desc": item["desc"],
            "lang": item["lang"],
        })

    # 선택 사항: GitHub Secret에 GEMINI_API_KEY가 있으면 고품질 번역·요약·인사이트 적용
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        new_articles = summarize_with_gemini(new_articles, gemini_key)

    # 최종 이중 안전장치: Gemini가 실패했거나 일본어가 남아 있으면 무료 번역기로 강제 번역
    for art in new_articles:
        if art.get("lang") == "ja" or has_japanese(art["title"]) or has_japanese(art["summary"]):
            if has_japanese(art["title"]) or (art.get("lang") == "ja" and not re.search(r"[가-힣]", art["title"])):
                art["title"] = translate_ja_to_ko_fallback(art["title"])
            if has_japanese(art["summary"]):
                art["summary"] = translate_ja_to_ko_fallback(art["summary"])

    # 임시 필드 제거 후 저장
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
