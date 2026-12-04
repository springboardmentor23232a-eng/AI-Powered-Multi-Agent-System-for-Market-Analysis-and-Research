import html
import logging
import math
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import joblib
import requests
import yfinance as yf

from app.routers.stocks import provider_symbol

logger = logging.getLogger(__name__)

SENTIMENT_CLASSES = ("positive", "negative", "neutral", "mixed")

EVENT_CATEGORIES = (
    "Official Disclosures",
    "Earnings Announcements",
    "Acquisitions and Mergers",
    "Regulatory Developments",
    "Management and Leadership Changes",
    "Product and Business Developments",
    "Analyst Opinions and Price Targets",
    "Stock-Price Movement and Market Commentary",
    "General Corporate News",
)

LEADERSHIP_KEYWORDS = (
    "chief financial officer",
    "finance chief",
    "chief executive",
    "incoming cfo",
    "appoints ",
    "appointment of",
    "steps down",
    "resigned",
    "resignation",
    "board of directors",
    "item 5.02",
)

PRICE_MOVEMENT_COMMENTARY_KEYWORDS = (
    "since last earnings",
    "since earnings",
    "months straight",
    "time to take profits",
    "slips monday",
    "slips tuesday",
    "slips wednesday",
    "slips thursday",
    "slips friday",
    "slides monday",
    "slides tuesday",
    "slides wednesday",
    "slides thursday",
    "slides friday",
    "rises monday",
    "rises tuesday",
    "rises wednesday",
    "rises thursday",
    "rises friday",
    "climbs monday",
    "climbs tuesday",
    "falls monday",
    "falls tuesday",
    "outperforms competitors",
    "underperforms competitors",
    "technical momentum",
    "intraday low",
    "day's high",
    "just dropped",
    "stock sinks",
    "why is ",
    "just went up",
)

PROCEDURAL_FILING_KEYWORDS = (
    "esop",
    "esos",
    "esps",
    "allotment of shares",
    "allotment of equity",
    "allotment under",
    "trading window",
    "closure of trading window",
    "newspaper publication",
    "copy of newspaper",
    "postal ballot",
    "e-voting",
    "intimation of board meeting",
    "board meeting notice",
    "notice of annual general meeting",
    "notice of agm",
    "audio recording",
    "transcript of earnings call",
    "investor meet",
    "institutional investor meet",
    "con. call",
    "schedule of analyst",
    "loss of share certificate",
    "issue of duplicate share",
)

AWARD_RECOGNITION_KEYWORDS = (
    "gartner",
    "forrester",
    "idc marketscape",
    "everest group",
    "hfs research",
    "magic quadrant",
    "award",
    "awards",
    "recognized as",
    "recognised as",
    "named a leader",
    "named leader",
    "ranks ",
    "positioned as a leader",
    "top employer",
    "accolade",
    "certification",
)

PARTNERSHIP_PRODUCT_KEYWORDS = (
    "partnership",
    "partners with",
    "partnered with",
    "renews partnership",
    "official ai and technology partner",
    "strategic collaboration",
    "collaborates with",
    "launches ",
    "launched ",
    "unveils ",
    "deployment of",
    "deploys ",
    "rolls out",
    "selected by ",
    "awarded contract",
    "deal win",
)

OUTLOOK_OPINION_KEYWORDS = (
    "can it continue",
    "should you buy",
    "should investors",
    "stock outlook",
    "outlook for the week",
    "price target",
    "analyst predictions",
    "analyst review",
    "is it a buy",
    "stock forecast",
    "stock prediction",
    "stock still looks",
    "overvalued",
    "undervalued",
    "downgraded to ",
    "upgraded to ",
    "hold on ",
    "reiterates ",
    "facing an ai",
    "fallen far enough",
    "justify its earnings",
    "time to sell",
    "only safety stock",
)

EARNINGS_KEYWORDS = (
    "earnings report",
    "quarterly results",
    "financial results",
    "audited results",
    "unaudited results",
    "q1 results",
    "q2 results",
    "q3 results",
    "q4 results",
    "q1 earnings",
    "q2 earnings",
    "q3 earnings",
    "q4 earnings",
    "eps beat",
    "eps miss",
    "earnings beat",
    "earnings miss",
    "quarterly profit",
    "net profit rose",
    "net profit fell",
    "quarterly revenue",
    "10-q",
    "10-k",
    "full-year results",
)

MA_KEYWORDS = (
    "acquir",
    "acquisition",
    "in talks to acquire",
    "talks to acquire",
    "in talks to buy",
    "talks to buy",
    "early talks",
    "preliminary talks",
    "sell part of",
    "merger",
    "merge with",
    "buyout",
    "takeover",
    "majority stake",
    "stake acquisition",
    "divest",
    "spin-off",
    "spinoff",
    "joint venture agreement",
)

REGULATORY_KEYWORDS = (
    "sec investigation",
    "sec charges",
    "sec enforcement",
    "sebi ",
    "rbi order",
    "fda approval",
    "fda warning",
    "ftc ",
    "doj ",
    "antitrust",
    "regulatory probe",
    "regulator",
    "regulatory approval",
    "compliance penalty",
    "lawsuit",
    "countersuit",
    "litigation",
    "trade secret",
    "infringement",
    "injunction",
    "class action",
    "sued ",
    "fined ",
    "penalty",
    "subpoena",
    "court ruling",
    "settlement",
    "tariff",
    "sanction",
)

SPECULATIVE_PHRASES = (
    "rumor",
    "rumour",
    "unconfirmed",
    "reportedly",
    "sources say",
    "people familiar with",
    "according to people",
    "early talks",
    "in talks",
    "in discussions",
    "may consider",
    "could explore",
    "might seek",
    "may move",
    "speculation",
    "allegedly",
    "unverified",
)

POSITIVE_FACT_VERBS = {
    "beat", "beats", "beating", "exceeded", "surpassed", "approved", "approves",
    "completed", "closed", "rose", "increased", "grew", "raised", "profit",
}
NEGATIVE_FACT_VERBS = {
    "miss", "misses", "missed", "shortfall", "rejected", "blocked", "cancelled",
    "canceled", "terminated", "fell", "declined", "dropped", "cut", "loss",
}

LEGAL_SUFFIXES = {
    "inc", "incorporated", "corp", "corporation", "ltd", "limited", "plc", "co",
    "company", "group", "holdings", "technologies", "technology", "systems",
    "solutions", "services", "industries", "enterprises", "private", "public",
}

KNOWN_MARKET_PEERS = {
    "amdocs", "dox", "servicenow", "cognizant", "ctsh", "accenture", "acn",
    "wipro", "wit", "hcltech", "hcl", "tech mahindra", "techm",
    "capgemini", "ltimindtree", "persistent", "coforge", "oracle", "orcl",
    "salesforce", "crm", "sap", "ibm", "microsoft", "msft", "google", "googl",
    "alphabet", "amazon", "amzn", "meta", "nvidia", "nvda", "apple", "aapl",
    "tesla", "tsla", "boeing", "ba", "netflix", "nflx", "amd", "intel", "intc",
    "ntt data", "tcs", "tata consultancy services", "infosys", "infy",
    "hdfc bank", "icici bank", "reliance", "bharti airtel", "pepsi", "pepsico",
    "pep", "keurig", "monster beverage", "berkshire hathaway", "costco", "hershey",
    "walmart", "broadcom", "sbi", "vedanta", "adani",
}

LEADING_ARTICLES = {"the", "a", "an"}

STATIC_DIRECTORY_PATTERNS = (
    r"\boption\s+chain\b",
    r"\bstock\s+price,\s*news,\s*quote\s*(?:&|and)\s*history\b",
    r"\bshare\s+price,\s*fundamentals?\s*(?:&|and)\s*ratios\b",
    r"\bstock\s+price\s*(?:&|and)\s*chart\s*$",
    r"\bshare\s+price\s*-\s*live\b",
    r"\-\s*stock\s+analysis\s*$",
    r"\badr\s+key\s+financial\s+ratios\b",
    r"\bthrift\s+store\b",
    r"\brecipes?\b",
    r"\bto\s+make\s+candles\b",
    r"\baround\s+for\s+making\b",
)

MULTI_STOCK_LISTICLE_PATTERNS = (
    r"\bstock\s+picks?\b",
    r"\bstocks?\s+to\s+(?:buy|watch|sell|avoid)\b",
    r"\bamong\s+\d+\s+recommendations?\b",
    r"\btop\s+(?:gainers|losers)\b",
    r"\bbiggest\s+stock\s+bets?\b",
    r"\bfamous\s+buys?\b",
    r"\bshares\s+(?:jump|surge|fall|drop)\s+up\s+to\s+\d+%\b",
    r"\bbuy,\s*sell\s*(?:or|/)\s*hold\s*:",
)

SYNDICATED_MARKET_REPORT_PATTERNS = (
    r"\bmarket\s+(?:20\d{2}|forecast|size|share|trends)\b",
    r"\bsize,\s*share,?\s*trends\b",
    r"\bmarket\s+20\d{2}\s*[-–]\s*20\d{2}\b",
    r"\bcapitalize\s+on\s+ai\b",
)

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
    "by", "from", "as", "is", "are", "was", "were", "be", "been", "being", "has", "have",
    "had", "will", "would", "could", "should", "its", "it", "this", "that", "after",
    "amid", "over", "into", "new", "says", "said", "stock", "shares", "inc", "corp", "ltd",
    "limited", "market", "news", "today", "report", "reports", "update", "quarter", "company",
    "share", "price", "early", "stage", "part", "may", "up", "across", "newspaper", "eyes",
    "involving", "around", "near", "about",
}

EVENT_SYNONYM_MAP = {
    "acquire": "deal",
    "acquiring": "deal",
    "acquisition": "deal",
    "sell": "deal",
    "selling": "deal",
    "buy": "deal",
    "buyout": "deal",
    "division": "unit",
    "business": "unit",
    "segment": "unit",
    "workers": "employees",
    "staff": "employees",
    "indian": "india",
    "technology": "tech",
    "discussions": "talks",
    "positioned": "rank",
    "named": "rank",
    "ranks": "rank",
    "leader": "rank",
    "agentic": "agentic",
    "appoints": "appoint",
    "names": "appoint",
    "chief": "exec",
    "executive": "exec",
    "officer": "exec",
    "financial": "finance",
    "pepsico": "pepsi",
    "drinks": "beverage",
    "supplier": "provider",
    "cinema": "theater",
    "replaces": "replace",
}


@dataclass
class _CacheEntry:
    expires_at: float
    value: Any


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    unescaped = html.unescape(str(raw))
    cleaned = re.sub(r"<[^>]+>", " ", unescaped)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _clean_source_name(raw_source: str | None) -> str:
    txt = str(raw_source or "Unknown Source").strip()
    if re.match(r"^https?://", txt, flags=re.IGNORECASE):
        try:
            host = urllib.parse.urlparse(txt).netloc.lower()
            if host.startswith("www."):
                host = host[4:]
            return host or txt
        except Exception:
            return txt
    return txt


def _normalize_url(url: str | None) -> str:
    if not url:
        return ""
    raw = str(url).strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlparse(raw)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return ""
        query_pairs = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
            if not k.lower().startswith("utm_")
            and k.lower() not in {"guccounter", "guce_referrer", "guce_referrer_sig", "oc", "ved", "usg"}
        ]
        normalized = urllib.parse.urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            "",
            urllib.parse.urlencode(query_pairs),
            "",
        ))
        return normalized
    except Exception:
        return ""


def _title_tokens(text: str, extra_ignore: set[str] | None = None, canonicalize: bool = False) -> set[str]:
    words = re.findall(r"[a-z0-9]{2,}", (text or "").lower())
    ignore = STOPWORDS | (extra_ignore or set())
    tokens: set[str] = set()
    for w in words:
        if w in ignore:
            continue
        mapped = EVENT_SYNONYM_MAP.get(w, w) if canonicalize else w
        if mapped not in ignore:
            tokens.add(mapped)
    return tokens


def _normalize_title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def _parse_datetime(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, (int, float)):
        try:
            ts = float(raw)
            if ts > 1e12:
                ts /= 1000.0
            if ts <= 0:
                return None
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        dt = parsedate_to_datetime(text)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        pass
    for candidate in (text, text.replace("Z", "+00:00")):
        try:
            dt = datetime.fromisoformat(candidate)
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d-%b-%Y %H:%M:%S", "%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(text[:20].strip(), fmt).replace(tzinfo=timezone.utc)
        except Exception:
            continue
    return None


def _iso_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat()


