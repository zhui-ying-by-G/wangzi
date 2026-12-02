from __future__ import annotations

import argparse
import calendar
import html
import html.parser
import json
import os
import re
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BEIJING = ZoneInfo("Asia/Shanghai")
MAX_MESSAGE_CHARS = 28000
MAX_MESSAGE_BYTES = 30000
USER_AGENT = "Mozilla/5.0 (compatible; TechNewsDigest/2.0)"
TRANSLATION_BATCH_SIZE = 12
TRANSLATION_TIMEOUT = (10, 75)


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    category: str
    keywords: tuple[str, ...] = ()
    preprint: bool = False


@dataclass(frozen=True)
class Article:
    category: str
    title: str
    link: str
    source: str
    published: datetime
    summary: str = ""
    preprint: bool = False


@dataclass(frozen=True)
class Quote:
    category: str
    title: str
    link: str
    source: str
    published: datetime
    summary: str


CATEGORIES = {
    "ai": "AI 新模型与研究",
    "hardware": "算力与硬件",
    "policy": "全球科技政策",
    "stocks": "科技公司股价",
    "science": "前沿科学",
}

KEYWORDS = {
    "ai": (
        r"\bAI\b|人工智能|大模型|语言模型|多模态|智能体|推理模型|机器学习|"
        r"GPT|Gemini|Claude|Llama|Qwen|DeepSeek|Mistral|Grok|Sora|模型|开源"
    ),
    "hardware": (
        r"芯片|半导体|算力|显卡|GPU|CPU|服务器|数据中心|光刻|晶圆|存储|HBM|"
        r"英伟达|AMD|Intel|NVIDIA|TSMC|台积电|ASML|Broadcom|Qualcomm|ARM|"
        r"chip|semiconductor|processor|data cent|accelerat|computing"
    ),
    "policy": (
        r"政策|监管|法案|条例|出口管制|关税|制裁|补贴|审查|立法|政府|总统|"
        r"policy|regulat|legislat|export control|tariff|sanction|subsid|"
        r"antitrust|executive order|\bban\b|government|council|ministry|"
        r"\bBIS rule\b|White House|Congress|European Commission|Trump|Biden|"
        r"国务院|工信部|商务部|loophole"
    ),
    "stocks": (
        r"股价|股票|大涨|暴跌|涨停|跌停|市值|财报|证券|"
        r"stock|shares|surge|plunge|jump|fall|rally|earnings|market"
    ),
    "science": (
        r"研究|发现|突破|首次|科学家|实验|论文|量子|聚变|材料|基因|宇宙|"
        r"物理|生物|气候|能源|脑科学|research|discover|breakthrough|"
        r"quantum|fusion|genome|physics|biology|climate|energy"
    ),
}

SCORE_TERMS = {
    "ai": (("launch", 5), ("release", 5), ("unveil", 5), ("introduc", 5), ("发布", 5), ("推出", 5), ("模型", 3)),
    "hardware": (("launch", 4), ("unveil", 4), ("发布", 4), ("breakthrough", 3), ("chip", 2), ("GPU", 2), ("芯片", 2)),
    "policy": (("executive order", 6), ("export control", 6), ("sanction", 6), ("ban", 5), ("tariff", 5), ("出口管制", 6), ("关税", 5), ("法案", 5)),
    "stocks": (("surge", 5), ("plunge", 5), ("jump", 4), ("rally", 4), ("大涨", 5), ("暴涨", 5), ("暴跌", 5), ("跌停", 5), ("涨停", 5)),
    "science": (("breakthrough", 6), ("first", 4), ("discover", 4), ("突破", 6), ("首次", 4), ("发现", 3)),
}


def google_news_feed(name: str, query: str, category: str, region: str = "US") -> Feed:
    params = {"q": f"{query} when:2d", "hl": "zh-CN" if region == "CN" else "en", "gl": region, "ceid": f"{region}:{'zh-Hans' if region == 'CN' else 'en'}"}
    return Feed(name, f"https://news.google.com/rss/search?{urlencode(params)}", category)


FEEDS = [
    Feed("OpenAI", "https://openai.com/news/rss.xml", "ai"),
    Feed("Google DeepMind", "https://deepmind.google/blog/rss.xml", "ai"),
    Feed("Google AI", "https://blog.google/technology/ai/rss/", "ai"),
    Feed("Qwen", "https://qwenlm.github.io/blog/index.xml", "ai"),
    Feed("Hugging Face", "https://huggingface.co/blog/feed.xml", "ai"),
    Feed("Mistral AI", "https://mistral.ai/news/rss", "ai"),
    Feed("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", "ai"),
    Feed("NVIDIA", "https://blogs.nvidia.com/feed/", "hardware"),
    Feed("TechCrunch Hardware", "https://techcrunch.com/category/hardware/feed/", "hardware"),
    Feed("Tom's Hardware", "https://www.tomshardware.com/feeds.xml", "hardware"),
    Feed("CNBC Technology", "https://www.cnbc.com/id/19854910/device/rss/rss.html", "hardware"),
    Feed("Ars Technica", "https://arstechnica.com/feed/", "hardware"),
    Feed("欧盟数字战略", "https://digital-strategy.ec.europa.eu/en/rss.xml", "policy"),
    Feed("美国贸易代表办公室", "https://ustr.gov/rss.xml", "policy"),
    Feed("英国政府", "https://www.gov.uk/search/all.atom?keywords=artificial+intelligence+semiconductor+quantum+export+controls", "policy"),
    google_news_feed("美国科技政策", "(AI OR semiconductor OR quantum OR biotechnology) (policy OR regulation OR export controls OR tariffs OR subsidy OR ban)", "policy", "US"),
    google_news_feed("中国科技政策", "(人工智能 OR 半导体 OR 芯片 OR 量子 OR 生物技术) (政策 OR 监管 OR 出口管制 OR 关税 OR 补贴 OR 禁令)", "policy", "CN"),
    google_news_feed("欧盟科技政策", "(AI OR semiconductor OR quantum OR biotechnology) (policy OR regulation OR export controls OR tariffs OR subsidy OR ban)", "policy", "DE"),
    google_news_feed("英国科技政策", "(AI OR semiconductor OR quantum OR biotechnology) (policy OR regulation OR export controls OR tariffs OR subsidy OR ban)", "policy", "GB"),
    google_news_feed("日本科技政策", "(AI OR semiconductor OR quantum OR biotechnology) (policy OR regulation OR export controls OR tariffs OR subsidy OR ban)", "policy", "JP"),
    google_news_feed("印度科技政策", "(AI OR semiconductor OR quantum OR biotechnology) (policy OR regulation OR export controls OR tariffs OR subsidy OR ban)", "policy", "IN"),
    google_news_feed("科技股异动报道", "(NVIDIA OR AMD OR Intel OR TSMC OR Broadcom OR Microsoft OR Apple OR Alphabet OR Amazon OR Meta OR Tesla OR Alibaba OR Tencent) (stock OR shares OR 股价) (surge OR plunge OR jump OR fall OR rally OR 大涨 OR 暴跌 OR 涨停 OR 跌停)", "stocks", "US"),
    google_news_feed("中国科技股报道", "(英伟达 OR 台积电 OR 英特尔 OR 苹果 OR 微软 OR 谷歌 OR 亚马逊 OR Meta OR 特斯拉 OR 阿里巴巴 OR 腾讯) (股价 OR 股票 OR 大涨 OR 暴跌 OR 涨停 OR 跌停)", "stocks", "CN"),
    Feed("Nature", "https://www.nature.com/nature.rss", "science"),
    Feed("Science", "https://www.science.org/rss/news_current.xml", "science"),
    Feed("ScienceDaily", "https://www.sciencedaily.com/rss/all.xml", "science"),
    Feed("Phys.org", "https://phys.org/rss-feed/", "science"),
    Feed("arXiv 预印本", "https://export.arxiv.org/api/query?search_query=cat:cs.AI+OR+cat:cs.CL+OR+cat:cs.LG+OR+cat:quant-ph&sortBy=submittedDate&sortOrder=descending&max_results=30", "science", preprint=True),
]