def _display_date(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _extract_financial_figures(text: str) -> list[str]:
    if not text:
        return []
    matches = re.findall(
        r"(?:\$|USD\s?|₹|INR\s?|EUR\s?|€)\s?\d+(?:[.,]\d+)?\s?(?:billion|million|crore|lakh|mn|bn|B|M|%)?|\b\d+(?:\.\d+)?%|\b\d{1,3}(?:,\d{3})+\b",
        text,
        flags=re.IGNORECASE,
    )
    cleaned: list[str] = []
    for m in matches:
        val = m.strip()
        if val and val not in cleaned and not re.match(r"^20\d{2}$", val):
            cleaned.append(val)
    return cleaned[:5]


class NewsSentimentService:
    """Module 5 News & Sentiment Analysis Agent backed by pre-trained Financial PhraseBank pipeline."""

    def __init__(self, model_path: str | None = None):
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        self.model_path = model_path or os.path.join(base_dir, "ml_models", "news_sentiment_model.pkl")
        self.model = None
        self.model_name = "SGDClassifier"
        self.model_dataset = "Financial PhraseBank 50Agree"
        self.model_classes: list[str] = ["negative", "neutral", "positive"]
        self.model_loaded = False
        self.model_error: str | None = None
        self._cache: dict[str, _CacheEntry] = {}
        self._cache_ttl = 600
        self._http_headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "application/rss+xml, application/xml, text/xml, application/json;q=0.9, */*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        self._load_model()

    def _load_model(self) -> None:
        try:
            if not os.path.exists(self.model_path):
                self.model_error = f"Sentiment model file not found at {self.model_path}"
                logger.error(self.model_error)
                return
            bundle = joblib.load(self.model_path)
            if isinstance(bundle, dict):
                pipeline = bundle.get("model")
                self.model_name = str(bundle.get("model_name") or "SGDClassifier")
                self.model_dataset = str(bundle.get("dataset") or "Financial PhraseBank 50Agree")
                classes = bundle.get("classes")
                if classes is not None:
                    self.model_classes = [str(c).lower() for c in list(classes)]
            else:
                pipeline = bundle
            if pipeline is None or not hasattr(pipeline, "predict"):
                self.model_error = "Loaded sentiment artifact does not expose a valid .predict pipeline."
                logger.error(self.model_error)
                return
            self.model = pipeline
            self.model_loaded = True
            self.model_error = None
        except Exception as exc:
            self.model_loaded = False
            self.model_error = f"Failed to load sentiment model: {exc}"
            logger.exception("Failed to load sentiment model from %s", self.model_path)

    def predict_sentiment(
        self,
        text: str,
        evidence_level: str = "snippet",
        headline: str = "",
    ) -> dict[str, Any]:
        """Classify financial text using Financial PhraseBank baseline + transparent evidence calibration."""
        if not self.model_loaded or self.model is None:
            raise RuntimeError(self.model_error or "Sentiment model is not loaded.")

        cleaned = _strip_html(text)
        if not cleaned:
            return {
                "sentiment": "neutral",
                "base_model_sentiment": "neutral",
                "confidence": None,
                "signal_strength": "Unavailable (Empty Input)",
                "probabilities": {"positive": 0.0, "negative": 0.0, "neutral": 1.0},
                "sentiment_evidence": "Empty input text provided; defaulted to neutral.",
                "is_empty_input": True,
                "warning": "Empty text provided; defaulted to neutral without model distortion.",
            }

        raw_pred = str(self.model.predict([cleaned])[0]).strip().lower()
        if raw_pred not in {"positive", "negative", "neutral"}:
            raw_pred = "neutral"

        probs_map = {"positive": 0.0, "negative": 0.0, "neutral": 0.0}
        raw_margin: float | None = None
        if hasattr(self.model, "predict_proba"):
            try:
                proba = self.model.predict_proba([cleaned])[0]
                classes = [str(c).lower() for c in getattr(self.model, "classes_", self.model_classes)]
                for cls_name, p_val in zip(classes, proba):
                    if cls_name in probs_map:
                        probs_map[cls_name] = round(float(p_val), 4)
                raw_margin = round(float(max(proba)), 4)
            except Exception:
                probs_map[raw_pred] = 1.0
        elif hasattr(self.model, "decision_function"):
            try:
                scores = self.model.decision_function([cleaned])[0]
                exp_scores = [math.exp(float(s)) for s in scores]
                total = sum(exp_scores) or 1.0
                classes = [str(c).lower() for c in getattr(self.model, "classes_", self.model_classes)]
                for cls_name, e_val in zip(classes, exp_scores):
                    if cls_name in probs_map:
                        probs_map[cls_name] = round(e_val / total, 4)
                raw_margin = round(float(probs_map.get(raw_pred, 0.5)), 4)
            except Exception:
                probs_map[raw_pred] = 1.0
        else:
            probs_map[raw_pred] = 1.0

        low = cleaned.lower()
        head_str = (headline or cleaned).strip()
        head_low = head_str.lower()

        pos_drivers = (
            "beats estimates", "beat expectations", "record profit", "record revenue",
            "revenue grew", "margin expansion", "surged", "rallies", "awarded contract",
            "lands ", "deal win", "strong operating profit",
        )
        neg_drivers = (
            "threatens margins", "threaten margins", "margin crunch", "memory crunch", "service outage",
            "countersuit", "trade secret", "lawsuit", "antitrust probe", "payment chaos",
            "regulatory probe", "penalty", "downgraded to", "missed estimates", "profit fell",
            "profit decreased", "declined by",
        )
        has_pos_sig = any(k in low for k in pos_drivers) or bool(
            re.search(r"\bbeats?\s+(?:q[1-4]\s+)?(?:revenue|earnings|eps|profit|sales)?\s*(?:estimates|expectations)\b", low)
        )
        has_neg_sig = any(k in low for k in neg_drivers) or bool(
            re.search(r"\b(?:threatens?|squeezes?|pressures?|hurts?)\s+margins\b", low)
        )

        is_question_head = head_str.endswith("?") or bool(
            re.match(r"^(?:does|can|is|should|why|time to)\b", head_low)
        )

        calibrated = raw_pred
        evidence_note = f"Financial PhraseBank baseline ({raw_pred}, model share {raw_margin or 0:.2f})."

        if has_pos_sig and has_neg_sig:
            calibrated = "mixed"
            evidence_note = "Contains both positive performance drivers and material offsetting risks/headwinds."
        elif has_neg_sig and not has_pos_sig:
            calibrated = "negative"
            evidence_note = "Identifies explicit legal, regulatory, operational outage, or profit-decline risk."
        elif "overvalued" in low and not head_str.endswith("?"):
            calibrated = "negative"
            evidence_note = "Valuation caution warning indicating perceived overvaluation risk."
        elif is_question_head and evidence_level in {"headline_only", "snippet"}:
            # Avoid turning rhetorical stock questions ("Does a Strong Dollar Hurt...?", "Time to Take Profits?") into false positive calls
            calibrated = "neutral"
            evidence_note = "Interrogative/rhetorical framing without confirmed factual outcome in available text."
        elif "overvalued" in low and raw_pred == "positive":
            calibrated = "neutral"
            evidence_note = "Cautionary valuation commentary without confirmed positive corporate performance."

        calibrated_conf = raw_margin
        if evidence_level == "headline_only" and isinstance(calibrated_conf, (int, float)):
            calibrated_conf = round(min(float(calibrated_conf), 0.72), 4)

        strength = "Moderate"
        if evidence_level == "headline_only":
            strength = "Limited (Headline-Only)"
        elif calibrated_conf is not None:
            if calibrated_conf >= 0.72 and calibrated == raw_pred:
                strength = "Strong"
            elif calibrated == "mixed" or calibrated_conf <= 0.48:
                strength = "Mixed / Moderate"

        return {
            "sentiment": calibrated,
            "base_model_sentiment": raw_pred,
            "confidence": calibrated_conf,
            "signal_strength": strength,
            "probabilities": probs_map,
            "sentiment_evidence": evidence_note,
            "is_empty_input": False,
        }

    @staticmethod
    def _build_company_aliases(identity: dict[str, Any]) -> dict[str, Any]:
        ticker = re.sub(r"\.(NS|BO)$", "", str(identity.get("ticker") or "").strip().upper())
        raw_name = str(identity.get("company_name") or ticker).strip()

        # Preserve hyphenated tokens (e.g., "Coca-Cola") as intact brand units before word extraction
        raw_clean = re.sub(r"^(?:the|a|an)\s+", "", raw_name.strip(), flags=re.IGNORECASE)
        tokens_preserved = [
            tok.lower()
            for tok in re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", raw_clean)
            if tok.lower() not in LEGAL_SUFFIXES and tok.lower() not in LEADING_ARTICLES and len(tok) >= 2
        ]
        # Full preserved phrase before stripping trailing legal suffixes on sub-variants
        raw_no_suffix = re.sub(
            r"\b(?:inc\.?|incorporated|corp\.?|corporation|ltd\.?|limited|plc|co\.?|company|holdings?)\b",
            "",
            raw_clean,
            flags=re.IGNORECASE,
        )
        raw_no_suffix = re.sub(r"[,.\s]+$", "", re.sub(r"\s+", " ", raw_no_suffix)).strip().lower()

        core_words = [
            w
            for w in re.findall(r"[a-z0-9]+", raw_no_suffix)
            if w not in LEGAL_SUFFIXES and w not in LEADING_ARTICLES and len(w) >= 2
        ]
        short_name = " ".join(tokens_preserved) if tokens_preserved else (raw_no_suffix or raw_name.lower())

        brand_phrases: list[str] = []
        for candidate in (raw_no_suffix, short_name, " ".join(core_words)):
            c = candidate.strip()
            if c and len(c) >= 4 and c not in brand_phrases:
                brand_phrases.append(c)

        # Single distinctive brand stem when company has 1 primary brand unit (including hyphenated like "coca-cola")
        single_brand_stem = tokens_preserved[0] if len(tokens_preserved) == 1 else ""
        # Group stem only applies when company has >=2 non-hyphenated core brand words (e.g., "Tata Consultancy Services")
        group_stem = tokens_preserved[0] if (len(tokens_preserved) >= 2 and "-" not in tokens_preserved[0] and tokens_preserved[0] not in LEADING_ARTICLES) else ""

        return {
            "ticker": ticker.lower(),
            "ticker_upper": ticker,
            "short_name": short_name,
            "brand_phrases": brand_phrases,
            "single_brand_stem": single_brand_stem,
            "group_stem": group_stem,
            "core_words": set(core_words) | set(tokens_preserved),
        }

    def classify_company_relevance(
        self,
        item: dict[str, Any],
        identity: dict[str, Any],
        aliases: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Classify retrieved item into company_specific, parent_group, peer_competitor, industry_market, or irrelevant."""
        if item.get("item_type") == "official_announcement":
            return {"relevance": "company_specific", "reason": "Official company exchange or regulatory disclosure."}

        aliases = aliases or self._build_company_aliases(identity)
        headline = str(item.get("headline") or "")
        desc = str(item.get("description") or "")
        full_text = f"{headline} {desc}"
        h_low = f" {headline.lower()} "
        d_low = f" {desc.lower()} "
        full_low = f"{h_low} {d_low}"

        tk_low = aliases["ticker"]
        tk_up = aliases["ticker_upper"]
        short_name = aliases["short_name"]
        brand_phrases = aliases.get("brand_phrases") or ([short_name] if short_name else [])
        single_stem = aliases["single_brand_stem"]
        group_stem = aliases["group_stem"]

        # 1. Catch colliding acronym expansion: e.g., "TransConnect Services (TCS)" where expanded words != target company name!
        acronym_exp_matches = re.findall(
            rf"([A-Za-z][A-Za-z&.\-]+(?:\s+[A-Za-z][A-Za-z&.\-]+){{0,4}})\s*\(\s*{re.escape(tk_up)}\s*\)",
            full_text,
        )
        for prefix in acronym_exp_matches:
            pref_words = set(re.findall(r"[a-z]+", prefix.lower())) - LEGAL_SUFFIXES - STOPWORDS - LEADING_ARTICLES
            # Ignore sentence verbs/fillers; inspect proper-noun capitalized prefix right before "(TICKER)"
            cap_words = [
                w.lower() for w in re.findall(r"\b[A-Z][A-Za-z&.\-]+\b", prefix)
                if w.lower() not in LEGAL_SUFFIXES and w.lower() not in STOPWORDS
            ]
            check_words = set(cap_words) if cap_words else pref_words
            if check_words and not (check_words & aliases["core_words"]):
                return {
                    "relevance": "irrelevant",
                    "reason": f"Acronym collision: '{prefix.strip()} ({tk_up})' refers to a different organization.",
                }

        # 2. Static quote / option-chain directory stub pages (not news/corporate disclosures)
        if any(re.search(pat, h_low, flags=re.IGNORECASE) for pat in STATIC_DIRECTORY_PATTERNS):
            return {
                "relevance": "irrelevant",
                "reason": "Quote or option-chain directory page without a substantive company news event.",
            }

        # 3. Syndicated market-research listicles ("Financial Process Management Market 2026...", "VAR Market 2026-2030...")
        if any(re.search(pat, h_low, flags=re.IGNORECASE) for pat in SYNDICATED_MARKET_REPORT_PATTERNS):
            return {
                "relevance": "industry_market",
                "reason": "Broad market-research forecast report rather than a company-specific announcement or story.",
            }

        # 4. Multi-stock recommendation listicles ("Diwali stock picks 2026...", "top gainers", "Warren Buffett's 5 Biggest Stock Bets")
        if any(re.search(pat, h_low, flags=re.IGNORECASE) for pat in MULTI_STOCK_LISTICLE_PATTERNS):
            return {
                "relevance": "industry_market",
                "reason": "Multi-stock roundup or investment listicle rather than single-company news.",
            }

        def _flex_phrase_regex(phrase: str) -> str:
            return re.sub(r"(?:\\ |\\-)+", lambda _: r"[\s\-]+", re.escape(phrase))

        def _find_target_pos(txt_low: str, txt_raw: str) -> int:
            best = -1
            for phrase in brand_phrases:
                if len(phrase) < 4:
                    continue
                m = re.search(rf"\b{_flex_phrase_regex(phrase)}\b", txt_low)
                if m:
                    best = m.start() if best == -1 else min(best, m.start())
            if single_stem and len(single_stem) >= 4:
                m = re.search(rf"\b{_flex_phrase_regex(single_stem)}\b", txt_low)
                if m:
                    best = m.start() if best == -1 else min(best, m.start())
            if tk_up:
                m = re.search(rf"(?:NSEI?:|BSE:|BOM:|NASDAQ:|NYSE:){re.escape(tk_up)}\b|\b{re.escape(tk_up)}\.(?:NS|BO)\b", txt_raw)
                if m:
                    best = m.start() if best == -1 else min(best, m.start())
            return best

        def _has_strong_target_mention(txt_raw: str, txt_low: str) -> bool:
            return _find_target_pos(txt_low, txt_raw) != -1

        strong_in_head = _has_strong_target_mention(headline, h_low)
        strong_in_desc = _has_strong_target_mention(desc, d_low)
        bare_tk_in_head = bool(tk_up and re.search(rf"(?:\(|\b){re.escape(tk_up)}(?:\)|\b)", headline))
        bare_tk_in_desc = bool(tk_up and re.search(rf"(?:\(|\b){re.escape(tk_up)}(?:\)|\b)", desc))

        # 5. Parent Group / Sister Subsidiary Filter (e.g., "Tata group shares...", "Reliance Power..." without direct target focus)
        sister_suffix_rx = (
            r"(?:group|sons|motors|steel|power|elxsi|chemicals|consumer|trusts|"
            r"infra|infrastructure|communications|naval|capital|entertainment|housing|digital|ventures)"
        )
        sister_stem = group_stem or single_stem
        full_company_clean = re.sub(
            r"\b(?:inc\.?|incorporated|corp\.?|corporation|ltd\.?|limited|plc|co\.?|company)\b",
            "",
            str(identity.get("company_name") or "").lower(),
        )
        full_company_clean = re.sub(r"\s+", " ", full_company_clean).strip()
        full_company_rx = _flex_phrase_regex(full_company_clean) if len(full_company_clean) >= 5 else ""
        has_exact_full_company = bool(full_company_rx and re.search(rf"\b{full_company_rx}\b", full_low))
        if sister_stem and not has_exact_full_company and not bare_tk_in_head:
            sister_m = re.search(rf"\b{re.escape(sister_stem)}\s+({sister_suffix_rx})\b", full_low)
            if sister_m and sister_m.group(1).lower() not in set(full_company_clean.split()):
                return {
                    "relevance": "parent_group",
                    "reason": f"Parent-group or sister-entity coverage ({sister_stem.title()} {sister_m.group(1).title()}) without direct target-company focus.",
                }

        # 6. Identify competing external tickers & peers in headline (excluding target's own tokens/phrases)
        other_tickers = [
            t for t in re.findall(r"\(([A-Z]{2,5}(?:\.[A-Z]{2})?)\)", headline)
            if t.replace(".NS", "").replace(".BO", "") != tk_up
        ]
        target_tokens_all = aliases["core_words"] | {tk_low, single_stem, short_name} | set(brand_phrases)
        other_peers_in_head: list[tuple[int, str]] = []
        for p in KNOWN_MARKET_PEERS:
            if p in target_tokens_all or any(p in bp for bp in brand_phrases):
                continue
            m = re.search(rf"\b{_flex_phrase_regex(p)}\b", headline.lower())
            if m:
                other_peers_in_head.append((m.start(), p))
        other_peers_in_head.sort(key=lambda x: x[0])

        if not (strong_in_head or bare_tk_in_head):
            if other_tickers or other_peers_in_head:
                if (strong_in_desc or bare_tk_in_desc) and any(w in full_low for w in ("nifty it", "it index", "it sector", "software sector", "peers", "portfolio", "stocks", "biggest stock")):
                    return {
                        "relevance": "industry_market",
                        "reason": "Sector index or multi-peer comparison mentioning target alongside competitors.",
                    }
                if strong_in_desc or bare_tk_in_desc:
                    return {
                        "relevance": "peer_competitor",
                        "reason": "Article focuses primarily on another company with incidental mention of target.",
                    }
                return {
                    "relevance": "irrelevant",
                    "reason": "Article concerns another company without target-company connection.",
                }

            if any(w in h_low for w in ("nifty it", "sensex", "nifty 50", "it index", "tech sector", "s&p 500")):
                return {
                    "relevance": "industry_market",
                    "reason": "Broad market index coverage.",
                }

            if not (strong_in_desc or bare_tk_in_desc):
                return {
                    "relevance": "irrelevant",
                    "reason": "No verified target-company reference found in headline or summary.",
                }

            # Present ONLY in description -> require primary company-specific action rather than incidental/roster mention
            peer_in_desc = sum(
                1 for p in KNOWN_MARKET_PEERS
                if p not in target_tokens_all and not any(p in bp for bp in brand_phrases)
                and re.search(rf"\b{_flex_phrase_regex(p)}\b", desc.lower())
            )
            if peer_in_desc >= 2:
                return {
                    "relevance": "industry_market",
                    "reason": "Multi-company peer or portfolio article mentioning target only inside body text.",
                }

            action_verbs = (
                "reported", "announced", "launched", "signed", "acquired", "agreed",
                "entered", "posted", "approved", "filed", "appointed", "declared",
                "completed", "submitted", "released", "settled", "partnered",
            )
            strong_subject_in_desc = any(
                re.search(
                    rf"\b{_flex_phrase_regex(bp)}\b(?:\s+\w+){{0,3}}\s+\b(?:{'|'.join(action_verbs)})\b",
                    desc.lower(),
                )
                for bp in ([p for p in brand_phrases if len(p) >= 4] + ([single_stem] if single_stem and len(single_stem) >= 4 else []))
            )
            if strong_in_desc and strong_subject_in_desc:
                return {
                    "relevance": "company_specific",
                    "reason": "Target company is explicitly identified in a direct corporate action inside the summary.",
                }
            if strong_in_desc and any(ctx in d_low for ctx in ("partner", "agreement", "acquir", "dividend", "filing", "earnings")) and peer_in_desc == 0:
                return {
                    "relevance": "company_specific",
                    "reason": "Target company is substantively involved in the reported event.",
                }
            return {
                "relevance": "irrelevant" if peer_in_desc == 0 else "industry_market",
                "reason": "Incidental mention in body text without an independently identifiable company development.",
            }

        # Target IS in headline! Exclude opinion-only "X vs Y: Which Stock Looks Stronger?" comparisons lacking a real event
        if other_peers_in_head and re.search(r"\bvs\.?\b", h_low):
            has_real_event_kw = any(
                ev_k in full_low
                for ev_k in ("acquir", "merger", "lawsuit", "ruling", "contract", "agreement", "replaces", "takes over", "q1", "q2", "q3", "q4", "earnings", "filing")
            )
            if not has_real_event_kw:
                return {
                    "relevance": "industry_market",
                    "reason": "Opinion-based peer comparison headline without a specific company corporate event.",
                }

        # Check broad index roundups & multi-peer headlines
        target_pos = _find_target_pos(headline.lower(), headline)
        if target_pos == -1 and tk_up:
            m_tk = re.search(rf"(?:\(|\b){re.escape(tk_up)}(?:\)|\b)", headline)
            target_pos = m_tk.start() if m_tk else 0

        has_broad_index = any(
            idx_kw in h_low
            for idx_kw in ("nifty it", "it index", "sensex", "nifty 50", "it sector", "tech sector", "nasdaq", "s&p 500", "dow jones", "it shares", "it stocks", "among top gainers", "among top losers")
        )
        if has_broad_index and (other_peers_in_head or ";" in headline or "," in headline):
            return {
                "relevance": "industry_market",
                "reason": "Broad sector, market index, or multi-company mover roundup.",
            }

        # Structural multi-company comma list detection (e.g. "...: Canara Bank, MTAR Technologies, Infosys, Varun Beverages")
        colon_tail = headline.split(":", 1)[1] if ":" in headline else ""
        comma_caps = [
            seg.strip() for seg in re.split(r",|\band\b", colon_tail)
            if re.match(r"^[A-Z][A-Za-z0-9&.&\s]{1,30}$", seg.strip())
        ]
        if len(comma_caps) >= 3:
            return {
                "relevance": "industry_market",
                "reason": "Multi-stock roundup naming 3+ companies in headline list.",
            }

        # Multi-peer roundup (2+ distinct competing companies in headline alongside target)
        if len(other_peers_in_head) >= 2 and not re.search(r"\bvs\.?\b", h_low):
            return {
                "relevance": "industry_market",
                "reason": "Multi-company peer or sector comparison article.",
            }

        # Competitor-led headline or third-party ecosystem list ("... Across Google and Microsoft", "TCS, Infosys stock ratings...")
        if other_peers_in_head:
            first_peer_pos, first_peer_name = other_peers_in_head[0]
            head_low = headline.lower()
            prefix_before_peer = head_low[max(0, first_peer_pos - 22):first_peer_pos]
            is_ecosystem_list = (
                first_peer_pos < target_pos
                and re.search(r"\b(?:across|like|including|among|such as)\s*$", prefix_before_peer)
                and " and " in head_low[first_peer_pos:target_pos]
            )
            if is_ecosystem_list:
                return {
                    "relevance": "industry_market",
                    "reason": f"Third-party article listing target alongside ecosystem peers ({first_peer_name.title()}).",
                }
            if first_peer_pos < target_pos and not re.search(r"\bvs\.?\b", head_low):
                between = headline[first_peer_pos:target_pos]
                if ":" in between or ";" in between or between.strip().endswith(",") or re.match(rf"^[^,;:]+,", between):
                    is_direct_pair_deal = any(k in head_low for k in ("partners with", "collaborat", "takes over from"))
                    if not is_direct_pair_deal:
                        return {
                            "relevance": "peer_competitor" if ":" in between else "industry_market",
                            "reason": f"Headline leads with competing entity '{first_peer_name.title()}' ahead of target company.",
                        }

        # Verify unambiguous company association when headline uses ONLY short bare ticker without full name
        if bare_tk_in_head and not strong_in_head:
            general_finance_terms = (
                "nse", "bse", "nyse", "nasdaq", "shares", "stock", "investors", "dividend",
                "earnings", "profit", "revenue", "q1", "q2", "q3", "q4", "fy", "acquir",
                "buyout", "merger", "partner", "contract", "ceo", "board", "filing", "analyst",
                "target price", "outlook", "everest group", "hfs", "gartner", "idc",
            )
            sector_toks = tuple(w for w in re.findall(r"[a-z]{4,}", str(identity.get("sector") or "").lower()))
            context_ok = (
                strong_in_desc
                or any(k in full_low for k in general_finance_terms + sector_toks)
                or any(re.search(rf"\b{re.escape(cw)}\b", full_low) for cw in aliases["core_words"] if len(cw) >= 4)
            )
            if not context_ok:
                return {
                    "relevance": "irrelevant",
                    "reason": f"Ambiguous acronym '{tk_up}' without verified {identity['company_name']} context.",
                }

        if other_tickers and headline.find(other_tickers[0]) < max(target_pos, 0):
            return {
                "relevance": "peer_competitor",
                "reason": f"Primary headline subject is another listed ticker ({other_tickers[0]}).",
            }

        return {
            "relevance": "company_specific",
            "reason": f"Directly covers {identity['company_name']} ({tk_up}).",
        }

    def resolve_company_identity(self, ticker: str, market: str = "US") -> dict[str, Any]:
        clean_ticker = ticker.strip().upper()
        prov_sym = provider_symbol(clean_ticker, market)
        is_indian = prov_sym.endswith(".NS") or prov_sym.endswith(".BO") or market.upper() in {"NSE", "BSE", "INDIA", "IN"}
        company_name = clean_ticker
        exchange = market.upper() if market else ("NSE" if prov_sym.endswith(".NS") else "US")
        sector = None

        try:
            tk = yf.Ticker(prov_sym)
            info = tk.info or {}
            company_name = info.get("longName") or info.get("shortName") or clean_ticker
            exchange = info.get("exchange") or exchange
            sector = info.get("sector")
        except Exception as exc:
            logger.debug("Company metadata lookup failed for %s: %s", prov_sym, exc)

        return {
            "ticker": clean_ticker,
            "provider_symbol": prov_sym,
            "company_name": str(company_name),
            "market": market.upper() if market else "US",
            "exchange": str(exchange),
            "sector": sector,
            "is_indian": is_indian,
        }

    def _fetch_yfinance_search_news(self, identity: dict[str, Any], retrieved_at: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        items: list[dict[str, Any]] = []
        clean_comp = re.sub(r"\b(Limited|Ltd\.?|Inc\.?|Corp\.?|PLC)\b", "", identity["company_name"], flags=re.I).strip()
        queries = [identity["provider_symbol"]]
        if clean_comp and clean_comp.upper() != identity["ticker"]:
            queries.append(clean_comp)

        seen_uuids: set[str] = set()
        last_err: str | None = None
        for q in queries:
            try:
                search = yf.Search(q, news_count=15)
                raw_news = getattr(search, "news", None) or []
                for entry in raw_news:
                    if not isinstance(entry, dict):
                        continue
                    uid = str(entry.get("uuid") or entry.get("link") or "")
                    if uid and uid in seen_uuids:
                        continue
                    if uid:
                        seen_uuids.add(uid)
                    dt = _parse_datetime(entry.get("providerPublishTime"))
                    items.append({
                        "headline": _strip_html(entry.get("title")),
                        "description": _strip_html(entry.get("summary") or entry.get("description") or ""),
                        "source_name": _clean_source_name(entry.get("publisher") or "Yahoo Finance"),
                        "source_url": _normalize_url(entry.get("link")),
                        "published_dt": dt,
                        "published_at": _iso_utc(dt),
                        "published_display": _display_date(dt) or "Publication Date Unavailable",
                        "retrieved_at": retrieved_at,
                        "item_type": "news",
                        "origin_feed": "Yahoo Finance Search",
                    })
            except Exception as exc:
                last_err = f"Request failed ({type(exc).__name__})"

        if items:
            diag = {"status": "success_with_results", "raw_retrieved_count": len(items), "message": f"Retrieved {len(items)} items"}
        elif last_err:
            diag = {"status": "failed", "raw_retrieved_count": 0, "message": last_err}
        else:
            diag = {"status": "success_zero_results", "raw_retrieved_count": 0, "message": "Queried successfully; 0 matching articles returned."}
        return items, diag

    def _fetch_yahoo_rss(self, identity: dict[str, Any], retrieved_at: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        url = (
            f"https://feeds.finance.yahoo.com/rss/2.0/headline"
            f"?s={urllib.parse.quote(identity['provider_symbol'])}&region=US&lang=en-US"
        )
        try:
            resp = requests.get(url, headers=self._http_headers, timeout=8)
            if resp.status_code != 200:
                return [], {"status": "failed", "raw_retrieved_count": 0, "message": f"HTTP {resp.status_code}"}
            root = ET.fromstring(resp.content)
            items: list[dict[str, Any]] = []
            for node in root.findall(".//item")[:20]:
                title = _strip_html(node.findtext("title"))
                desc = _strip_html(node.findtext("description"))
                link = _normalize_url(node.findtext("link"))
                dt = _parse_datetime(node.findtext("pubDate"))
                items.append({
                    "headline": title,
                    "description": desc,
                    "source_name": "Yahoo Finance RSS",
                    "source_url": link,
                    "published_dt": dt,
                    "published_at": _iso_utc(dt),
                    "published_display": _display_date(dt) or "Publication Date Unavailable",
                    "retrieved_at": retrieved_at,
                    "item_type": "news",
                    "origin_feed": "Yahoo Finance RSS",
                })
            status = "success_with_results" if items else "success_zero_results"
            msg = f"Retrieved {len(items)} items" if items else "Queried successfully; 0 items returned."
            return items, {"status": status, "raw_retrieved_count": len(items), "message": msg}
        except Exception as exc:
            return [], {"status": "failed", "raw_retrieved_count": 0, "message": f"Request failed ({type(exc).__name__})"}

    def _fetch_google_news_rss(self, identity: dict[str, Any], days_back: int, retrieved_at: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        short_comp = re.sub(
            r"\b(Inc\.?|Corp\.?|Corporation|Ltd\.?|Limited|PLC|Co\.?|Company)\b",
            "",
            identity["company_name"],
            flags=re.I,
        ).strip()
        short_comp = re.sub(r"^(?:the|a|an)\s+", "", re.sub(r"[,.\s]+$", "", short_comp), flags=re.I).strip()
        base_name = short_comp or identity["ticker"]
        clean_sym = re.sub(r"\.(NS|BO)$", "", identity["ticker"].upper())
        window_days = max(7, min(days_back, 90))
        if len(base_name) >= 5 and (len(base_name.split()) >= 2 or "-" in base_name):
            query = f'"{base_name}" when:{window_days}d'
        else:
            query = f'"{base_name}" ({clean_sym} OR stock OR earnings OR shares) when:{window_days}d'
        gl = "IN" if identity["is_indian"] else "US"
        ceid = "IN:en" if identity["is_indian"] else "US:en"

        def _do_fetch(q_str: str):
            u = (
                f"https://news.google.com/rss/search?q={urllib.parse.quote(q_str)}"
                f"&hl=en-{gl}&gl={gl}&ceid={ceid}"
            )
            return requests.get(u, headers=self._http_headers, timeout=8)

        try:
            resp = _do_fetch(query)
            if resp.status_code == 429:
                time.sleep(0.6)
                fallback_q = f"{base_name} {clean_sym} stock when:{window_days}d"
                resp = _do_fetch(fallback_q)
            if resp.status_code != 200:
                return [], {"status": "failed", "raw_retrieved_count": 0, "message": f"HTTP {resp.status_code}"}
            root = ET.fromstring(resp.content)
            items: list[dict[str, Any]] = []
            for node in root.findall(".//item")[:25]:
                raw_title = _strip_html(node.findtext("title"))
                source_el = node.find("source")
                raw_src_txt = _strip_html(source_el.text if source_el is not None else "")
                source_name = _clean_source_name(raw_src_txt or "Google News")
                headline = raw_title
                if raw_src_txt and raw_title.endswith(f" - {raw_src_txt}"):
                    headline = raw_title[: -len(f" - {raw_src_txt}")].strip()
                desc = _strip_html(node.findtext("description"))
                if desc.lower().startswith(headline.lower()):
                    trimmed = desc[len(headline):].strip(" -|")
                    desc = trimmed if len(trimmed) > 15 else ""
                link = _normalize_url(node.findtext("link"))
                dt = _parse_datetime(node.findtext("pubDate"))
                items.append({
                    "headline": headline,
                    "description": desc,
                    "source_name": source_name,
                    "source_url": link,
                    "published_dt": dt,
                    "published_at": _iso_utc(dt),
                    "published_display": _display_date(dt) or "Publication Date Unavailable",
                    "retrieved_at": retrieved_at,
                    "item_type": "news",
                    "origin_feed": "Google News RSS",
                })
            status = "success_with_results" if items else "success_zero_results"
            msg = f"Retrieved {len(items)} items" if items else "Queried successfully; 0 matching articles returned."
            return items, {"status": status, "raw_retrieved_count": len(items), "message": msg}
        except Exception as exc:
            return [], {"status": "failed", "raw_retrieved_count": 0, "message": f"Request failed ({type(exc).__name__})"}

    @staticmethod
    def _parse_sec_filing_details(
        raw_html: str,
        ftype: str,
        fallback_title: str,
        company_name: str,
    ) -> dict[str, Any]:
        """Extract concrete event type, terms, values, maturities, and report date from an SEC HTML filing."""
        txt = _strip_html(raw_html)
        out: dict[str, Any] = {
            "headline": f"SEC Form {ftype}: {fallback_title}" if ftype and ftype.lower() not in fallback_title.lower() else fallback_title,
            "description": f"Official SEC filing ({ftype}) retrieved for {company_name}.",
            "event_report_date": None,
            "extracted_terms": {},
            "has_extracted_body": False,
        }
        if not txt or len(txt) < 120:
            return out

        m_rep = re.search(
            r"([A-Z][a-z]+\s+\d{1,2},\s+20\d{2})\s+Date of Report\s*\(Date of earliest event reported\)"
            r"|Date of Report\s*\(Date of earliest event reported\)[:\s]*([A-Z][a-z]+\s+\d{1,2},\s+20\d{2})",
            txt,
            flags=re.IGNORECASE,
        )
        if m_rep:
            raw_rep_dt = (m_rep.group(1) or m_rep.group(2) or "").strip()
            for fmt in ("%B %d, %Y", "%b %d, %Y"):
                try:
                    out["event_report_date"] = datetime.strptime(raw_rep_dt, fmt).strftime("%Y-%m-%d")
                    break
                except ValueError:
                    continue
            if not out["event_report_date"]:
                out["event_report_date"] = raw_rep_dt

        m_item = re.search(
            r"(Item\s+(?:1\.01|1\.02|2\.01|2\.02|2\.03|2\.05|2\.06|3\.01|4\.01|5\.02|5\.03|5\.07|7\.01|8\.01)[^\w].*?)(?=\s*Item\s+9\.01|\s*SIGNATURES?|\s*Pursuant to the requirements of the Securities Exchange Act|$)",
            txt,
            flags=re.IGNORECASE | re.DOTALL,
        )
        body = m_item.group(1).strip() if m_item else ""
        if not body:
            m_any = re.search(
                r"(Item\s+\d+\.\d+.*?)(?=\s*SIGNATURES?|\s*Pursuant to the requirements|$)",
                txt,
                flags=re.IGNORECASE | re.DOTALL,
            )
            body = m_any.group(1).strip() if m_any else ""
        if not body:
            return out

        out["has_extracted_body"] = True
        b_low = body.lower()

        # Generalized Debt Financing / Notes Issuance extraction
        if any(k in b_low for k in ("notes due 20", "senior notes", "aggregate principal amount", "indenture", "credit agreement", "underwriting agreement")):
            note_series = re.findall(
                r"(\$[\d,]+(?:\.\d+)?(?:\s*(?:billion|million))?)\s+(?:aggregate\s+principal\s+amount\s+of\s+(?:its\s+)?)?((?:(?!\.\s|[;,()]).){0,60}?\bnotes\s+due\s+(20\d{2}))",
                body,
                flags=re.IGNORECASE,
            )
            total_usd = 0.0
            maturities: list[int] = []
            for amt_raw, _label, mat_yr in note_series:
                num_m = re.search(r"[\d,]+(?:\.\d+)?", amt_raw)
                if num_m:
                    val = float(num_m.group(0).replace(",", ""))
                    al = amt_raw.lower()
                    if "billion" in al:
                        val *= 1e9
                    elif "million" in al:
                        val *= 1e6
                    total_usd += val
                maturities.append(int(mat_yr))

            series_cnt = len(note_series)
            mat_span = f"{min(maturities)}–{max(maturities)}" if len(maturities) >= 2 and min(maturities) != max(maturities) else (str(maturities[0]) if maturities else "")
            if total_usd >= 1e9:
                total_str = f"US${total_usd / 1e9:.2f} billion".replace(".00 ", " ").replace("0 billion", " billion")
            elif total_usd >= 1e6:
                total_str = f"US${total_usd / 1e6:.1f} million"
            else:
                total_str = ""

            has_proceeds = "use of proceeds" in b_low or "proceeds from" in b_low
            details_parts = ["Debt Financing / Securities Issuance"]
            if series_cnt > 0:
                details_parts.append(f"{series_cnt} note series")
            if total_str:
                details_parts.append(f"{total_str} total")
            if mat_span:
                details_parts.append(f"maturities {mat_span}")

            out["headline"] = f"SEC Form {ftype}: " + " · ".join(details_parts)
            summary_lead = body[:520].rsplit(" ", 1)[0] + ("..." if len(body) > 520 else "")
            proceeds_note = "" if has_proceeds else " Use of proceeds is not specified in this filing disclosure."
            rep_note = f" Event report date: {out['event_report_date']}." if out["event_report_date"] else ""
            out["description"] = (
                f"Debt Financing / Securities Issuance{f' involving {series_cnt} series of debt notes' if series_cnt else ''}"
                f"{f' totaling {total_str}' if total_str else ''}"
                f"{f' with maturities from {mat_span}' if mat_span else ''}.{rep_note} "
                f"Filing excerpt: {summary_lead}{proceeds_note}"
            )
            out["extracted_terms"] = {
                "disclosure_type": "Debt Financing / Securities Issuance",
                "series_count": series_cnt or None,
                "total_principal": total_str or None,
                "maturities": mat_span or None,
                "use_of_proceeds_disclosed": has_proceeds,
            }
            return out

        # Generalized Item 2.02 Results of Operations / 10-K / 10-Q
        if ftype in {"10-K", "10-Q"} or "item 2.02" in b_low or "results of operations" in b_low:
            excerpt = body[:520].rsplit(" ", 1)[0] + ("..." if len(body) > 520 else "")
            out["headline"] = f"SEC Form {ftype}: Financial Results / Periodic Report"
            out["description"] = f"Financial Results disclosure ({ftype}). Excerpt: {excerpt}"
            out["extracted_terms"] = {"disclosure_type": "Earnings / Periodic Financial Filing"}
            return out

        # Generalized Item 5.02 Officer / Director Change
        if "item 5.02" in b_low:
            excerpt = body[:480].rsplit(" ", 1)[0] + ("..." if len(body) > 480 else "")
            out["headline"] = f"SEC Form {ftype}: Management / Governance Update"
            out["description"] = f"Governance / executive disclosure ({ftype}). Excerpt: {excerpt}"
            out["extracted_terms"] = {"disclosure_type": "Management and Leadership Changes"}
            return out

        # Generic factual Item body excerpt
        excerpt = body[:520].rsplit(" ", 1)[0] + ("..." if len(body) > 520 else "")
        out["description"] = f"Official SEC Form {ftype} filing excerpt: {excerpt}"
        out["extracted_terms"] = {"disclosure_type": fallback_title}
        return out

    def _fetch_us_sec_announcements(self, identity: dict[str, Any], days_back: int, retrieved_at: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        items: list[dict[str, Any]] = []
        now_utc = datetime.now(timezone.utc)
        cutoff = now_utc - timedelta(days=max(days_back, 30))
        try:
            tk = yf.Ticker(identity["provider_symbol"])
            filings = getattr(tk, "sec_filings", None) or []
            for filing in filings[:15]:
                if not isinstance(filing, dict):
                    continue
                ftype = str(filing.get("type") or "").strip()
                title = _strip_html(filing.get("title") or f"{identity['company_name']} Form {ftype} Filing")
                exhibits = filing.get("exhibits") if isinstance(filing.get("exhibits"), dict) else {}
                doc_url = _normalize_url(exhibits.get(ftype) or exhibits.get("EX-99.1"))
                edgar_url = doc_url or _normalize_url(filing.get("edgarUrl") or filing.get("url"))
                dt = _parse_datetime(filing.get("date"))
                headline = f"SEC Form {ftype}: {title}" if ftype and ftype.lower() not in title.lower() else title
                desc = (
                    f"Official SEC EDGAR filing ({ftype or 'Filing'}) submitted by {identity['company_name']} "
                    f"({identity['ticker']}); full exhibit text not retrieved."
                )
                extra_terms: dict[str, Any] = {}
                event_rep_date: str | None = None
                has_full_filing = False

                # Fetch & inspect actual HTML body for in-window SEC filings (bounded to recent items for latency)
                target_fetch_url = _normalize_url(exhibits.get("EX-99.1") if "2.02" in title or ftype == "8-K" and exhibits.get("EX-99.1") and not exhibits.get("8-K") else doc_url)
                if not target_fetch_url:
                    target_fetch_url = doc_url
                if target_fetch_url and dt is not None and dt >= cutoff and ftype in {"8-K", "10-Q", "10-K", "6-K"}:
                    try:
                        f_resp = requests.get(target_fetch_url, headers=self._http_headers, timeout=6)
                        if f_resp.status_code == 200 and f_resp.text:
                            parsed_sec = self._parse_sec_filing_details(
                                f_resp.text, ftype, title, identity["company_name"]
                            )
                            # If 8-K references Exhibit 99.1 earnings press release without main body numbers, check EX-99.1
                            if (
                                ftype == "8-K"
                                and exhibits.get("EX-99.1")
                                and "item 2.02" in parsed_sec["description"].lower()
                                and not _extract_financial_figures(parsed_sec["description"])
                            ):
                                ex99_url = _normalize_url(exhibits.get("EX-99.1"))
                                if ex99_url and ex99_url != target_fetch_url:
                                    ex_resp = requests.get(ex99_url, headers=self._http_headers, timeout=6)
                                    if ex_resp.status_code == 200 and ex_resp.text:
                                        ex_txt = _strip_html(ex_resp.text)[:520]
                                        if ex_txt:
                                            parsed_sec["description"] = f"Financial Results (Form 8-K Exhibit 99.1): {ex_txt}"
                                            parsed_sec["has_extracted_body"] = True
                            headline = parsed_sec["headline"]
                            desc = parsed_sec["description"]
                            event_rep_date = parsed_sec.get("event_report_date")
                            extra_terms = parsed_sec.get("extracted_terms") or {}
                            has_full_filing = bool(parsed_sec.get("has_extracted_body"))
                    except Exception as f_exc:
                        logger.debug("SEC filing HTML fetch failed for %s: %s", target_fetch_url, f_exc)

                items.append({
                    "headline": headline,
                    "description": desc,
                    "source_name": f"SEC EDGAR ({ftype})" if ftype else "SEC EDGAR",
                    "source_url": edgar_url,
                    "published_dt": dt,
                    "published_at": _iso_utc(dt),
                    "published_display": _display_date(dt) or "Publication Date Unavailable",
                    "filing_date": filing.get("date"),
                    "event_report_date": event_rep_date,
                    "retrieved_at": retrieved_at,
                    "item_type": "official_announcement",
                    "filing_type": ftype or None,
                    "extracted_terms": extra_terms,
                    "has_extracted_body": has_full_filing,
                    "origin_feed": "SEC EDGAR Filings",
                })
            if items:
                return items, {"status": "success_with_results", "raw_retrieved_count": len(items), "message": f"Retrieved {len(items)} SEC filings"}
            return [], {"status": "success_zero_results", "raw_retrieved_count": 0, "message": "Queried successfully; 0 recent SEC filings found."}
        except Exception as exc:
            return [], {"status": "failed", "raw_retrieved_count": 0, "message": f"SEC EDGAR unavailable ({type(exc).__name__})"}

    def _fetch_indian_exchange_announcements(self, identity: dict[str, Any], days_back: int, retrieved_at: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        clean_sym = re.sub(r"\.(NS|BO)$", "", identity["ticker"].upper())
        items: list[dict[str, Any]] = []
        bse_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://www.bseindia.com/",
            "Origin": "https://www.bseindia.com",
        }
        any_query_ok = False
        try:
            suggest_url = f"https://api.bseindia.com/BseIndiaAPI/api/Suggest/w?flag=1&str={urllib.parse.quote(clean_sym)}"
            s_resp = requests.get(suggest_url, headers=bse_headers, timeout=6)
            scrip_code = None
            if s_resp.status_code == 200 and s_resp.text:
                any_query_ok = True
                m = re.search(r"\b(\d{6})\b", s_resp.text)
                if m:
                    scrip_code = m.group(1)
            if scrip_code:
                to_dt = datetime.now(timezone.utc)
                from_dt = to_dt - timedelta(days=max(30, days_back))
                ann_url = (
                    "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
                    f"?pageno=1&strCat=-1&strPrevDate={from_dt.strftime('%Y%m%d')}"
                    f"&strScrip={scrip_code}&strSearch=P&strToDate={to_dt.strftime('%Y%m%d')}&strType=C"
                )
                a_resp = requests.get(ann_url, headers=bse_headers, timeout=6)
                if a_resp.status_code == 200:
                    payload = a_resp.json()
                    for row in (payload.get("Table") or [])[:15]:
                        subj = _strip_html(row.get("NEWSSUB") or row.get("HEADLINE"))
                        more = _strip_html(row.get("MORE") or row.get("HEADLINE") or "")
                        attach = str(row.get("ATTACHMENTNAME") or "").strip()
                        att_url = (
                            f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{attach}"
                            if attach else "https://www.bseindia.com/corporates/ann.html"
                        )
                        dt = _parse_datetime(row.get("NEWS_DT") or row.get("DissemDT"))
                        if subj:
                            items.append({
                                "headline": subj,
                                "description": more,
                                "source_name": f"BSE India Official ({row.get('CATEGORYNAME') or 'Exchange Filing'})",
                                "source_url": att_url,
                                "published_dt": dt,
                                "published_at": _iso_utc(dt),
                                "published_display": _display_date(dt) or "Publication Date Unavailable",
                                "retrieved_at": retrieved_at,
                                "item_type": "official_announcement",
                                "filing_type": row.get("CATEGORYNAME") or "BSE Filing",
                                "origin_feed": "BSE Corporate Announcements",
                            })
        except Exception as exc:
            logger.debug("BSE announcements lookup failed for %s: %s", clean_sym, exc)

        if items:
            return items, {"status": "success_with_results", "raw_retrieved_count": len(items), "message": f"Retrieved {len(items)} BSE corporate filings"}

        # Fallback: NSE India
        try:
            sess = requests.Session()
            nse_headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
            }
            sess.get("https://www.nseindia.com", headers=nse_headers, timeout=6)
            nse_url = f"https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={urllib.parse.quote(clean_sym)}"
            n_resp = sess.get(nse_url, headers=nse_headers, timeout=6)
            if n_resp.status_code == 200:
                any_query_ok = True
                rows = n_resp.json()
                if isinstance(rows, list):
                    for row in rows[:15]:
                        desc = _strip_html(row.get("desc") or "")
                        att_txt = _strip_html(row.get("attchmntText") or "")
                        att_file = _normalize_url(row.get("attchmntFile")) or "https://www.nseindia.com/companies-listing/corporate-filings-announcements"
                        dt = _parse_datetime(row.get("an_dt") or row.get("exchdisstime"))
                        if desc or att_txt:
                            # NSE often tags category as generic "Updates"; extract specific subject from attachmentText when possible
                            specific_head = desc
                            if not specific_head or specific_head.lower() in {"updates", "press release", "announcement", "general updates"}:
                                q_m = re.search(r"regarding\s+['\"]([^'\"]{6,180})['\"]", att_txt, flags=re.IGNORECASE)
                                specific_head = q_m.group(1).strip() if q_m else (att_txt[:140] or desc)
                            items.append({
                                "headline": specific_head,
                                "description": att_txt or desc,
                                "source_name": "NSE India Official",
                                "source_url": att_file,
                                "published_dt": dt,
                                "published_at": _iso_utc(dt),
                                "published_display": _display_date(dt) or "Publication Date Unavailable",
                                "retrieved_at": retrieved_at,
                                "item_type": "official_announcement",
                                "filing_type": desc[:48] if desc else "NSE Filing",
                                "origin_feed": "NSE Corporate Announcements",
                            })
        except Exception as exc:
            logger.debug("NSE announcements lookup failed for %s: %s", clean_sym, exc)

        if items:
            return items, {"status": "success_with_results", "raw_retrieved_count": len(items), "message": f"Retrieved {len(items)} NSE corporate filings"}
        if any_query_ok:
            return [], {"status": "success_zero_results", "raw_retrieved_count": 0, "message": "Queried BSE/NSE cleanly; 0 announcements in lookback window."}
        return [], {"status": "unavailable", "raw_retrieved_count": 0, "message": "Exchange announcement endpoint temporarily inaccessible from this host."}

    def fetch_company_news_and_announcements(
        self,
        identity: dict[str, Any],
        days_back: int = 30,
    ) -> dict[str, Any]:
        """Retrieve real news + official announcements and record per-feed diagnostics."""
        retrieved_at = datetime.now(timezone.utc).isoformat()
        raw_items: list[dict[str, Any]] = []
        source_diagnostics: list[dict[str, Any]] = []

        news_fetchers = [
            ("Yahoo Finance Search", "news", lambda: self._fetch_yfinance_search_news(identity, retrieved_at)),
            ("Yahoo Finance RSS", "news", lambda: self._fetch_yahoo_rss(identity, retrieved_at)),
            ("Google News RSS", "news", lambda: self._fetch_google_news_rss(identity, days_back, retrieved_at)),
        ]
        for name, cat, fn in news_fetchers:
            fetched, diag = fn()
            raw_items.extend(fetched)
            source_diagnostics.append({
                "source": name,
                "category": cat,
                "status": diag["status"],
                "raw_retrieved_count": diag["raw_retrieved_count"],
                "retained_count": 0,
                "message": diag["message"],
            })

        if identity["is_indian"]:
            official_items, off_diag = self._fetch_indian_exchange_announcements(identity, days_back, retrieved_at)
            off_name = "BSE/NSE Exchange Filings"
        else:
            official_items, off_diag = self._fetch_us_sec_announcements(identity, days_back, retrieved_at)
            off_name = "SEC EDGAR Filings"

        raw_items.extend(official_items)
        source_diagnostics.append({
            "source": off_name,
            "category": "official_announcement",
            "status": off_diag["status"],
            "raw_retrieved_count": off_diag["raw_retrieved_count"],
            "retained_count": 0,
            "message": off_diag["message"],
        })

        return {
            "retrieved_at": retrieved_at,
            "raw_items": raw_items,
            "source_diagnostics": source_diagnostics,
        }

    def deduplicate_items(
        self,
        items: list[dict[str, Any]],
        max_age_days: int = 30,
        reference_now: datetime | None = None,
        aliases: dict[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
        """Filter strictly by publication date window and perform two-stage event-level deduplication."""
        now_utc = reference_now or datetime.now(timezone.utc)
        cutoff = now_utc - timedelta(days=max_age_days)
        future_cutoff = now_utc + timedelta(days=1)
        company_ignore = (aliases.get("core_words", set()) | {aliases.get("ticker", "")}) if aliases else set()
        company_ignore |= LEGAL_SUFFIXES

        deduped: list[dict[str, Any]] = []
        seen_urls: dict[str, int] = {}
        seen_title_keys: dict[str, int] = {}
        seen_meta: list[tuple[set[str], set[str], set[str], datetime, str, int]] = []

        stats: dict[str, Any] = {
            "raw_count": len(items),
            "duplicates_removed": 0,
            "excluded_outside_window": 0,
            "excluded_future_dated": 0,
            "excluded_undated": 0,
            "excluded_invalid_headline": 0,
            "by_origin": {},
        }

        def _bump_origin(orig_name: str, field: str) -> None:
            key = orig_name or "External Feed"
            bucket = stats["by_origin"].setdefault(key, {
                "duplicates_removed": 0,
                "excluded_outside_window": 0,
                "excluded_future_dated": 0,
                "excluded_undated": 0,
                "excluded_invalid_headline": 0,
            })
            bucket[field] = bucket.get(field, 0) + 1

        # Preserve newest / official priority first while keeping original order on identical timestamp
        def _sort_key_raw(it: dict[str, Any]):
            dt_v = it.get("published_dt") or _parse_datetime(it.get("published_at"))
            return (
                1 if it.get("item_type") == "official_announcement" else 0,
                dt_v.timestamp() if dt_v else 0.0,
            )

        def _extract_entities(raw_head: str) -> set[str]:
            caps = re.findall(r"\b[A-Z][A-Za-z0-9]{2,}\b", raw_head or "")
            out: set[str] = set()
            for w in caps:
                lw = w.lower()
                if lw in STOPWORDS or lw in company_ignore or lw in {"nse", "bse", "sec", "usa"}:
                    continue
                out.add(lw)
            return out

        for item in sorted(items, key=_sort_key_raw, reverse=True):
            origin = item.get("origin_feed") or "External Feed"
            headline = _strip_html(item.get("headline"))
            if not headline or len(headline) < 6:
                stats["excluded_invalid_headline"] += 1
                _bump_origin(origin, "excluded_invalid_headline")
                continue

            dt = item.get("published_dt")
            if dt is None and item.get("published_at"):
                dt = _parse_datetime(item.get("published_at"))

            if dt is None:
                stats["excluded_undated"] += 1
                _bump_origin(origin, "excluded_undated")
                continue
            if dt > future_cutoff:
                stats["excluded_future_dated"] += 1
                _bump_origin(origin, "excluded_future_dated")
                continue
            if dt < cutoff:
                stats["excluded_outside_window"] += 1
                _bump_origin(origin, "excluded_outside_window")
                continue

            norm_url = _normalize_url(item.get("source_url"))
            norm_title = _normalize_title_key(headline)
            plain_tokens = _title_tokens(headline, extra_ignore=company_ignore, canonicalize=False)
            canon_tokens = _title_tokens(headline, extra_ignore=company_ignore, canonicalize=True)
            entity_tokens = _extract_entities(headline)
            item_type = item.get("item_type") or "news"
            src_name = _clean_source_name(item.get("source_name"))

            dup_idx: int | None = None
            if norm_url and norm_url in seen_urls:
                dup_idx = seen_urls[norm_url]
            elif norm_title and norm_title in seen_title_keys and len(plain_tokens) >= (3 if item_type == "official_announcement" else 2):
                dup_idx = seen_title_keys[norm_title]
            elif len(canon_tokens) >= 2:
                for prev_plain, prev_canon, prev_entities, prev_dt, prev_type, idx in seen_meta:
                    if prev_type != item_type:
                        continue
                    # Stage 1: strong lexical similarity
                    union_p = len(plain_tokens | prev_plain)
                    if union_p > 0 and (len(plain_tokens & prev_plain) / union_p) >= 0.68:
                        dup_idx = idx
                        break
                    # Stage 2: Same underlying event across different publisher headlines within <= 3 days
                    if item_type != "official_announcement" and abs((dt - prev_dt).total_seconds()) <= 3 * 86400:
                        shared_canon = canon_tokens & prev_canon
                        union_c = len(canon_tokens | prev_canon)
                        shared_entities = entity_tokens & prev_entities
                        if (len(shared_canon) >= 3 and (len(shared_canon) / max(union_c, 1)) >= 0.30) or (
                            len(shared_entities) >= 1 and len(shared_canon) >= 2
                        ):
                            dup_idx = idx
                            break

            if dup_idx is not None:
                stats["duplicates_removed"] += 1
                _bump_origin(origin, "duplicates_removed")
                existing = deduped[dup_idx]
                # Count as verified corroboration ONLY if distinct publisher AND accessible URL exist (no unverified inflation!)
                is_verified_independent = bool(
                    norm_url
                    and src_name
                    and src_name.lower() != existing["source_name"].lower()
                    and src_name not in {"Unknown Source"}
                )
                if is_verified_independent:
                    if src_name not in existing["corroborating_sources"]:
                        existing["corroborating_sources"].append(src_name)
                    if not any(ca.get("source_url") == norm_url for ca in existing["corroborating_articles"]):
                        existing["corroborating_articles"].append({
                            "source_name": src_name,
                            "headline": headline,
                            "description": _strip_html(item.get("description")),
                            "source_url": norm_url,
                            "published_at": _iso_utc(dt),
                            "published_display": _display_date(dt) or "Publication Date Unavailable",
                            "sentiment": item.get("sentiment") or "neutral",
                            "item_type": item_type,
                        })
                new_desc = _strip_html(item.get("description"))
                if len(new_desc) > len(existing["description"]):
                    existing["description"] = new_desc
                    existing["headline_only"] = len(new_desc) < 20
                if not existing["source_url"] and norm_url:
                    existing["source_url"] = norm_url
                    existing["url_missing"] = False
                continue

            desc = _strip_html(item.get("description"))
            headline_only = not desc or desc.lower() == headline.lower() or len(desc) < 20
            if item_type == "official_announcement":
                ev_level = "official_filing"
                ev_label = "Official Filing / Disclosure"
            elif headline_only:
                ev_level = "headline_only"
                ev_label = "Headline-Only Content"
            elif len(desc) >= 240 and len(re.split(r"[.!?]\s+", desc)) >= 2:
                ev_level = "full_article"
                ev_label = "Full / Multi-Sentence Disclosure"
            else:
                ev_level = "snippet"
                ev_label = "Headline + Search Snippet"

            idx = len(deduped)
            record = {
                "headline": headline,
                "description": desc,
                "source_name": src_name,
                "source_url": norm_url,
                "published_dt": dt,
                "published_at": _iso_utc(dt),
                "published_display": _display_date(dt) or "Publication Date Unavailable",
                "filing_date": item.get("filing_date"),
                "event_report_date": item.get("event_report_date"),
                "extracted_terms": item.get("extracted_terms") or {},
                "has_extracted_body": bool(item.get("has_extracted_body")),
                "retrieved_at": item.get("retrieved_at") or now_utc.isoformat(),
                "date_missing": False,
                "url_missing": not bool(norm_url),
                "headline_only": headline_only,
                "evidence_level": ev_level,
                "evidence_label": ev_label,
                "item_type": item_type,
                "filing_type": item.get("filing_type"),
                "origin_feed": item.get("origin_feed") or "External Feed",
                "corroborating_sources": [],
                "corroborating_articles": [],
            }
            deduped.append(record)
            if norm_url:
                seen_urls[norm_url] = idx
            if norm_title:
                seen_title_keys[norm_title] = idx
            seen_meta.append((plain_tokens, canon_tokens, entity_tokens, dt, item_type, idx))

        # Sort newest original publication date first strictly (deterministic tie-breaker by headline)
        deduped.sort(key=lambda x: (x["published_dt"].timestamp(), x["headline"].lower()), reverse=True)
        return deduped, stats

    @staticmethod
    def _detect_event_stage(combined_low: str) -> str:
        if any(w in combined_low for w in ("cancelled", "canceled", "withdrawn", "called off", "terminated")):
            return "Cancelled or withdrawn"
        if any(w in combined_low for w in ("completed acquisition", "completed takeover", "deal closed", "finalized acquisition")):
            return "Completed"
        if any(w in combined_low for w in ("regulatory approval", "pending approval", "awaiting approval", "antitrust review")):
            return "Regulatory approval pending"
        if any(w in combined_low for w in ("definitive agreement", "agrees to acquire", "signed agreement", "agreed to buy", "takeover of")):
            return "Definitive agreement"
        if any(w in combined_low for w in ("proposed", "plans to acquire", "makes bid", "takeover bid")):
            return "Proposed transaction"
        if any(w in combined_low for w in ("early talks", "in talks", "in discussions", "talks to acquire", "talks to buy", "preliminary talks", "preliminary discussions", "weighing", "exploring")):
            return "Preliminary discussions"
        if any(w in combined_low for w in ("rumor", "rumour", "unconfirmed", "reportedly", "sources say")):
            return "Rumoured"
        return "Preliminary discussions"

    def classify_corporate_event(
        self,
        headline: str,
        description: str = "",
        filing_type: str | None = None,
        item_type: str = "news",
    ) -> dict[str, Any]:
        """Classify a company-specific item into accurate category + granular subtype + event_stage."""
        head_low = f" {headline} ".lower()
        combined = f" {headline} {description} {filing_type or ''} ".lower()

        if any(kw in combined for kw in ("debt financing / securities issuance", "senior notes", "notes due 20")):
            return {
                "event_category": "Official Disclosures",
                "event_subtype": "Debt Financing / Securities Issuance",
                "event_stage": None,
                "is_material_corporate_event": True,
            }

        if any(kw in combined for kw in PROCEDURAL_FILING_KEYWORDS):
            return {
                "event_category": "Official Disclosures" if item_type == "official_announcement" else "General Corporate News",
                "event_subtype": "Procedural / Routine Corporate Disclosure",
                "event_stage": None,
                "is_material_corporate_event": False,
            }

        if any(kw in combined for kw in AWARD_RECOGNITION_KEYWORDS):
            return {
                "event_category": "General Corporate News",
                "event_subtype": "Recognition & Industry Award",
                "event_stage": None,
                "is_material_corporate_event": False,
            }

        # Historical stock-price movement & trading commentary (NEVER Earnings Announcements!)
        if any(kw in head_low for kw in PRICE_MOVEMENT_COMMENTARY_KEYWORDS) and not ("10-q" in combined or "10-k" in combined or "item 2.02" in combined or "audited" in combined):
            return {
                "event_category": "Stock-Price Movement and Market Commentary",
                "event_subtype": "Share-Price Movement & Trading Commentary",
                "event_stage": None,
                "is_material_corporate_event": False,
            }

        has_outlook = any(kw in combined for kw in OUTLOOK_OPINION_KEYWORDS)
        has_actual_earnings = any(kw in combined for kw in EARNINGS_KEYWORDS)
        if has_outlook and not ("10-q" in combined or "10-k" in combined or "item 2.02" in combined or "earnings review" in head_low or "audited" in combined):
            return {
                "event_category": "Analyst Opinions and Price Targets",
                "event_subtype": "Analyst Opinion / Valuation & Price Target",
                "event_stage": None,
                "is_material_corporate_event": False,
            }

        # Check M&A (separate confirmed deals from speculation/early talks)
        ma_score = sum(1 for kw in MA_KEYWORDS if kw in combined)
        if ma_score > 0 and "formula e" not in combined and "marathon" not in combined:
            stage = self._detect_event_stage(combined)
            subtype = f"Acquisition / M&A ({stage})"
            return {
                "event_category": "Acquisitions and Mergers",
                "event_subtype": subtype,
                "event_stage": stage,
                "is_material_corporate_event": True,
            }

        # Legal & Regulatory Developments before Product/Business so supplier interference/antitrust/lawsuits stand out
        reg_score = sum(1 for kw in REGULATORY_KEYWORDS if kw in combined)
        if reg_score > 0:
            is_lit = any(w in combined for w in ("countersuit", "lawsuit", "litigation", "sued", "court", "trade secret", "infringement"))
            return {
                "event_category": "Regulatory Developments",
                "event_subtype": "Legal Dispute / Litigation" if is_lit else "Regulatory Action / Probe",
                "event_stage": None,
                "is_material_corporate_event": True,
            }

        # Management and Leadership Changes
        if any(re.search(kw, combined) for kw in LEADERSHIP_KEYWORDS):
            return {
                "event_category": "Management and Leadership Changes",
                "event_subtype": "Executive / Board Appointment or Change",
                "event_stage": None,
                "is_material_corporate_event": True,
            }

        # Product, Contract & Business Developments
        if any(kw in combined for kw in PARTNERSHIP_PRODUCT_KEYWORDS):
            return {
                "event_category": "Product and Business Developments",
                "event_subtype": "Contract / Partnership / Product Launch",
                "event_stage": None,
                "is_material_corporate_event": True,
            }

        # Actual Earnings & Financial Results (never triggered on 'since last earnings')
        ft_up = str(filing_type or "").upper()
        if (has_actual_earnings and "since last earnings" not in combined) or ft_up in {"10-Q", "10-K"} or "FINANCIAL RESULTS" in combined or "item 2.02" in combined:
            return {
                "event_category": "Earnings Announcements",
                "event_subtype": "Actual Financial Results / Periodic Report",
                "event_stage": None,
                "is_material_corporate_event": True,
            }

        if item_type == "official_announcement":
            sub = "Corporate Action / Dividend" if "dividend" in combined else "Official Corporate Disclosure"
            return {
                "event_category": "Official Disclosures",
                "event_subtype": sub,
                "event_stage": None,
                "is_material_corporate_event": True,
            }

        if any(k in head_low for k in ("analyst", "cramer", "burry", "valuation", "buy ", "sell ", "hold ")):
            return {
                "event_category": "Analyst Opinions and Price Targets",
                "event_subtype": "External Analyst / Investor Commentary",
                "event_stage": None,
                "is_material_corporate_event": False,
            }

        return {
            "event_category": "General Corporate News",
            "event_subtype": "Corporate Update / Research Study",
            "event_stage": None,
            "is_material_corporate_event": False,
        }

    def _build_event_summaries(
        self,
        scored_items: list[dict[str, Any]],
        identity: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Generate grounded factual summaries strictly from verified evidence level (zero generic filler)."""
        ev_priority_map = {
            "official_filing": 3,
            "full_article": 2,
            "snippet": 1,
            "headline_only": 0,
        }
        cat_priority = {
            "Official Disclosures": 3,
            "Earnings Announcements": 3,
            "Acquisitions and Mergers": 3,
            "Regulatory Developments": 3,
            "Management and Leadership Changes": 2,
            "Product and Business Developments": 2,
            "General Corporate News": 1,
            "Analyst Opinions and Price Targets": 0,
            "Stock-Price Movement and Market Commentary": 0,
        }
        prioritized = sorted(
            scored_items,
            key=lambda x: (
                cat_priority.get(x.get("event_category", ""), 0),
                ev_priority_map.get(x.get("evidence_level", "headline_only"), 0),
                x["published_dt"].timestamp(),
            ),
            reverse=True,
        )

        selected: list[dict[str, Any]] = []
        for item in prioritized[:8]:
            headline = item["headline"]
            desc = item["description"]
            cat = item["event_category"]
            subtype = item.get("event_subtype") or cat
            stage = item.get("event_stage")
            sent = item["sentiment"]
            ev_level = item.get("evidence_level") or "snippet"
            ev_label = item.get("evidence_label") or "Headline + Search Snippet"
            comp_label = f"{identity['company_name']} ({identity['ticker']})"
            combined_low = f"{headline} {desc}".lower()
            terms = item.get("extracted_terms") or {}

            if ev_level == "headline_only":
                fact_text = f"Headline only ({ev_label}): \"{headline}\". Full article text was not retrieved from the feed."
            else:
                fact_text = desc if desc else headline
                if stage:
                    fact_text = f"Stage: {stage}. {fact_text}"
                if len(fact_text) > 420:
                    fact_text = fact_text[:417].rstrip() + "..."

            figs = _extract_financial_figures(f"{headline}. {desc}")
            disclosed_financials = (
                f"Figures explicitly reported: {', '.join(figs)}."
                if figs
                else "No deal size, contract value, or earnings impact was disclosed in the available evidence."
            )

            # Event-specific relevance and implications grounded strictly in event evidence
            if ev_level == "headline_only" and cat in {"Stock-Price Movement and Market Commentary", "Analyst Opinions and Price Targets", "General Corporate News"}:
                relevance = (
                    f"Only a headline is available for {comp_label}; it references '{headline}' without detailed company fundamentals."
                )
                implication = (
                    "Insufficient evidence in the available headline-only feed to determine operational causes, financial figures, or fundamental impact."
                )
            elif subtype == "Debt Financing / Securities Issuance":
                series_cnt = terms.get("series_count")
                tot = terms.get("total_principal")
                mat = terms.get("maturities")
                relevance = (
                    f"Official SEC disclosure reporting additional debt financing"
                    f"{f' ({series_cnt} series of debt notes' if series_cnt else ''}"
                    f"{f' totaling {tot}' if tot else ''}"
                    f"{f', maturities {mat}' if mat else ''}"
                    f"{')' if series_cnt else ''} by {comp_label}."
                )
                implication = (
                    "Increases long-term debt obligations and future scheduled interest payments; use of proceeds was not specified in the filing body."
                    if not terms.get("use_of_proceeds_disclosed")
                    else "Increases long-term debt obligations and future scheduled interest commitments per the disclosed indenture terms."
                )
            elif cat == "Acquisitions and Mergers":
                if stage in {"Preliminary discussions", "Rumoured"}:
                    relevance = (
                        f"Preliminary acquisition talks signal potential expansion, though no binding transaction or final terms are confirmed for {comp_label}."
                    )
                    implication = (
                        f"Key unknowns include final price, scope{', employee transfer scale' if 'employee' in combined_low else ''}, "
                        f"and whether non-binding negotiations conclude."
                    )
                else:
                    relevance = (
                        f"Transaction ({stage}) involving {comp_label} may affect capital allocation and operating capabilities."
                    )
                    implication = (
                        "Closing execution, regulatory clearance, and integration costs determine realized financial impact."
                    )
            elif cat == "Earnings Announcements":
                relevance = (
                    f"Reports actual financial results and operating margin/revenue performance for {comp_label}."
                )
                implication = (
                    f"Disclosed metrics ({', '.join(figs)}) should be compared against full SEC/exchange financial statements."
                    if figs
                    else "Complete EPS, revenue breakdown, and guidance details require reviewing the full financial filing."
                )
            elif cat == "Regulatory Developments":
                relevance = (
                    f"Legal or regulatory matter ({subtype}) involving {comp_label} that creates compliance or litigation exposure."
                )
                implication = (
                    "Potential legal costs, remedies, or operational restrictions depend on formal rulings or settlement outcomes."
                )
            elif cat == "Management and Leadership Changes":
                relevance = (
                    f"Leadership or governance transition affecting executive oversight at {comp_label}."
                )
                implication = (
                    "Strategic or capital-allocation continuity depends on the incoming executive's mandate and transition execution."
                )
            elif cat == "Product and Business Developments":
                relevance = (
                    f"Commercial agreement, customer deployment, or product announcement directly involving {comp_label}."
                )
                implication = (
                    f"Cited figures ({', '.join(figs)}) indicate commercial scope; incremental earnings contribution depends on contract duration and margins."
                    if figs
                    else "Contract revenue and margin contribution were not disclosed in the available text."
                )
            elif cat == "Stock-Price Movement and Market Commentary":
                relevance = (
                    f"External share-price commentary reflecting market trading action for {comp_label}, rather than a newly issued corporate filing."
                )
                implication = (
                    "Short-term share-price moves or trading questions do not by themselves establish changes in company fundamentals."
                )
            elif cat == "Analyst Opinions and Price Targets":
                relevance = (
                    f"External analyst rating or valuation view on {comp_label}; reflects market sentiment rather than corporate disclosure."
                )
                implication = (
                    "Analyst estimates and valuation opinions carry uncertainty and do not constitute confirmed company guidance."
                )
            elif cat == "Official Disclosures":
                relevance = (
                    f"Official regulatory/exchange filing ({subtype}) submitted by {comp_label}."
                )
                implication = (
                    f"Disclosed details ({', '.join(figs)}) originate directly from an official filing."
                    if figs
                    else "Statutory filing submitted to exchange/regulator; consult primary attachment for full terms."
                )
            else:
                relevance = (
                    f"Company-specific corporate update concerning {comp_label} based on {ev_label.lower()}."
                )
                implication = (
                    "Available report does not disclose material quantitative financial commitments."
                )

            item_uncertainties: list[str] = []
            if ev_level == "headline_only":
                item_uncertainties.append("Headline-only evidence — full article text unavailable")
            if not figs:
                item_uncertainties.append("Monetary / financial impact undisclosed")
            if stage in {"Preliminary discussions", "Rumoured"}:
                item_uncertainties.append(f"{stage} — deal terms and completion unconfirmed")

            selected.append({
                "event_title": headline,
                "event_category": cat,
                "event_subtype": subtype,
                "event_stage": stage,
                "evidence_level": ev_level,
                "evidence_label": ev_label,
                "item_type_label": "Official Announcement" if item["item_type"] == "official_announcement" else "Financial News",
                "company": comp_label,
                "what_happened": fact_text,
                "disclosed_financials": disclosed_financials,
                "investor_relevance": relevance,
                "supported_implications": implication,
                "item_uncertainties": item_uncertainties,
                "sentiment": sent,
                "sentiment_evidence": item.get("sentiment_evidence"),
                "signal_strength": item.get("signal_strength", "Moderate"),
                "source_name": item["source_name"],
                "corroborating_sources": item.get("corroborating_sources", []),
                "corroborating_articles": item.get("corroborating_articles", []),
                "published_at": item["published_display"],
                "filing_date": item.get("filing_date"),
                "event_report_date": item.get("event_report_date"),
                "retrieved_at": item.get("retrieved_at"),
                "source_url": item["source_url"],
            })

        return selected

    def detect_conflicts_and_uncertainties(
        self,
        company_items: list[dict[str, Any]],
        source_diagnostics: list[dict[str, Any]],
        aliases: dict[str, Any],
    ) -> dict[str, Any]:
        """Identify unique genuine factual conflict groups and item-attached uncertainties."""
        conflict_clusters: dict[str, dict[str, Any]] = {}
        seen_pair_keys: set[tuple[str, str]] = set()
        opinion_divergence_notes: list[str] = []
        uncertainties: list[dict[str, Any]] = []
        ignore_tokens = aliases.get("core_words", set()) | {aliases.get("ticker", "")} | STOPWORDS | LEGAL_SUFFIXES

        est_markers = ("estimate", "estimated", "approx", "approximately", "up to", "around", "about", "nearly", "roughly", "~")
        completed_stage_kw = ("completed", "closed", "finalized", "concluded", "approved")
        pending_stage_kw = ("pending approval", "awaiting approval", "early talks", "in talks", "preliminary", "proposed", "rejected", "blocked", "cancelled", "canceled")
        date_pat = re.compile(r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:,?\s+20\d{2})?\b", re.I)
        emp_pat = re.compile(r"\b(\d[\d,]{1,6})\s+(?:employees|workers|staff|jobs)\b", re.I)
        deal_val_pat = re.compile(r"(?:\$|USD\s?|₹|INR\s?|EUR\s?|€)\s?\d+(?:[.,]\d+)?\s?(?:billion|million|crore|lakh|mn|bn|B|M)", re.I)

        def _extract_claim(doc: dict[str, Any]) -> str:
            h = str(doc.get("headline") or "").strip()
            d = str(doc.get("description") or "").strip()
            if d and d.lower() != h.lower() and len(d) > 25:
                first_sent = re.split(r"(?<=[.!?])\s+", d)[0].strip()
                return f"{h} — {first_sent[:160]}" if first_sent.lower() != h.lower() else h
            return h

        def _check_pair(a: dict[str, Any], b: dict[str, Any], from_corroborated: bool = False) -> None:
            if not a.get("headline") or not b.get("headline"):
                return
            pair_sig = tuple(sorted([
                f"{a.get('source_name')}:{_normalize_title_key(a['headline'])}",
                f"{b.get('source_name')}:{_normalize_title_key(b['headline'])}",
            ]))
            if pair_sig in seen_pair_keys:
                return
            seen_pair_keys.add(pair_sig)

            if a.get("source_name") == b.get("source_name") and a.get("item_type", "news") == b.get("item_type", "news"):
                return
            if not from_corroborated and a.get("event_category") != b.get("event_category"):
                return
            # Never compare external price commentary / analyst opinions as corporate factual contradictions
            if a.get("event_category") in {"Stock-Price Movement and Market Commentary", "Analyst Opinions and Price Targets"}:
                return

            dt_a = a.get("published_dt") or _parse_datetime(a.get("published_at"))
            dt_b = b.get("published_dt") or _parse_datetime(b.get("published_at"))
            if dt_a is None or dt_b is None:
                return
            days_apart = abs((dt_a - dt_b).total_seconds()) / 86400.0
            if days_apart > 3.0:
                return

            toks_a = _title_tokens(a["headline"], extra_ignore=ignore_tokens, canonicalize=True)
            toks_b = _title_tokens(b["headline"], extra_ignore=ignore_tokens, canonicalize=True)
            shared = toks_a & toks_b
            if not from_corroborated and len(shared) < 3:
                return
            if from_corroborated and len(shared) < 2:
                return

            txt_a = f"{a['headline']} {a.get('description') or ''}".lower()
            txt_b = f"{b['headline']} {b.get('description') or ''}".lower()
            words_a = set(re.findall(r"[a-z]+", txt_a))
            words_b = set(re.findall(r"[a-z]+", txt_b))

            a_is_est = any(m in txt_a for m in est_markers)
            b_is_est = any(m in txt_b for m in est_markers)

            vals_a = {v.strip().lower() for v in deal_val_pat.findall(txt_a)}
            vals_b = {v.strip().lower() for v in deal_val_pat.findall(txt_b)}
            deal_conflict = bool(vals_a and vals_b and vals_a != vals_b and not (a_is_est ^ b_is_est))

            emps_a = {int(n.replace(",", "")) for n in emp_pat.findall(txt_a)}
            emps_b = {int(n.replace(",", "")) for n in emp_pat.findall(txt_b)}
            emp_conflict = bool(
                emps_a and emps_b and emps_a != emps_b
                and not (a_is_est ^ b_is_est)
                and (max(emps_a | emps_b) > min(emps_a | emps_b) * 1.15)
            )

            dates_a = {d.strip().lower() for d in date_pat.findall(txt_a)}
            dates_b = {d.strip().lower() for d in date_pat.findall(txt_b)}
            date_conflict = bool(dates_a and dates_b and dates_a != dates_b)

            a_done = any(k in txt_a for k in completed_stage_kw) and not any(k in txt_a for k in pending_stage_kw)
            b_pend = any(k in txt_b for k in pending_stage_kw) and not any(k in txt_b for k in completed_stage_kw)
            b_done = any(k in txt_b for k in completed_stage_kw) and not any(k in txt_b for k in pending_stage_kw)
            a_pend = any(k in txt_a for k in pending_stage_kw) and not any(k in txt_a for k in completed_stage_kw)

            stage_conflict = False
            if (a_done and b_pend) or (b_done and a_pend):
                later_is_done = (dt_a > dt_b and a_done) or (dt_b > dt_a and b_done)
                if not (days_apart >= 1.0 and later_is_done):
                    stage_conflict = True
                else:
                    note = f"Updated information across reporting dates ({a['source_name']} vs {b['source_name']}): status progressed chronologically."
                    if note not in opinion_divergence_notes:
                        opinion_divergence_notes.append(note)

            a_pos_fact = bool(words_a & POSITIVE_FACT_VERBS) and not bool(words_a & NEGATIVE_FACT_VERBS)
            a_neg_fact = bool(words_a & NEGATIVE_FACT_VERBS) and not bool(words_a & POSITIVE_FACT_VERBS)
            b_pos_fact = bool(words_b & POSITIVE_FACT_VERBS) and not bool(words_b & NEGATIVE_FACT_VERBS)
            b_neg_fact = bool(words_b & NEGATIVE_FACT_VERBS) and not bool(words_b & POSITIVE_FACT_VERBS)
            opposing_facts = ((a_pos_fact and b_neg_fact) or (a_neg_fact and b_pos_fact)) and days_apart <= 1.0

            a_figs = set(_extract_financial_figures(f"{a['headline']} {a.get('description') or ''}"))
            b_figs = set(_extract_financial_figures(f"{b['headline']} {b.get('description') or ''}"))
            fin_num_conflict = bool(
                not deal_conflict and not emp_conflict
                and a_figs and b_figs and a_figs != b_figs
                and not (a_is_est ^ b_is_est)
                and ({"earnings", "revenue", "profit", "eps", "deal", "employees"} & shared)
                and days_apart <= 1.0
            )

            if not (deal_conflict or emp_conflict or date_conflict or stage_conflict or opposing_facts or fin_num_conflict):
                s_a = a.get("sentiment") or "neutral"
                s_b = b.get("sentiment") or "neutral"
                # Never treat Neutral vs Neutral as opposing sentiment!
                if (s_a == "positive" and s_b == "negative") or (s_a == "negative" and s_b == "positive"):
                    note = f"Divergent interpretation on {a.get('event_category', 'corporate').lower()} ({a['source_name']} vs {b['source_name']}) without factual disagreement."
                    if note not in opinion_divergence_notes:
                        opinion_divergence_notes.append(note)
                return

            if deal_conflict:
                subj = "Reported acquisition / transaction value"
                diff_desc = f"Sources report conflicting monetary values ({', '.join(sorted(vals_a)[:2])} vs {', '.join(sorted(vals_b)[:2])})."
            elif emp_conflict:
                subj = "Reported workforce / employee count"
                diff_desc = f"Sources report incompatible employee counts ({sorted(emps_a)[0]:,} vs {sorted(emps_b)[0]:,})."
            elif date_conflict:
                subj = "Reported event / timeline date"
                diff_desc = f"Sources cite conflicting event dates ({', '.join(sorted(dates_a)[:1])} vs {', '.join(sorted(dates_b)[:1])})."
            elif stage_conflict:
                subj = "Reported completion / approval status"
                diff_desc = f"One report states completion/approval while the other describes the development as pending, early-stage, or blocked ({a['source_name']} vs {b['source_name']})."
            elif fin_num_conflict:
                subj = "Reported financial figures"
                diff_desc = f"Reported figures differ across accounts ({', '.join(sorted(a_figs)[:2])} vs {', '.join(sorted(b_figs)[:2])})."
            else:
                subj = "Reported factual outcome"
                diff_desc = f"Incompatible factual outcomes reported on {', '.join(sorted(shared)[:3])} ({a['source_name']} vs {b['source_name']})."

            both_headline_only = bool(a.get("headline_only") and b.get("headline_only"))
            if both_headline_only:
                c_type = "Insufficient evidence to determine a conflict"
                res_status = "Unresolved (Headline-only accounts)"
                res_exp = "Both items lack full article text; verify against the original corporate filing."
            elif days_apart <= 0.5 and (a.get("item_type") != b.get("item_type") or deal_conflict or emp_conflict or opposing_facts):
                c_type = "Verified factual discrepancy"
                res_status = "Confirmed contradiction"
                res_exp = "Same-day / overlapping reports make mutually incompatible factual claims requiring primary filing verification."
            elif days_apart > 0.75:
                c_type = "Potential factual discrepancy"
                res_status = "Potentially explained by different reporting dates or event stages"
                res_exp = f"Articles were published {days_apart:.1f} days apart; verify whether later disclosures reflect updated facts."
            else:
                c_type = "Potential factual discrepancy"
                res_status = "Unresolved"
                res_exp = "Differing reported claims require consulting the primary company release."

            topic_tokens = sorted(shared)[:4]
            cluster_key = f"{a.get('event_category')}:{subj}:" + "-".join(topic_tokens[:3])
            if cluster_key not in conflict_clusters:
                conflict_clusters[cluster_key] = {
                    "conflict_type": c_type,
                    "event_category": a.get("event_category", "General Corporate News"),
                    "shared_event_topic": ", ".join(topic_tokens),
                    "factual_subject": subj,
                    "exact_difference": diff_desc,
                    "resolution_status": res_status,
                    "explanation": res_exp,
                    "unverified_aspect": res_exp,
                    "sources": [
                        {
                            "headline": a["headline"],
                            "claim": _extract_claim(a),
                            "source_name": a["source_name"],
                            "published_at": a.get("published_display") or _display_date(dt_a) or "Publication Date Unavailable",
                            "source_url": a.get("source_url") or "",
                            "sentiment": a.get("sentiment") or "neutral",
                        },
                        {
                            "headline": b["headline"],
                            "claim": _extract_claim(b),
                            "source_name": b["source_name"],
                            "published_at": b.get("published_display") or _display_date(dt_b) or "Publication Date Unavailable",
                            "source_url": b.get("source_url") or "",
                            "sentiment": b.get("sentiment") or "neutral",
                        },
                    ],
                }

        for i in range(len(company_items)):
            a = company_items[i]
            for ca in (a.get("corroborating_articles") or []):
                ca_full = {**ca, "event_category": a.get("event_category")}
                _check_pair(a, ca_full, from_corroborated=True)
            for j in range(i + 1, len(company_items)):
                _check_pair(a, company_items[j], from_corroborated=False)

        conflicts = list(conflict_clusters.values())[:5]

        headline_only_cnt = 0
        missing_url_cnt = 0
        no_financials_cnt = 0

        for item in company_items:
            combined_l = f"{item['headline']} {item['description']}".lower()
            matched_spec = [p for p in SPECULATIVE_PHRASES if p in combined_l]
            if matched_spec:
                uncertainties.append({
                    "uncertainty_type": "Preliminary or Unconfirmed Reporting",
                    "headline": item["headline"],
                    "source_name": item["source_name"],
                    "published_at": item["published_display"],
                    "reason": (
                        f"Uses tentative/early-stage phrasing ({', '.join(matched_spec[:2])}); final terms, scope, or completion remain unconfirmed."
                    ),
                })
            if item.get("headline_only"):
                headline_only_cnt += 1
            if item.get("url_missing"):
                missing_url_cnt += 1
            if not _extract_financial_figures(f"{item['headline']} {item['description']}"):
                no_financials_cnt += 1

        if headline_only_cnt > 0:
            uncertainties.append({
                "uncertainty_type": "Headline-Only Evidence",
                "reason": (
                    f"{headline_only_cnt} of {len(company_items)} retained item(s) provided only headlines without full article text; "
                    "sentiment and summaries are constrained to headline information alone."
                ),
            })
        if no_financials_cnt > 0:
            uncertainties.append({
                "uncertainty_type": "Missing Financial Terms / Values",
                "reason": (
                    f"{no_financials_cnt} of {len(company_items)} retained item(s) omitted deal sizes, contract values, or earnings impact; "
                    "financial materiality cannot be inferred from the sources alone."
                ),
            })
        if missing_url_cnt > 0:
            uncertainties.append({
                "uncertainty_type": "Missing Source Links",
                "reason": f"{missing_url_cnt} item(s) lacked a verifiable canonical source URL.",
            })
        for note in opinion_divergence_notes[:2]:
            uncertainties.append({
                "uncertainty_type": "Opinion Differences (Non-Contradictory)",
                "reason": note,
            })

        official_diag = [d for d in source_diagnostics if d.get("category") == "official_announcement"]
        if official_diag and all(d.get("raw_retrieved_count", 0) == 0 for d in official_diag):
            uncertainties.append({
                "uncertainty_type": "Secondary Reporting Reliance",
                "reason": "Zero official exchange/SEC filings fell inside the window; analysis relies on financial news feeds only.",
            })

        failed_feeds = [d for d in source_diagnostics if d.get("status") in {"failed", "unavailable"}]
        for fd in failed_feeds:
            uncertainties.append({
                "uncertainty_type": "Source Feed Limitation",
                "reason": f"{fd['source']}: {fd['message']}",
            })

        return {
            "conflicts": conflicts,
            "uncertainties": uncertainties[:10],
            "conflict_count": len(conflicts),
            "uncertainty_count": len(uncertainties),
            "has_conflicts": len(conflicts) > 0,
            "summary_note": (
                f"Detected {len(conflicts)} unique factual conflict group(s) across overlapping company reports."
                if conflicts
                else "No materially contradictory factual claims were identified across retained company coverage."
            ),
        }

    def analyze_stock(
        self,
        ticker: str,
        market: str = "US",
        days_back: int = 30,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        """Run complete Module 5 News & Sentiment Analysis for the target company."""
        if not self.model_loaded:
            raise RuntimeError(self.model_error or "Automated sentiment model could not be loaded.")

        clean_ticker = ticker.strip().upper()
        if not clean_ticker:
            raise ValueError("Ticker symbol cannot be empty.")

        cache_key = f"{clean_ticker}:{market.upper()}:{days_back}"
        now = time.time()
        if use_cache and cache_key in self._cache and self._cache[cache_key].expires_at > now:
            return self._cache[cache_key].value

        identity = self.resolve_company_identity(clean_ticker, market)
        aliases = self._build_company_aliases(identity)
        fetched = self.fetch_company_news_and_announcements(identity, days_back=days_back)

        ref_now = _parse_datetime(fetched.get("retrieved_at")) or datetime.now(timezone.utc)
        deduped_valid, filter_stats = self.deduplicate_items(
            fetched["raw_items"],
            max_age_days=days_back,
            reference_now=ref_now,
            aliases=aliases,
        )

        company_specific_items: list[dict[str, Any]] = []
        peer_industry_items: list[dict[str, Any]] = []
        irrelevant_count = filter_stats.get("excluded_invalid_headline", 0)

        sentiment_counts = {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0}
        event_counts = {cat: 0 for cat in EVENT_CATEGORIES}
        retained_by_origin: dict[str, int] = {}
        peer_by_origin: dict[str, int] = {}
        irrelevant_by_origin: dict[str, int] = {}

        for item in deduped_valid:
            rel = self.classify_company_relevance(item, identity, aliases=aliases)
            rel_type = rel["relevance"]

            headline = item["headline"]
            desc = item["description"]
            ev_level = item.get("evidence_level") or "snippet"
            analysis_text = f"{headline}. {desc}".strip() if (desc and not item.get("headline_only")) else headline
            pred = self.predict_sentiment(analysis_text, evidence_level=ev_level, headline=headline)
            evt = self.classify_corporate_event(headline, desc, item.get("filing_type"), item["item_type"])

            enriched = {
                **item,
                "relevance_category": rel_type,
                "relevance_reason": rel["reason"],
                "sentiment": pred["sentiment"],
                "base_model_sentiment": pred.get("base_model_sentiment"),
                "sentiment_evidence": pred.get("sentiment_evidence"),
                "signal_strength": pred["signal_strength"],
                "probabilities": pred["probabilities"],
                "event_category": evt["event_category"],
                "event_subtype": evt["event_subtype"],
                "event_stage": evt.get("event_stage"),
                "is_material_corporate_event": evt["is_material_corporate_event"],
            }

            orig = item.get("origin_feed") or "External Feed"
            if rel_type == "company_specific":
                company_specific_items.append(enriched)
                sentiment_counts[pred["sentiment"]] = sentiment_counts.get(pred["sentiment"], 0) + 1
                event_counts[evt["event_category"]] = event_counts.get(evt["event_category"], 0) + 1
                retained_by_origin[orig] = retained_by_origin.get(orig, 0) + 1
            elif rel_type in {"peer_competitor", "industry_market", "parent_group"}:
                peer_industry_items.append({k: v for k, v in enriched.items() if k != "published_dt"})
                peer_by_origin[orig] = peer_by_origin.get(orig, 0) + 1
            else:
                irrelevant_count += 1
                irrelevant_by_origin[orig] = irrelevant_by_origin.get(orig, 0) + 1

        orig_filter_map = filter_stats.get("by_origin", {})
        for diag in fetched["source_diagnostics"]:
            origins = (
                ["BSE Corporate Announcements", "NSE Corporate Announcements"]
                if diag["source"] == "BSE/NSE Exchange Filings"
                else [diag["source"]]
            )
            diag["retained_count"] = sum(retained_by_origin.get(o, 0) for o in origins)
            diag["peer_or_industry_count"] = sum(peer_by_origin.get(o, 0) for o in origins)
            diag["irrelevant_count"] = sum(
                irrelevant_by_origin.get(o, 0) + orig_filter_map.get(o, {}).get("excluded_invalid_headline", 0)
                for o in origins
            )
            diag["duplicates_removed_count"] = sum(orig_filter_map.get(o, {}).get("duplicates_removed", 0) for o in origins)
            diag["excluded_outside_window_count"] = sum(orig_filter_map.get(o, {}).get("excluded_outside_window", 0) for o in origins)
            diag["excluded_undated_count"] = sum(orig_filter_map.get(o, {}).get("excluded_undated", 0) for o in origins)
            diag["excluded_future_dated_count"] = sum(orig_filter_map.get(o, {}).get("excluded_future_dated", 0) for o in origins)

        total_items = len(company_specific_items)
        official_announcements = [x for x in company_specific_items if x["item_type"] == "official_announcement"]
        news_articles = [x for x in company_specific_items if x["item_type"] != "official_announcement"]

        def _compute_bucket_sentiment(bucket_items: list[dict[str, Any]]) -> dict[str, Any]:
            n = len(bucket_items)
            c = {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0}
            for bi in bucket_items:
                s_k = bi.get("sentiment", "neutral")
                c[s_k] = c.get(s_k, 0) + 1
            if n == 0:
                return {"count": 0, "counts": c, "net_sentiment_score": 0.0, "overall_sentiment": "No Coverage"}
            sc = round((c["positive"] - c["negative"]) / n, 4)
            pp = (c["positive"] / n) * 100.0
            np_pct = (c["negative"] / n) * 100.0
            if c["mixed"] > 0 and c["mixed"] >= max(c["positive"], c["negative"]):
                lbl = "Mixed"
            elif c["positive"] > 0 and c["negative"] > 0 and abs(pp - np_pct) <= 12.0:
                lbl = "Mixed"
            elif sc >= 0.25 and c["positive"] > c["negative"]:
                lbl = "Positive"
            elif 0.08 <= sc < 0.25 and c["positive"] > c["negative"]:
                lbl = "Slightly Positive"
            elif sc <= -0.25 and c["negative"] > c["positive"]:
                lbl = "Negative"
            elif -0.25 < sc <= -0.08 and c["negative"] > c["positive"]:
                lbl = "Slightly Negative"
            else:
                lbl = "Neutral"
            return {"count": n, "counts": c, "net_sentiment_score": sc, "overall_sentiment": lbl}

        commentary_cats = {"Analyst Opinions and Price Targets", "Stock-Price Movement and Market Commentary"}
        corp_items = [x for x in company_specific_items if x.get("event_category") not in commentary_cats]
        mkt_items = [x for x in company_specific_items if x.get("event_category") in commentary_cats]
        corp_dim = _compute_bucket_sentiment(corp_items)
        mkt_dim = _compute_bucket_sentiment(mkt_items)

        if total_items > 0:
            pos_pct = round((sentiment_counts["positive"] / total_items) * 100.0, 1)
            neg_pct = round((sentiment_counts["negative"] / total_items) * 100.0, 1)
            mix_pct = round((sentiment_counts["mixed"] / total_items) * 100.0, 1)
            neu_pct = round(max(0.0, 100.0 - pos_pct - neg_pct - mix_pct), 1)
            net_score = round((sentiment_counts["positive"] - sentiment_counts["negative"]) / total_items, 4)
            if sentiment_counts["positive"] > 0 and sentiment_counts["negative"] > 0 and abs(pos_pct - neg_pct) <= 12.0:
                overall_sentiment = "Mixed"
            elif net_score >= 0.12 and sentiment_counts["positive"] > sentiment_counts["negative"]:
                overall_sentiment = "Positive" if net_score >= 0.25 else "Slightly Positive"
            elif net_score <= -0.12 and sentiment_counts["negative"] > sentiment_counts["positive"]:
                overall_sentiment = "Negative" if net_score <= -0.25 else "Slightly Negative"
            else:
                overall_sentiment = "Neutral"
        else:
            pos_pct = neg_pct = mix_pct = neu_pct = 0.0
            net_score = 0.0
            overall_sentiment = "No Recent Company-Specific Coverage"

        event_summaries = self._build_event_summaries(company_specific_items, identity)
        conflict_report = self.detect_conflicts_and_uncertainties(
            company_specific_items,
            fetched["source_diagnostics"],
            aliases=aliases,
        )

        if filter_stats["excluded_undated"] > 0:
            conflict_report["uncertainties"].append({
                "uncertainty_type": "Excluded Undated Items",
                "reason": f"{filter_stats['excluded_undated']} item(s) lacked a verifiable publication date and were excluded from the {days_back}-day lookback calculations.",
            })
            conflict_report["uncertainty_count"] = len(conflict_report["uncertainties"])

        serializable_news = [{k: v for k, v in x.items() if k != "published_dt"} for x in news_articles]
        serializable_official = [{k: v for k, v in x.items() if k != "published_dt"} for x in official_announcements]

        contributing_sources = [d["source"] for d in fetched["source_diagnostics"] if d.get("retained_count", 0) > 0]
        failed_sources = [d["source"] for d in fetched["source_diagnostics"] if d.get("status") in {"failed", "unavailable"}]
        zero_sources = [d["source"] for d in fetched["source_diagnostics"] if d.get("status") == "success_zero_results"]

        if total_items == 0:
            exec_summary = (
                f"No company-specific financial news articles or official announcements within the {days_back}-day "
                f"window were found for {identity['company_name']} ({identity['ticker']})."
            )
        else:
            top_evt = max(event_counts.items(), key=lambda kv: kv[1])[0]
            hl_cnt = sum(1 for x in company_specific_items if x.get("evidence_level") == "headline_only")
            partial_feed_warn = (
                f" Coverage is partial because {', '.join(failed_sources)} returned an unavailable/error response."
                if failed_sources
                else ""
            )
            exec_summary = (
                f"{overall_sentiment} media sentiment based on {total_items} verified company-specific item(s) "
                f"within the {days_back}-day window ({len(news_articles)} financial news article(s) and {len(official_announcements)} "
                f"official disclosure(s)) for {identity['company_name']} ({identity['ticker']}). "
                f"Distribution: {pos_pct}% positive, {neu_pct}% neutral, {mix_pct}% mixed, {neg_pct}% negative "
                f"(net sentiment score: {net_score:+.2f}; {hl_cnt} headline-only item(s)). "
                f"Corporate/business tone: {corp_dim['overall_sentiment']} ({corp_dim['count']} items); "
                f"market/analyst tone: {mkt_dim['overall_sentiment']} ({mkt_dim['count']} items). "
                f"Primary category: {top_evt}.{partial_feed_warn}"
            )

        generated_at = datetime.now(timezone.utc).isoformat()
        result = {
            "meta": {
                "ticker": identity["ticker"],
                "provider_symbol": identity["provider_symbol"],
                "company_name": identity["company_name"],
                "market": identity["market"],
                "exchange": identity["exchange"],
                "sector": identity["sector"],
                "retrieved_at": fetched["retrieved_at"],
                "generated_at": generated_at,
                "lookback_days": days_back,
                "analysis_methodology": {
                    "label": "Automated Financial Sentiment & Corporate Event Analysis",
                    "training_corpus": "Financial PhraseBank baseline + transparent evidence-level & rhetorical calibration",
                    "score_formula": "Net Sentiment Score = (Positive Count - Negative Count) / Total Company-Specific Items",
                    "limitation": "Headline-only feeds limit full-article context; parent-group, peer, and out-of-window articles are excluded from company sentiment totals.",
                },
                "source_diagnostics": fetched["source_diagnostics"],
                "feed_availability_summary": {
                    "contributing_sources": contributing_sources,
                    "failed_or_unavailable_sources": failed_sources,
                    "zero_result_sources": zero_sources,
                    "is_partial_coverage": bool(failed_sources),
                },
                "filtering_summary": {
                    "raw_retrieved": filter_stats["raw_count"],
                    "duplicates_removed": filter_stats["duplicates_removed"],
                    "excluded_outside_date_window": filter_stats["excluded_outside_window"],
                    "excluded_future_dated": filter_stats["excluded_future_dated"],
                    "excluded_undated": filter_stats["excluded_undated"],
                    "peer_or_industry_separated": len(peer_industry_items),
                    "irrelevant_excluded": irrelevant_count,
                    "retained_company_specific": total_items,
                },
                "duplicates_removed": filter_stats["duplicates_removed"],
            },
            "sentiment_overview": {
                "overall_sentiment": overall_sentiment,
                "net_sentiment_score": net_score,
                "total_items_analyzed": total_items,
                "news_count": len(news_articles),
                "official_announcement_count": len(official_announcements),
                "counts": sentiment_counts,
                "percentages": {
                    "positive": pos_pct,
                    "negative": neg_pct,
                    "neutral": neu_pct,
                    "mixed": mix_pct,
                },
                "corporate_business_sentiment": corp_dim,
                "market_investor_sentiment": mkt_dim,
                "executive_summary": exec_summary,
            },
            "event_breakdown": {
                "counts": event_counts,
                "earnings_count": event_counts["Earnings Announcements"],
                "mergers_acquisitions_count": event_counts["Acquisitions and Mergers"],
                "regulatory_count": event_counts["Regulatory Developments"],
                "official_disclosures_count": event_counts["Official Disclosures"],
                "leadership_count": event_counts["Management and Leadership Changes"],
                "product_business_count": event_counts["Product and Business Developments"],
                "analyst_opinions_count": event_counts["Analyst Opinions and Price Targets"],
                "market_commentary_count": event_counts["Stock-Price Movement and Market Commentary"],
                "general_news_count": event_counts["General Corporate News"],
            },
            "official_announcements": serializable_official,
            "news_articles": serializable_news,
            "peer_and_industry_news": peer_industry_items[:15],
            "event_summaries": event_summaries,
            "conflicts_and_uncertainties": conflict_report,
            "disclaimer": (
                "Automated news sentiment reflects historical Financial PhraseBank text classification patterns "
                "and is strictly informational rather than investment advice. Official exchange/SEC filings are separated from secondary news media."
            ),
        }

        if use_cache:
            self._cache[cache_key] = _CacheEntry(expires_at=now + self._cache_ttl, value=result)
        return result


news_sentiment_service = NewsSentimentService()