WATCHLIST = {
    "NVDA": "英伟达", "AMD": "AMD", "INTC": "英特尔", "AVGO": "博通",
    "TSM": "台积电 ADR", "ASML": "阿斯麦 ADR", "QCOM": "高通", "ARM": "Arm",
    "MSFT": "微软", "GOOGL": "谷歌", "AMZN": "亚马逊", "META": "Meta",
    "AAPL": "苹果", "TSLA": "特斯拉", "BABA": "阿里巴巴 ADR", "TCEHY": "腾讯 ADR",
}


class TextExtractor(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def clean_text(value: str, limit: int = 220) -> str:
    parser = TextExtractor()
    parser.feed(value or "")
    text = re.sub(r"\s+", " ", html.unescape(" ".join(parser.parts))).strip()
    if len(text) > limit:
        return text[: limit - 1].rstrip() + "…"
    return text


def markdown_text(value: str) -> str:
    return re.sub(r"([\\`*_[\]<>])", r"\\\1", value)


def clean_link(value: str) -> str:
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            return ""
        query = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith("utm_") and k.lower() not in {"ref", "source", "fbclid", "gclid"}]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))
    except ValueError:
        return ""


def markdown_link(value: str) -> str:
    return value.replace("\\", "%5C").replace("(", "%28").replace(")", "%29")


def normalize_title(value: str) -> str:
    value = re.sub(r"\s+-\s+[^-]+$", "", value)
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", value.casefold())


def parse_time(entry: feedparser.FeedParserDict) -> datetime | None:
    for field in ("published_parsed", "updated_parsed"):
        parsed = entry.get(field)
        if parsed:
            return datetime.fromtimestamp(calendar.timegm(parsed), UTC)
    return None


def make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(total=2, connect=2, read=2, status=2, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=frozenset({"GET"}), respect_retry_after_header=True)
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.mount("http://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    return session


def fetch_feed(feed: Feed, cutoff: datetime) -> tuple[list[Article], str | None]:
    try:
        with make_session() as session:
            response = session.get(feed.url, timeout=(10, 25))
            response.raise_for_status()
        parsed = feedparser.parse(response.content)
        if parsed.bozo and not parsed.entries:
            return [], f"{feed.name}: 无法解析订阅源"
        pattern = re.compile(KEYWORDS[feed.category], re.IGNORECASE)
        articles = []
        for entry in parsed.entries[:40]:
            title = clean_text(entry.get("title", ""), 300)
            link = clean_link(entry.get("link", ""))
            published = parse_time(entry)
            if not title or not link or published is None or not cutoff <= published <= datetime.now(UTC) + timedelta(minutes=10):
                continue
            text = f"{title} {clean_text(entry.get('summary', ''))}"
            if not pattern.search(text):
                continue
            articles.append(Article(feed.category, title, link, feed.name, published, clean_text(entry.get("summary", "")), feed.preprint))
        return articles, None
    except requests.RequestException as exc:
        return [], f"{feed.name}: {type(exc).__name__}"
    except Exception as exc:  # noqa: BLE001 - isolate failures from third-party feed parsers
        return [], f"{feed.name}: {type(exc).__name__}"


def numeric(value: object) -> float | None:
    try:
        return float(re.sub(r"[^0-9+\-.]", "", str(value)))
    except (TypeError, ValueError):
        return None


def parse_nasdaq_timestamp(value: str) -> datetime | None:
    try:
        stamp = re.sub(r"^(?:Closed at|As of)\s+", "", value.strip(), flags=re.IGNORECASE)
        stamp = re.sub(r"\s+(ET|EST|EDT)$", "", stamp)
        return datetime.strptime(stamp, "%b %d, %Y %I:%M %p").replace(tzinfo=ZoneInfo("America/New_York"))
    except ValueError:
        return None


def fetch_policy_api(cutoff: datetime) -> tuple[list[Article], str | None]:
    url = (
        "https://www.federalregister.gov/api/v1/documents.json?"
        + urlencode({
            "per_page": 30,
            "order": "newest",
            "conditions[term]": "artificial intelligence semiconductor quantum technology export controls",
            "conditions[publication_date][gte]": cutoff.date().isoformat(),
        })
    )
    try:
        with make_session() as session:
            response = session.get(url, timeout=(10, 25))
            response.raise_for_status()
            results = response.json().get("results", [])
        articles = []
        for item in results:
            title = clean_text(item.get("title", ""), 300)
            link = clean_link(item.get("html_url", ""))
            abstract = clean_text(item.get("abstract", ""))
            try:
                published = datetime.fromisoformat(item["publication_date"]).replace(tzinfo=UTC)
            except (KeyError, ValueError, TypeError):
                continue
            if title and link and cutoff <= published <= datetime.now(UTC) + timedelta(minutes=10):
                articles.append(Article("policy", title, link, "美国联邦公报", published, abstract))
        return articles, None
    except (requests.RequestException, ValueError, TypeError) as exc:
        return [], f"美国联邦公报: {type(exc).__name__}"


def fetch_quote(symbol: str) -> tuple[Quote | None, str | None]:
    url = f"https://api.nasdaq.com/api/quote/{symbol}/info?assetclass=stocks"
    try:
        with make_session() as session:
            session.headers["Accept"] = "application/json, text/plain, */*"
            response = session.get(url, timeout=(10, 25))
            response.raise_for_status()
            payload = response.json()
        data = payload.get("data") or {}
        regular = data.get("secondaryData") or {}
        price = numeric(regular.get("lastSalePrice"))
        change_pct = numeric(regular.get("percentageChange"))
        published = parse_nasdaq_timestamp(regular.get("lastTradeTimestamp", ""))
        if price is None or change_pct is None or published is None:
            return None, f"{symbol}: 行情字段不完整"
        if abs(change_pct) < 3:
            return None, None
        age = datetime.now(UTC) - published.astimezone(UTC)
        if not timedelta(0) <= age <= timedelta(days=4):
            return None, None
        direction = "上涨" if change_pct > 0 else "下跌"
        name = WATCHLIST[symbol]
        return Quote(
            "stocks",
            f"{name}（{symbol}）最近收盘{direction} {abs(change_pct):.2f}%",
            f"https://www.nasdaq.com/market-activity/stocks/{symbol}",
            "Nasdaq",
            published,
            f"收盘价 ${price:,.2f}，涨跌 {change_pct:+.2f}%",
        ), None
    except (requests.RequestException, ValueError, TypeError) as exc:
        return None, f"{symbol}: {type(exc).__name__}"


def score(article: Article | Quote, now: datetime) -> float:
    hours = max(0, (now - article.published).total_seconds() / 3600)
    result = 12 - min(hours, 26) / 4
    text = f"{article.title} {article.summary}"
    for term, weight in SCORE_TERMS[article.category]:
        if term.casefold() in text.casefold():
            result += weight
    if isinstance(article, Quote):
        result += 8
    elif article.preprint:
        result -= 4
    return result


def deduplicate(items: Iterable[Article | Quote]) -> list[Article | Quote]:
    selected: list[Article | Quote] = []
    titles: list[str] = []
    for item in sorted(items, key=lambda a: a.published, reverse=True):
        normalized = normalize_title(item.title)
        if not normalized or any(SequenceMatcher(None, normalized, previous).ratio() >= 0.91 for previous in titles):
            continue
        selected.append(item)
        titles.append(normalized)
    return selected


def select_items(items: list[Article | Quote], limit: int, now: datetime) -> list[Article | Quote]:
    ranked = sorted(deduplicate(items), key=lambda item: score(item, now), reverse=True)
    selected: list[Article | Quote] = []
    source_counts: dict[str, int] = {}
    for item in ranked:
        maximum = 1 if item.source == "arXiv 预印本" else 2
        if source_counts.get(item.source, 0) >= maximum:
            continue
        selected.append(item)
        source_counts[item.source] = source_counts.get(item.source, 0) + 1
        if len(selected) >= limit:
            break
    return selected


def cjk_count(value: str) -> int:
    return len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]", value or ""))


def latin_count(value: str) -> int:
    return len(re.findall(r"[A-Za-z]", value or ""))


def needs_translation(value: str) -> bool:
    value = (value or "").strip()
    return len(value) >= 8 and latin_count(value) >= 12 and cjk_count(value) <= 2


def clean_translation(value: object) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return "" if text.lower() in {"null", "none", "undefined"} else text


def parse_translation_json(content: str) -> list[str] | None:
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.IGNORECASE).strip()
    match = re.search(r"\[[\s\S]*\]", content)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict):
        for key in ("translations", "items", "results"):
            if isinstance(parsed.get(key), list):
                parsed = parsed[key]
                break
    if not isinstance(parsed, list):
        return None
    return [clean_translation(item) for item in parsed]


def llm_translate_batch(texts: list[str]) -> list[str] | None:
    api_key = os.getenv("TRANSLATION_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("TRANSLATION_MODEL", "").strip() or os.getenv("OPENAI_MODEL", "").strip()
    if not api_key or not model:
        return None
    api_base = (
        os.getenv("TRANSLATION_API_BASE", "").strip()
        or os.getenv("OPENAI_API_BASE", "").strip()
        or os.getenv("OPENAI_BASE_URL", "").strip()
        or "https://api.openai.com/v1"
    ).rstrip("/")
    url = api_base if api_base.endswith("/chat/completions") else f"{api_base}/chat/completions"
    system_prompt = (
        "你是严谨的科技新闻翻译器。把输入 JSON 数组中的每一项单独翻译成简体中文。"
        "必须保持数组长度和顺序完全一致；不要合并、解释或遗漏。"
        "保留公司名、产品名、模型名、缩写、股票代码、数字、单位和专有名词。"
        "输出只能是 JSON 数组，不要输出 Markdown。"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(texts, ensure_ascii=False)},
        ],
        "temperature": 0.1,
        "max_tokens": min(8000, max(500, len(texts) * 140)),
    }
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=TRANSLATION_TIMEOUT,
        )
        response.raise_for_status()
        content = (response.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return None
    translated = parse_translation_json(str(content))
    return translated if translated is not None and len(translated) == len(texts) else None


def google_translate_one(text: str) -> str:
    try:
        with make_session() as session:
            session.headers["Accept"] = "application/json, text/plain, */*"
            response = session.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "dt": "t", "sl": "auto", "tl": "zh-CN", "q": text},
                timeout=(8, 25),
            )
            response.raise_for_status()
            payload = response.json()
        if not payload or not isinstance(payload[0], list):
            return ""
        return clean_translation("".join(item[0] for item in payload[0] if isinstance(item, list) and item and item[0]))
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        return ""


def chunked(items: list[str], size: int):
    for index in range(0, len(items), size):
        yield items[index : index + size]


def translate_texts(texts: Iterable[str]) -> tuple[dict[str, str], dict[str, object]]:
    provider = os.getenv("TRANSLATION_PROVIDER", "auto").strip().lower()
    unique = list(dict.fromkeys(text for text in texts if needs_translation(text)))
    translated: dict[str, str] = {}
    if provider in {"off", "none", "false", "0"} or not unique:
        return translated, {"provider": "关闭", "total": len(unique), "translated": 0}

    methods: list[str] = []
    if provider in {"auto", "llm"}:
        for chunk in chunked(unique, TRANSLATION_BATCH_SIZE):
            batch = llm_translate_batch(chunk)
            if batch is None:
                break
            for original, value in zip(chunk, batch, strict=True):
                if value and cjk_count(value):
                    translated[original] = value
        if translated:
            methods.append("大模型翻译")

    if provider in {"auto", "google"}:
        before_fallback = len(translated)
        remaining = [text for text in unique if text not in translated]
        for chunk in chunked(remaining, TRANSLATION_BATCH_SIZE):
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = {executor.submit(google_translate_one, text): text for text in chunk}
                for future in as_completed(futures):
                    value = future.result()
                    if value and cjk_count(value):
                        translated[futures[future]] = value
        if len(translated) > before_fallback:
            methods.append("免费网页翻译")

    provider_name = "；".join(dict.fromkeys(methods)) or "翻译服务不可用"
    return translated, {
        "provider": provider_name,
        "total": len(unique),
        "translated": len(translated),
    }


def translation_status_line(status: dict[str, object]) -> str:
    total = int(status.get("total", 0))
    if not total:
        return ""
    translated = int(status.get("translated", 0))
    failed = total - translated
    provider = str(status.get("provider", "自动翻译"))
    if failed:
        return f"> 中文翻译：{provider}，成功 {translated}/{total} 条；失败 {failed} 条保留英文原文。"
    return f"> 中文翻译：{provider}，{translated}/{total} 条标题或摘要已译为简体中文。"


def localize_items(
    items: dict[str, list[Article | Quote]],
    translations: dict[str, str],
) -> dict[str, list[Article | Quote]]:
    localized: dict[str, list[Article | Quote]] = {}
    for category, category_items in items.items():
        localized[category] = [
            replace(item, title=translations.get(item.title, item.title), summary=translations.get(item.summary, item.summary))
            for item in category_items
        ]
    return localized


def build_message(items: dict[str, list[Article | Quote]], hours: int, healthy: int, total: int, now: datetime, translation_status: dict[str, object] | None = None) -> tuple[str, str]:
    start = now - timedelta(hours=hours)
    title = f"科技晨报 {now:%m-%d}｜{sum(len(v) for v in items.values())} 条精选"
    parts = [
        f"# {title}",
        f"统计窗口：{start.astimezone(BEIJING):%m-%d %H:%M} — {now.astimezone(BEIJING):%m-%d %H:%M}（北京时间）",
        "> 标题与摘要由信源自动翻译为简体中文；点击链接可查看原文。股价异动按最近收盘涨跌幅绝对值 ≥3% 筛选。",
    ]
    status_line = translation_status_line(translation_status or {})
    if status_line:
        parts.append(status_line)
    for category, label in CATEGORIES.items():
        parts.append(f"## {label}")
        entries = items[category]
        if not entries:
            parts.append("近窗口内暂无符合筛选条件的条目。")
        for index, item in enumerate(entries, 1):
            timestamp = item.published.astimezone(BEIJING).strftime("%m-%d %H:%M")
            tag = "（预印本，未经同行评审）" if getattr(item, "preprint", False) else ""
            parts.append(f"{index}. [{markdown_text(item.title)}]({markdown_link(item.link)}){tag}\n   > {markdown_text(item.source)} · {timestamp}\n   > {markdown_text(item.summary) if item.summary else '点击标题查看原文'}")
    if healthy < total:
        parts.append(f"---\n信源状态：{healthy}/{total} 路抓取成功；失败信源已自动跳过。")
    return title, "\n\n".join(parts)


def serverchan_url(sendkey: str) -> str:
    if sendkey.startswith("sctp"):
        match = re.fullmatch(r"sctp(\d+)t.+", sendkey)
        if not match:
            raise ValueError("Server酱³ SendKey 格式不正确")
        return f"https://{match.group(1)}.push.ft07.com/send/{sendkey}.send"
    return f"https://sctapi.ftqq.com/{sendkey}.send"


def send_message(sendkey: str, title: str, message: str) -> dict:
    if not sendkey:
        raise ValueError("缺少 SERVERCHAN_SENDKEY")
    with requests.Session() as session:
        response = session.post(serverchan_url(sendkey), data={"title": title[:32], "desp": message}, timeout=(10, 40))
        response.raise_for_status()
        result = response.json()
    if result.get("code") != 0:
        raise RuntimeError(f"Server酱推送失败：{result.get('message', '未知错误')}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取五类科技新闻并通过 Server酱推送")
    parser.add_argument("--hours", type=int, default=int(os.getenv("LOOKBACK_HOURS", "26")))
    parser.add_argument("--limit", type=int, default=int(os.getenv("ITEMS_PER_CATEGORY", "5")))
    parser.add_argument("--output", type=Path, default=Path(os.getenv("REPORT_PATH", "technews-report.md")))
    parser.add_argument("--dry-run", action="store_true", help="只生成本地报告，不调用推送接口")
    args = parser.parse_args()
    if not 1 <= args.hours <= 168 or not 1 <= args.limit <= 10:
        parser.error("--hours 必须在 1–168 之间，--limit 必须在 1–10 之间")

    now = datetime.now(UTC)
    cutoff = now - timedelta(hours=args.hours)
    articles: list[Article | Quote] = []
    failures: list[str] = []
    healthy = 0
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(fetch_feed, feed, cutoff): feed for feed in FEEDS}
        futures[executor.submit(fetch_policy_api, cutoff)] = None
        for future in as_completed(futures):
            result, error = future.result()
            articles.extend(result)
            if error:
                failures.append(error)
            else:
                healthy += 1

    quotes: list[Quote] = []
    quote_failures = 0
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = {executor.submit(fetch_quote, symbol): symbol for symbol in WATCHLIST}
        for future in as_completed(futures):
            quote, error = future.result()
            if quote:
                quotes.append(quote)
            if error:
                quote_failures += 1

    articles.extend(quotes)
    policy_pattern = re.compile(KEYWORDS["policy"], re.IGNORECASE)
    cross_tagged = []
    for article in articles:
        if article.category != "policy" and policy_pattern.search(f"{article.title} {article.summary}"):
            cross_tagged.append(replace(article, category="policy"))
    articles.extend(cross_tagged)
    if healthy == 0:
        print("所有新闻信源均抓取失败；停止生成空报告。", file=sys.stderr)
        for failure in failures:
            print(failure, file=sys.stderr)
        return 1

    selected = {category: select_items([item for item in articles if item.category == category], args.limit, now) for category in CATEGORIES}
    translation_inputs: list[str] = []
    for category_items in selected.values():
        for item in category_items:
            translation_inputs.extend((item.title, item.summary))
    translations, translation_status = translate_texts(translation_inputs)
    selected = localize_items(selected, translations)
    title, message = build_message(selected, args.hours, healthy, len(FEEDS) + 1, now, translation_status)
    message = message[:MAX_MESSAGE_CHARS]
    if len(message.encode("utf-8")) > MAX_MESSAGE_BYTES:
        message = message.encode("utf-8")[:MAX_MESSAGE_BYTES].decode("utf-8", errors="ignore")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(message, encoding="utf-8")

    print(f"新闻信源 {healthy}/{len(FEEDS) + 1} 成功；行情 {len(WATCHLIST) - quote_failures}/{len(WATCHLIST)} 成功")
    for failure in failures:
        print(f"信源警告：{failure}")
    if quote_failures:
        print(f"行情警告：{quote_failures} 只股票抓取失败")
    print(f"中文翻译：{translation_status.get('provider', '未知')}，成功 {translation_status.get('translated', 0)}/{translation_status.get('total', 0)} 条")
    for category, label in CATEGORIES.items():
        print(f"{label}：{len(selected[category])} 条")

    if args.dry_run:
        print(f"预览模式，未发送 Server酱。报告：{args.output.resolve()}")
        return 0
    try:
        result = send_message(os.getenv("SERVERCHAN_SENDKEY", ""), title, message)
    except (ValueError, RuntimeError, requests.RequestException) as exc:
        print(f"推送失败：{exc}", file=sys.stderr)
        return 1
    print(f"Server酱推送成功：code={result.get('code')}，pushid={result.get('data', {}).get('pushid', 'N/A')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
