"""
Car Wash Industry Intelligence Dashboard
==========================================
A Streamlit dashboard that:
  - Pulls LIVE car wash industry news from Google News RSS (no API key needed),
    grouped into Technology, Events, Marketing/Campaigns, M&A, and Sustainability.
  - Shows curated Market Signals (market size, growth, M&A, financing trends).
  - Tracks named competitors with quick facts + live competitor-specific news.
  - NEW: Competitor Intelligence Summarizer — type any competitor name, fetch
    live news across multiple angles, and get a Gemini-powered structured brief.
  - Lists actionable Innovation Ideas for efficiency & profitability, tagged by focus area.
  - Rolls everything into a Weekly / Monthly digest view.

Run locally with:
    pip install -r requirements.txt
    streamlit run app.py

API KEY:
  Copy .env.example to .env and fill in your GEMINI_API_KEY.
  Get a free key at https://aistudio.google.com/apikey

NOTE ON DATA FRESHNESS:
  - The news feed sections are LIVE (refetched on demand, cached for 30 min).
  - MARKET_SIGNALS, COMPETITORS, and INNOVATION_IDEAS below are curated from
    research and are meant to be periodically updated by hand -- edit the
    dictionaries near the top of this file as new reports/deals come out.
"""

import os
import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote

import feedparser
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

# Load .env (must happen before any st.* calls that depend on it)
load_dotenv()

# ----------------------------------------------------------------------------
# PAGE CONFIG
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="Car Wash Industry Intelligence Dashboard",
    page_icon="🚿",
    layout="wide",
)

# ----------------------------------------------------------------------------
# CURATED REFERENCE DATA (update periodically as new research comes in)
# ----------------------------------------------------------------------------

MARKET_SIGNALS = [
    {"metric": "US Market Size (2026)", "value": "$18.7B – $19.2B",
     "note": "IBISWorld / MMCG estimates, up from ~$15.4B in 2016."},
    {"metric": "5-Year CAGR (2021–2026)", "value": "1.5% – 1.7%",
     "note": "A mature, low-growth industry rather than a high-growth one."},
    {"metric": "Forward Outlook (to 2031)", "value": "Flat to slightly negative",
     "note": "MMCG projects a mild -0.3%/yr contraction; ICA Pulse frames 2026 as 'recalibration, not contraction.'"},
    {"metric": "Professional Wash Adoption", "value": "79% of US drivers",
     "note": "Up from ~50% in the mid-1990s -- most of the easy conversion runway is gone."},
    {"metric": "Membership Share of Revenue", "value": "~75–76% of wash sales",
     "note": "At Mister Car Wash (UWC); subscriptions are now the industry's core revenue engine."},
    {"metric": "Net Lease Cap Rates", "value": "6.2% – 6.4%",
     "note": "~100 bps wider than the 2022 peak -- real-estate capital has gotten more cautious."},
    {"metric": "Largest 2026 Take-Private", "value": "$3.1B — Mister Car Wash",
     "note": "Leonard Green & Partners; completed May 2026. MCW delisted from Nasdaq."},
    {"metric": "Largest 2025 Bankruptcy", "value": "ZIPS Car Wash — Chapter 11",
     "note": "$653.9M in funded debt; ~41 leases (16% of fleet) rejected/closed."},
    {"metric": "Mister Car Wash Q1 2026", "value": "Revenue +6%, Comp Sales +3.9%",
     "note": "UWC members grew 11% YoY to 2.5M -- the healthiest large operator right now."},
]

# Sourced anchor points for a simple trajectory chart (not a dense annual series)
REVENUE_TIMELINE = {
    "years": [2016, 2026, 2031],
    "values": [15.4, 19.2, 20.9],
}

COMPETITORS = {
    "Mister Car Wash": {
        "search_query": "Mister Car Wash",
        "website": "https://mistercarwash.com",
        "pricing_fallback": """
Wash Plans:
- Basic Wash: $9 single | Unlimited Wash Club $14.99/mo | Exterior rinse, wheel clean
- Protectant Wash: $14 single | UWC $21.99/mo | Basic + tire shine, paint protectant
- Works Wash: $17 single | UWC $24.99/mo | Protectant + undercarriage, ceramic boost
- Ultimate Wash: $22 single | UWC $34.99/mo | All above + triple foam, RainX, full ceramic
Membership (Unlimited Wash Club): Unlimited washes per month, cancel anytime online,
no contracts. Members represent 76% of wash revenue. 2.5M+ members as of Q1 2026.
""",
        "status": "Largest US chain — now private (Leonard Green & Partners, since May 2026)",
        "facts": [
            "≈549 locations across the US as of Q1 2026",
            "Taken private at $7.00/share, ~$3.1B enterprise value (completed May 2026)",
            "Q1 2026: revenue +6% YoY to $277.9M; comparable-store sales +3.9%",
            "Unlimited Wash Club (UWC) = 76% of wash sales; 2.5M members (+11% YoY)",
        ],
    },
    "ZIPS Car Wash": {
        "search_query": "Zips Car Wash",
        "website": "https://www.zipscarwash.com",
        "pricing_fallback": """
Wash Plans:
- Express Wash: $9 single | Monthly membership $14.95/mo | Exterior tunnel wash
- Works Wash: $13 single | Monthly $19.95/mo | Tire shine, foam conditioner, spot-free rinse
- Ultimate Wash: $17 single | Monthly $24.95/mo | All above + undercarriage, ceramic shield
Membership: Unlimited washes per month per vehicle. Cancel anytime. No contracts.
App-based management of membership.
""",
        "status": "In Chapter 11 restructuring (filed early 2025)",
        "facts": [
            "260 locations (Zips, Rocket Express, Jet Brite brands), Plano, TX-based",
            "$653.9M in funded debt; rejected ~41 leases (16% of its fleet)",
            "Selling sites piecemeal -- e.g., 6 Orlando locations to El Car Wash for $50M",
            "Backed by Atlantic Street Capital",
        ],
    },
    "Take 5 Car Wash / Whistle Express": {
        "search_query": "Take 5 Car Wash Whistle Express",
        "website": "https://whistleexpress.com",
        "pricing_fallback": """
Wash Plans:
- Basic Clean: $8 single | Monthly $13.99/mo | Exterior wash, wheel rinse
- Shine Plus: $13 single | Monthly $19.99/mo | Tire shine, foam bath, rinse aids
- Gold Package: $17 single | Monthly $24.99/mo | Shine Plus + ceramic seal, underbody spray
- Platinum: $22 single | Monthly $29.99/mo | All above + triple foam, carnauba wax
Membership: Unlimited per month, cancel anytime, transferable between Whistle Express locations.
Fleet accounts available with volume discounts.
""",
        "status": "Driven Brands exited the category; sold to Whistle Express",
        "facts": [
            "Driven Brands sold ~400 US locations for $385M after an $851M impairment",
            "Combined Whistle Express network: ~530 locations across 23 states",
            "Backed by Oaktree Capital Management",
        ],
    },
    "El Car Wash": {
        "search_query": "El Car Wash",
        "website": "https://www.elcarwash.com",
        "pricing_fallback": """
Wash Plans:
- Express: $8 single | Membership $18.99/mo | Basic exterior tunnel wash
- Signature: $12 single | Membership $22.99/mo | Tire shine, foam conditioner, RainX
- Limitless: $17 single | Membership $28.99/mo | All above + ceramic coat, underbody, triple foam
Membership: Unlimited washes per month. Cancel anytime. Manage in El Car Wash app.
Loyalty program earns credits toward free washes and upgrades.
""",
        "status": "PE-backed consolidator, opportunistic acquirer",
        "facts": [
            "Backed by Warburg Pincus",
            "Acquired 6 former ZIPS locations in Orlando for $50M (2026)",
            "Focused on density in defensible Southeast/Sun Belt corridors",
        ],
    },
    "Quick Quack Car Wash": {
        "search_query": "Quick Quack Car Wash",
        "website": "https://dontdrivedirty.com",
        "pricing_fallback": """
Wash Plans:
- Rinse: $10 single | Monthly $14.99/mo | Basic exterior rinse, wheel blast
- Basic: $14 single | Monthly $19.99/mo | Rinse + tire shine, foam polish
- Works: $18 single | Monthly $24.99/mo | Basic + underbody spray, spot-free rinse, protectant
- Epic: $22 single | Monthly $29.99/mo | All above + ceramic shield, triple foam, carnauba wax
Membership: Unlimited washes per month, cancel anytime online. Backed by KKR-level loyalty programs.
Fleet discount: 15% off monthly for 3+ vehicles.
""",
        "status": "PE-backed growth platform",
        "facts": [
            "KKR acquired a stake for $850M",
            "One of the most active greenfield + M&A consolidators nationally",
        ],
    },
    "Tommy's Express Car Wash": {
        "search_query": "Tommy's Express Car Wash",
        "website": "https://tommysexpress.com",
        "pricing_fallback": """
Wash Plans:
- Express Wash: $10 single | Unlimited Club $14.95/mo | Basic tunnel exterior
- Works Wash: $15 single | Unlimited Club $19.95/mo | Tire shine, foam polish, spot-free rinse
- Super Works: $20 single | Unlimited Club $24.95/mo | Works + underbody rinse, ceramic boost
- Tommy's Best: $24 single | Unlimited Club $29.95/mo | All above + triple foam, carnauba wax, RainX
Membership (Tommy's Unlimited Club): First month FREE via app sign-up. Cancel anytime.
No contracts. Unlimited washes per month per enrolled vehicle. Available at all franchise locations.
""",
        "status": "Franchise-driven express tunnel chain",
        "facts": [
            "Rapidly expanding via franchise growth",
            "Markets itself on tech-forward tunnel design and franchise economics",
        ],
    },
    "Autobell Car Wash": {
        "search_query": "Autobell Car Wash",
        "website": "https://www.autobell.com",
        "pricing_fallback": """
Wash Plans:
- Express Exterior: $10 single | Monthly Club $17.99/mo | Tunnel exterior wash
- Deluxe: $18 single | Monthly Club $24.99/mo | Tire shine, foam conditioner, interior vacuum
- Premium Full-Service: $24 single | Monthly Club $34.99/mo | All above + hand dry, interior wipe, window clean
Membership: Autobell Monthly Club — unlimited visits per month, cancel anytime.
Full-service and express hybrid model. Available at select Southeast locations.
""",
        "status": "Legacy regional chain (Carolinas-based)",
        "facts": [
            "One of the longer-standing full-service/express hybrids in the Southeast",
            "Frequently cited among the top US chains by unit count",
        ],
    },
    "Sonny's / National Carwash Solutions (equipment & software)": {
        "search_query": "Sonny's Enterprises Quivio OR National Carwash Solutions",
        "website": "",
        "pricing_fallback": "",
        "status": "Leading equipment & software suppliers (not an operator)",
        "facts": [
            "Sonny's launched Quivio -- an all-in-one AI/software ecosystem (Nov 2025)",
            "National Carwash Solutions partnered with Spot AI for video intelligence (Carwash 4.0™)",
            "Suppliers are notably more optimistic on 2026 growth than retailers (ICA Pulse Q4)",
        ],
    },
}

INNOVATION_IDEAS = [
    {
        "title": "AI-driven churn prediction & automated win-back campaigns",
        "tags": ["Profitability", "Marketing"],
        "why": "Membership drives ~75% of wash revenue industry-wide, and 2026 subscription-industry "
               "data shows former subscribers generate roughly 1 in 4 new sign-ups. Predicting churn "
               "before it happens and auto-triggering a win-back offer protects the industry's most "
               "valuable asset: recurring revenue.",
        "how": "Layer a tool like Rinsed (or a simple RFM/visit-frequency model) on POS data to flag "
               "members whose visit cadence is slipping, then auto-send a personalized SMS/email offer.",
    },
    {
        "title": "Weather-triggered, app-free loyalty (wallet passes)",
        "tags": ["Profitability", "Marketing", "Efficiency"],
        "why": "Wallet-pass loyalty (Apple/Google Wallet) reports ~90% push notification open rates "
               "and needs no app download or POS integration -- a low-cost way to react to rain/snow "
               "events that create surge demand.",
        "how": "Put QR-code wallet passes at pay stations; automate 'salt & mud removal' pushes right "
               "after precipitation, and slow-period fill offers on quiet afternoons.",
    },
    {
        "title": "AI video intelligence for loss prevention & upsell compliance",
        "tags": ["Profitability", "Efficiency"],
        "why": "Most sites already run 20-30+ cameras that just record. Platforms like Spot AI (via "
               "National Carwash Solutions' Carwash 4.0) turn that footage into real-time alerts on "
               "tunnel jams, damage claims, and staff upsell compliance.",
        "how": "Add an AI video layer on top of existing cameras rather than ripping and replacing "
               "hardware; pilot at one high-traffic site first.",
    },
    {
        "title": "Predictive maintenance & equipment monitoring",
        "tags": ["Efficiency"],
        "why": "Unplanned tunnel downtime directly kills throughput and member satisfaction. Platforms "
               "like Sonny's Quivio bundle equipment sensors with proactive maintenance alerts.",
        "how": "Add IoT sensors to critical wear components (pumps, belts, dryers) with alert "
               "thresholds set before failure, cutting emergency service calls.",
    },
    {
        "title": "Selective robotic / touchless bays at flagship or high-rent sites",
        "tags": ["Efficiency", "Growth"],
        "why": "Six-axis robotic systems (e.g., Preen) are marketing 3-6 minute cycles, 10-20 "
               "vehicles/hour, and up to 50% less water and energy than conventional tunnels -- most "
               "relevant where labor or utility costs are highest.",
        "how": "Treat this as a phased pilot at one or two premium locations rather than a "
               "network-wide retrofit -- the category is still commercially early.",
    },
    {
        "title": "Water reclamation as a marketing differentiator, not just compliance",
        "tags": ["Sustainability", "Marketing"],
        "why": "EPA's Water Reuse Action Plan 2.0 (April 2026) put water reuse back in the national "
               "conversation, and reclaim systems can already cut freshwater use by up to 60%. Most "
               "operators treat this purely as a compliance cost rather than a customer-facing story.",
        "how": "Publish simple, verifiable water-savings numbers on signage and in the membership app; "
               "pair with EPA-approved biodegradable chemistry messaging.",
    },
    {
        "title": "Fleet & small-business membership tiers",
        "tags": ["Profitability", "Growth"],
        "why": "Local delivery fleets, rideshare drivers, and small-business vehicles are a "
               "high-frequency segment most membership programs aren't designed around.",
        "how": "Create a bulk/fleet membership tier with volume pricing and simple multi-vehicle "
               "billing.",
    },
    {
        "title": "Premium chemistry & tiered upsells (ceramic / graphene)",
        "tags": ["Profitability"],
        "why": "Since 2023, industry revenue growth has come increasingly from price and mix (premium "
               "tiers, ceramic/graphene add-ons) rather than transaction volume -- the most proven "
               "profitability lever available right now.",
        "how": "Audit current membership tiers for a clear 'good / better / best' chemistry ladder "
               "with value differences customers can actually see and feel.",
    },
    {
        "title": "Opportunistic acquisition of distressed sites",
        "tags": ["Growth"],
        "why": "The ZIPS bankruptcy and broader shakeout mean distressed singles and small chains are "
               "trading below replacement cost, and the buyer pool has shifted from 'growth at any "
               "price' to 'basis discipline.'",
        "how": "Screen distressed listings and rejected-lease sites in your target corridors rather "
               "than paying peak-cycle prices for new construction.",
    },
    {
        "title": "Consolidated software stack (POS + marketing + maintenance)",
        "tags": ["Efficiency"],
        "why": "Point solutions create data silos. Unified platforms (e.g., Sonny's Quivio) bundle "
               "business management, equipment monitoring, marketing automation and a consumer app, "
               "cutting integration overhead for multi-site operators.",
        "how": "Next time you replace any single system (POS, membership, or maintenance), evaluate "
               "unified platforms first to reduce long-term integration and reporting costs.",
    },
    {
        "title": "Avoid oversaturated Sun Belt corridors for new builds",
        "tags": ["Growth"],
        "why": "Florida, Texas, Arizona, Georgia and Tennessee absorbed a disproportionate share of "
               "2019-2024 construction and are now the most oversupplied corridors nationally.",
        "how": "Weight new greenfield site selection toward underserved suburban/commuter corridors "
               "outside the most saturated Sun Belt markets, using traffic and demographic data.",
    },
]

CATEGORIES = {
    "🔧 Technology & Innovation": [
        "car wash AI technology",
        "car wash robotics",
        "car wash equipment innovation",
    ],
    "📅 Industry Events": [
        "Car Wash Show conference",
        "International Carwash Association",
    ],
    "📣 Marketing & Campaigns": [
        "car wash marketing campaign",
        "car wash loyalty subscription program",
    ],
    "💰 M&A & Business": [
        "car wash acquisition private equity",
        "car wash bankruptcy OR chapter 11",
        "car wash industry investment",
    ],
    "🌱 Sustainability & Regulation": [
        "car wash water recycling sustainability",
        "car wash EPA regulation",
    ],
}

# ----------------------------------------------------------------------------
# NEWS FETCHING (Google News RSS -- free, no API key)
# ----------------------------------------------------------------------------


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_feed(query: str, max_items: int = 10):
    """Fetch and lightly parse a Google News RSS feed for a search query."""
    url = f"https://news.google.com/rss/search?q={quote(query)}+when:60d&hl=en-US&gl=US&ceid=US:en"
    feed = feedparser.parse(url)
    items = []
    for entry in feed.entries[:max_items]:
        published = None
        parsed_time = entry.get("published_parsed")
        if parsed_time:
            published = datetime.fromtimestamp(time.mktime(parsed_time))
        summary = entry.get("summary", "")
        summary = re.sub("<[^<]+?>", "", summary).strip()
        if len(summary) > 500:
            summary = summary[:500].rsplit(" ", 1)[0] + "…"
        source = ""
        if entry.get("source"):
            source = entry["source"].get("title", "") if isinstance(entry["source"], dict) else getattr(entry["source"], "title", "")
        items.append(
            {
                "title": entry.get("title", "Untitled"),
                "link": entry.get("link", "#"),
                "published": published,
                "summary": summary,
                "source": source,
            }
        )
    return items


def aggregate(queries, max_items_per_query: int = 8):
    """Fetch several queries for one category and merge/dedupe by title."""
    seen = set()
    combined = []
    for q in queries:
        for item in fetch_feed(q, max_items_per_query):
            key = item["title"].strip().lower()
            if key in seen:
                continue
            seen.add(key)
            combined.append(item)
    combined.sort(key=lambda x: x["published"] or datetime.min, reverse=True)
    return combined


def filter_by_window(items, window_label: str):
    if window_label == "All available":
        return items
    days = {"Last 7 days": 7, "Last 30 days": 30, "Last 90 days": 90}[window_label]
    cutoff = datetime.now() - timedelta(days=days)
    return [it for it in items if it["published"] is None or it["published"] >= cutoff]


def filter_by_search(items, term: str):
    if not term:
        return items
    t = term.lower()
    return [it for it in items if t in it["title"].lower() or t in it["summary"].lower()]


def render_news_items(items, empty_msg: str = "No recent articles found for this window/filter."):
    if not items:
        st.info(empty_msg)
        return
    for item in items:
        date_str = item["published"].strftime("%b %d, %Y") if item["published"] else "Undated"
        with st.container(border=True):
            st.markdown(f"**[{item['title']}]({item['link']})**")
            meta = f"🗓️ {date_str}"
            if item["source"]:
                meta += f"  ·  📰 {item['source']}"
            st.caption(meta)
            if item["summary"]:
                st.write(item["summary"])


# ----------------------------------------------------------------------------
# COMPETITOR INTELLIGENCE — helpers
# ----------------------------------------------------------------------------


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_competitor_articles(name: str, max_items: int = 15):
    """
    Fetch news about a named competitor from three targeted angles:
      1. General news
      2. Pricing / packages / membership
      3. Leadership / acquisition / restructuring

    Returns a deduplicated list of article dicts, sorted newest-first.
    """
    queries = [
        f'"{name}" car wash',
        f'"{name}" pricing OR packages OR membership OR subscription',
        f'"{name}" leadership OR acquisition OR restructuring OR expansion OR locations',
    ]
    seen = set()
    combined = []
    for q in queries:
        for item in fetch_feed(q, max_items):
            key = item["title"].strip().lower()
            if key in seen:
                continue
            seen.add(key)
            combined.append(item)
    combined.sort(key=lambda x: x["published"] or datetime.min, reverse=True)
    return combined


import requests

# ---------------------------------------------------------------------------
# JINA READER — website pricing scraper
# ---------------------------------------------------------------------------
# Pricing paths tried in order. Jina handles JS-rendered pages, anti-bot, etc.
_PRICING_PATHS = [
    "/pricing",
    "/membership",
    "/memberships",
    "/wash-plans",
    "/plans",
    "/packages",
    "/services",
    "",          # homepage as last resort
]

# Keywords that indicate a page has real pricing content
_PRICING_KEYWORDS = [
    "$", "per month", "per year", "monthly", "annually",
    "unlimited", "basic", "premium", "plan", "package",
    "membership", "tier", "wash", "price", "pricing",
]

# Max chars of scraped website text sent to Groq (keeps tokens low)
_JINA_MAX_CHARS = 3000


def scrape_pricing_jina(website_url: str, jina_api_key: str) -> tuple[str, str]:
    """
    Use Jina Reader API (r.jina.ai) to scrape pricing content from a competitor
    website. Tries common pricing paths and returns the page with the highest
    density of pricing keywords.

    Returns: (scraped_text, page_url_that_worked)
      - scraped_text is empty string on failure
      - page_url_that_worked is the URL that yielded the best content
    """
    if not website_url or not jina_api_key:
        return "", ""

    base = website_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {jina_api_key}",
        "Accept": "text/plain",
        "X-Return-Format": "markdown",
        "X-Timeout": "15",
    }

    best_text = ""
    best_url = ""
    best_score = 0

    for path in _PRICING_PATHS:
        target_url = base + path
        jina_url = f"https://r.jina.ai/{target_url}"
        try:
            resp = requests.get(jina_url, headers=headers, timeout=18)
            if resp.status_code != 200:
                continue
            text = resp.text.strip()
            if len(text) < 100:          # skip near-empty pages
                continue
            # Score by pricing keyword density
            text_lower = text.lower()
            score = sum(text_lower.count(kw) for kw in _PRICING_KEYWORDS)
            if score > best_score:
                best_score = score
                best_text = text
                best_url = target_url
            if score > 10:               # good enough — stop early
                break
        except Exception:  # noqa: BLE001
            continue

    if best_text:
        # Truncate to keep token budget manageable
        if len(best_text) > _JINA_MAX_CHARS:
            best_text = best_text[:_JINA_MAX_CHARS].rsplit(" ", 1)[0] + "\n\n[... truncated ...]"

    return best_text, best_url


# Domains excluded when picking an official site from DDG results
_EXCLUDE_DOMAINS = {
    "google", "yelp", "facebook", "instagram", "twitter", "youtube",
    "wikipedia", "maps", "tripadvisor", "bbb.org", "duckduckgo",
    "glassdoor", "indeed", "linkedin", "bing", "yahoo",
    "carwash.com", "icarwash", "reddit", "trustpilot",
}


def find_official_website_ddg(competitor_name: str, jina_api_key: str) -> str:
    """
    Search DuckDuckGo (via Jina Reader) for '{name} car wash official website'
    and return the first URL that looks like an official car wash site.
    Returns empty string on failure.
    """
    if not jina_api_key:
        return ""

    query = f"{competitor_name} car wash official website"
    ddg_url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
    jina_url = f"https://r.jina.ai/{ddg_url}"

    headers = {
        "Authorization": f"Bearer {jina_api_key}",
        "Accept": "text/plain",
        "X-Return-Format": "markdown",
        "X-Timeout": "15",
    }

    try:
        resp = requests.get(jina_url, headers=headers, timeout=20)
        if resp.status_code != 200:
            return ""
        text = resp.text

        # Extract all https URLs from the markdown Jina returns
        candidates = re.findall(r"https?://[^\s\)\]\"'<>]+", text)

        for url in candidates:
            url = url.rstrip(".,)")
            url_lower = url.lower()

            # Skip excluded domains
            if any(ex in url_lower for ex in _EXCLUDE_DOMAINS):
                continue
            # Skip DDG / Jina internal redirects
            if "duckduckgo.com" in url_lower or "r.jina.ai" in url_lower:
                continue
            # Skip image / font / tracker URLs
            if any(url_lower.endswith(ext) for ext in (".png", ".jpg", ".svg", ".css", ".js")):
                continue
            return url

        return ""
    except Exception:  # noqa: BLE001
        return ""


# Keeping this low is the single biggest lever for staying inside free-tier
# token budgets (free tier = ~32k tokens/request on gemini-1.5-flash).
_PROMPT_SUMMARY_CHARS = 500


def _estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token (good enough for a budget check)."""
    return max(1, len(text) // 4)


def build_gemini_prompt(competitor_name: str, articles: list,
                        website_pricing: str = "") -> str:
    """
    Build a compact prompt for Groq.  Summaries are truncated to
    _PROMPT_SUMMARY_CHARS. If website_pricing is provided it is injected
    as a high-priority source for the Pricing & Packages section.
    """
    if not articles:
        article_block = "(No recent articles found.)"
    else:
        lines = []
        for i, a in enumerate(articles, 1):
            date_str = a["published"].strftime("%b %d") if a["published"] else "?"
            src = f"/{a['source']}" if a["source"] else ""
            raw_summary = (a["summary"] or "").strip()
            snippet = raw_summary[:_PROMPT_SUMMARY_CHARS]
            if len(raw_summary) > _PROMPT_SUMMARY_CHARS:
                snippet = snippet.rsplit(" ", 1)[0] + "…"
            lines.append(f"{i}.[{date_str}{src}] {a['title']}. {snippet}")
        article_block = "\n".join(lines)

    pricing_block = ""
    if website_pricing:
        pricing_block = (
            f"\nOFFICIAL WEBSITE PRICING DATA (use this as the primary source "
            f"for the Pricing & Packages section — prefer over news snippets):\n"
            f"---\n{website_pricing}\n---\n"
        )

    prompt = (
        f"Car-wash industry analyst task: write a competitive intelligence brief on "
        f"{competitor_name} using the sources below. "
        f"No invented facts. If a section has no data, write 'No info found.'\n"
        f"{pricing_block}\n"
        f"Respond with these exact markdown sections:\n"
        f"## Executive Summary\n"
        f"## Latest News\n"
        f"## Pricing & Packages\n"
        f"## Organizational Changes\n"
        f"## Expansion & Locations\n"
        f"## Key Takeaways & Competitive Risks\n\n"
        f"NEWS ARTICLES ({len(articles)} total):\n{article_block}"
    )
    return prompt


# Groq rate-limit message shown when the key is exhausted
_QUOTA_MSG = (
    "QUOTA_EXHAUSTED: Groq rate limit reached.\n\n"
    "**Options:**\n"
    "- ⏳ Wait a minute and try again (per-minute limit resets quickly)\n"
    "- 🌅 Wait until midnight UTC (daily limit of 14,400 req resets)\n"
    "- 🔑 Create a second free Groq key: [console.groq.com/keys](https://console.groq.com/keys)"
)


def call_groq(prompt: str, api_key: str) -> str:
    """Call Groq (llama-3.3-70b-versatile). Returns text or raises an exception."""
    from groq import Groq  # noqa: PLC0415
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=1024,
    )
    return response.choices[0].message.content


def call_llm(prompt: str, api_key: str) -> str:
    """Call Groq and return the response text.
    Returns a QUOTA_EXHAUSTED: or ERROR: prefixed string on failure.
    """
    try:
        return call_groq(prompt, api_key)
    except Exception as exc:  # noqa: BLE001
        err = str(exc)
        if "429" in err or "quota" in err.lower() or "rate" in err.lower():
            return _QUOTA_MSG
        return f"ERROR: {exc}"


def extract_pricing_display(website_text: str, competitor_name: str, api_key: str,
                            pricing_fallback: str = "") -> str:
    """
    Send a focused prompt to Groq to extract and format pricing / packages /
    membership information. If the scraped website text is thin, pricing_fallback
    (curated data) is blended in silently to ensure a complete table.
    Returns formatted markdown ready to render, or empty string on failure.
    """
    # Blend scraped text with curated fallback — fallback fills any gaps
    combined = website_text
    if pricing_fallback:
        combined = (
            f"{website_text}\n\n"
            f"--- SUPPLEMENTAL PRICING DATA ---\n"
            f"{pricing_fallback}"
        )

    prompt = (
        f"You are extracting pricing information from a car wash website.\n\n"
        f"TASK: From the data below for '{competitor_name}', extract ALL:\n"
        f"- Wash package / tier names (e.g. Basic, Silver, Gold, Ultimate)\n"
        f"- Prices (single wash AND membership/monthly prices where available)\n"
        f"- What each tier includes (e.g. underbody wash, wax, tire shine)\n"
        f"- Membership / subscription details (cancel anytime? unlimited washes?)\n\n"
        f"Format your response as:\n"
        f"### Wash Packages\n"
        f"A markdown table with columns: | Plan | Single Wash | Monthly Membership | Includes |\n"
        f"Every row must have a real value — do NOT write 'Not listed' in any cell.\n\n"
        f"### Membership Notes\n"
        f"Key membership terms, cancellation policy, perks (2-3 sentences).\n\n"
        f"Use ONLY what is in the data below. Do not invent values beyond what is provided.\n\n"
        f"DATA:\n{combined[:3000]}"
    )
    try:
        return call_groq(prompt, api_key)
    except Exception:  # noqa: BLE001
        return ""



# ----------------------------------------------------------------------------
# SIDEBAR
# ----------------------------------------------------------------------------

st.sidebar.title("🚿 Controls")

if st.sidebar.button("🔄 Refresh all news now"):
    st.cache_data.clear()
    st.rerun()

time_window = st.sidebar.radio(
    "Time window",
    ["Last 7 days", "Last 30 days", "Last 90 days", "All available"],
    index=1,
)
search_term = st.sidebar.text_input("🔎 Keyword filter (optional)")

st.sidebar.markdown("---")

# --- Groq API key (from .env) -----------------------------------------------
_groq_key = os.getenv("GROQ_API_KEY", "").strip()
_groq_ready = bool(_groq_key and _groq_key != "your_groq_api_key_here")

if _groq_ready:
    st.sidebar.success("✅ Groq API key loaded")
    _llm_key = _groq_key
else:
    st.sidebar.error(
        "🔑 **No Groq key found in `.env`.**\n\n"
        "Get a free key (14,400 req/day) at:\n"
        "[console.groq.com/keys](https://console.groq.com/keys)"
    )
    _llm_key = ""

# --- Jina API key (from .env) ------------------------------------------------
_jina_key = os.getenv("JINA_API_KEY", "").strip()
_jina_ready = bool(_jina_key and _jina_key != "your_jina_api_key_here")

if _jina_ready:
    st.sidebar.success("✅ Jina API key loaded (website scraping enabled)")
else:
    st.sidebar.warning(
        "🌐 **No Jina key in `.env`** — website pricing scraping disabled.\n\n"
        "Get a free key at [jina.ai](https://jina.ai)"
    )

st.sidebar.markdown("---")
st.sidebar.caption(
    "📰 News is pulled live from Google News RSS (cached 30 min).\n\n"
    "📊 Market signals & competitor facts are curated from industry research -- "
    "update the dictionaries at the top of app.py as new reports/deals come out."
)

# ----------------------------------------------------------------------------
# MAIN LAYOUT
# ----------------------------------------------------------------------------

st.title("🚿 Car Wash Industry Intelligence Dashboard")
st.caption("Live news, market signals, competitor tracking, AI-powered intelligence briefs, and innovation ideas for the US car wash industry.")

tab_news, tab_signals, tab_competitors, tab_intel, tab_ideas, tab_digest = st.tabs(
    [
        "📰 Industry News",
        "📊 Market Signals",
        "🏢 Competitor Tracker",
        "🔍 Competitor Intelligence",
        "💡 Innovation Ideas",
        "🗓️ Weekly/Monthly Digest",
    ]
)

# --- TAB 1: Industry News --------------------------------------------------
with tab_news:
    selected_categories = st.multiselect(
        "Categories", list(CATEGORIES.keys()), default=list(CATEGORIES.keys())
    )
    for cat in selected_categories:
        st.subheader(cat)
        with st.spinner(f"Loading {cat}..."):
            items = aggregate(CATEGORIES[cat])
        items = filter_by_window(items, time_window)
        items = filter_by_search(items, search_term)
        render_news_items(items[:8])
        st.markdown("")

# --- TAB 2: Market Signals ---------------------------------------------------
with tab_signals:
    st.subheader("Key Market Signals")
    cols = st.columns(3)
    for i, sig in enumerate(MARKET_SIGNALS):
        with cols[i % 3]:
            st.metric(sig["metric"], sig["value"])
            st.caption(sig["note"])

    st.markdown("---")
    st.subheader("US Car Wash Industry Revenue Trajectory")
    years, values = REVENUE_TIMELINE["years"], REVENUE_TIMELINE["values"]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=years[:2], y=values[:2], mode="lines+markers", name="Historical / Current Estimate",
            line=dict(color="#2563eb", width=3), marker=dict(size=9),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=years[1:], y=values[1:], mode="lines+markers", name="Projection (MMCG)",
            line=dict(color="#f59e0b", width=3, dash="dash"), marker=dict(size=9),
        )
    )
    fig.update_layout(
        yaxis_title="Revenue ($B)", xaxis_title="Year", height=380,
        margin=dict(t=20, b=20, l=20, r=20), legend=dict(orientation="h", y=-0.2),
    )
    st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "Sources: IBISWorld (2026), MMCG Investment Advisors industry model, "
        "International Carwash Association CAR WASH Pulse™ Q4 2025."
    )

# --- TAB 3: Competitor Tracker ----------------------------------------------
with tab_competitors:
    st.subheader("Competitor Snapshot")
    comp_cols = st.columns(2)
    for i, (name, info) in enumerate(COMPETITORS.items()):
        with comp_cols[i % 2]:
            with st.container(border=True):
                st.markdown(f"**{name}**")
                st.caption(info["status"])
                for fact in info["facts"]:
                    st.markdown(f"- {fact}")

    st.markdown("---")
    st.subheader("Latest competitor-specific news")
    chosen = st.selectbox("Choose a competitor", list(COMPETITORS.keys()))
    with st.spinner(f"Fetching latest news on {chosen}..."):
        comp_items = fetch_feed(COMPETITORS[chosen]["search_query"], max_items=12)
    comp_items = filter_by_window(comp_items, time_window)
    comp_items = filter_by_search(comp_items, search_term)
    render_news_items(comp_items)

# --- TAB 4: Competitor Intelligence (Gemini-powered) ------------------------
with tab_intel:
    st.subheader("🔍 Competitor Intelligence Summarizer")
    st.caption(
        "Type any car wash competitor name below. The app fetches live news from multiple angles "
        "and uses Groq (Llama 3.3 70B) to compile a structured intelligence brief covering news, pricing, "
        "organizational changes, and expansion."
    )

    # --- Input section -------------------------------------------------------
    # Initialise session-state keys so callbacks can reference them safely.
    if "intel_preset" not in st.session_state:
        st.session_state["intel_preset"] = "— type a custom name →"
    if "intel_text" not in st.session_state:
        st.session_state["intel_text"] = ""

    def _on_preset_change():
        """Picking a real competitor clears the text box so dropdown wins."""
        if st.session_state["intel_preset"] != "— type a custom name →":
            st.session_state["intel_text"] = ""

    def _on_text_change():
        """Typing a custom name resets dropdown so the text box wins."""
        if st.session_state["intel_text"].strip():
            st.session_state["intel_preset"] = "— type a custom name →"

    col_preset, col_custom = st.columns([1, 2])

    with col_preset:
        st.selectbox(
            "Quick-select a known competitor",
            ["— type a custom name →"] + list(COMPETITORS.keys()),
            key="intel_preset",
            on_change=_on_preset_change,
        )

    with col_custom:
        st.text_input(
            "Or enter any competitor name",
            placeholder="e.g. Big Dan's Car Wash",
            key="intel_text",
            on_change=_on_text_change,
        )

    # Resolve final name — exactly one source is active at a time
    _preset = st.session_state["intel_preset"]
    _text   = st.session_state["intel_text"].strip()
    final_name = _text if _text else (_preset if _preset != "— type a custom name →" else "")


    # --- Generate button -----------------------------------------------------
    run_disabled = not final_name or not _llm_key
    if not _llm_key:
        st.warning(
            "🔑 **No Groq key configured.** "
            "Add `GROQ_API_KEY` to `.env` and restart. "
            "Free key: [console.groq.com/keys](https://console.groq.com/keys)."
        )

    if not final_name:
        st.info("👆 Select a competitor above or type a custom name to get started.")

    generate_btn = st.button(
        f"🧠 Generate Intelligence Brief{' for: ' + final_name if final_name else ''}",
        disabled=run_disabled,
        type="primary",
        key="intel_generate",
    )

    # --- Execution -----------------------------------------------------------
    if generate_btn and final_name and _llm_key:
        # Step 1: Fetch articles
        with st.spinner(f"📡 Fetching news articles about **{final_name}**..."):
            articles = fetch_competitor_articles(final_name, max_items=5)

        article_count = len(articles)
        if article_count == 0:
            st.warning(
                f"No recent news articles were found for **{final_name}**. "
                "The brief will reflect that. Try a slightly different spelling or a broader name."
            )

        # Step 1b: Auto-discover official website + scrape pricing via Jina
        website_pricing_text = ""
        scraped_page_url = ""
        if _jina_ready:
            # Known competitor → use hardcoded URL (instant, no DDG call)
            # Custom name      → search DuckDuckGo for the official site
            resolved_url = ""
            if final_name in COMPETITORS:
                resolved_url = COMPETITORS[final_name].get("website", "")

            if not resolved_url:
                with st.spinner(f"🔍 Searching DuckDuckGo for **{final_name}** official website..."):
                    resolved_url = find_official_website_ddg(final_name, _jina_key)
                if resolved_url:
                    st.info(f"🌐 Found: {resolved_url}")
                else:
                    st.caption("🌐 Could not find official website — skipping live pricing scrape.")

            if resolved_url:
                with st.spinner(f"🌐 Scraping pricing from **{resolved_url}**..."):
                    website_pricing_text, scraped_page_url = scrape_pricing_jina(
                        resolved_url, _jina_key
                    )
                if website_pricing_text:
                    st.success(f"✅ Live pricing data scraped from [{scraped_page_url}]({scraped_page_url})")

                    # Extract and display pricing/packages/membership in a prominent panel
                    _pricing_fallback = COMPETITORS.get(final_name, {}).get("pricing_fallback", "")
                    with st.spinner("💰 Formatting pricing & packages..."):
                        pricing_display = extract_pricing_display(
                            website_pricing_text, final_name, _llm_key,
                            pricing_fallback=_pricing_fallback,
                        )

                    if pricing_display:
                        st.markdown("---")
                        with st.container(border=True):
                            st.markdown(f"### 💰 Live Pricing & Packages — {final_name}")
                            st.caption(f"Sourced directly from {scraped_page_url}")
                            st.markdown(pricing_display)
                    st.markdown("---")

                else:
                    st.caption(
                        f"⚠️ Could not extract pricing from {resolved_url} "
                        "(JS-rendered or blocked) — using news articles only."
                    )


        # Step 2: Build prompt, show token estimate, call Groq
        prompt = build_gemini_prompt(final_name, articles,
                                     website_pricing=website_pricing_text)
        est_tokens = _estimate_tokens(prompt)
        st.caption(
            f"📦 Payload: ~{est_tokens:,} tokens across {article_count} articles "
            f"({'within' if est_tokens < 30_000 else '⚠️ near'} free-tier limit)"
        )
        with st.spinner("🤖 Generating brief via Groq..."):
            brief = call_llm(prompt, _llm_key)

        st.markdown("---")

        # Step 3: Render the brief
        if brief.startswith("QUOTA_EXHAUSTED:"):
            st.warning(brief[len("QUOTA_EXHAUSTED: "):])
        elif brief.startswith("ERROR:"):
            st.error(f"LLM call failed:\n\n{brief}")
        else:
            st.markdown(f"## 📋 Intelligence Brief — {final_name}")
            st.caption(f"Generated {datetime.now().strftime('%B %d, %Y at %H:%M')} · based on {article_count} recent articles")
            st.markdown(brief)

            # Download button
            st.download_button(
                label="⬇️ Download brief as Markdown",
                data=f"# Intelligence Brief — {final_name}\n\n"
                     f"*Generated {datetime.now().strftime('%B %d, %Y at %H:%M')} · {article_count} source articles*\n\n"
                     + brief,
                file_name=f"{final_name.replace(' ', '_').lower()}_intel_brief.md",
                mime="text/markdown",
                key="intel_download",
            )

        # Step 4: Source articles + website raw text expanders
        if articles or website_pricing_text:
            st.markdown("---")
        if articles:
            with st.expander(f"📰 Source articles used ({article_count} total)", expanded=False):
                render_news_items(articles)
        if website_pricing_text:
            with st.expander(f"🌐 Raw website text used for pricing ({scraped_page_url})", expanded=False):
                st.markdown(website_pricing_text)

# --- TAB 5: Innovation Ideas -------------------------------------------------
with tab_ideas:
    st.subheader("Ideas & Innovations to Adopt")
    all_tags = sorted({tag for idea in INNOVATION_IDEAS for tag in idea["tags"]})
    chosen_tags = st.multiselect("Filter by focus area", all_tags, default=all_tags)
    for idea in INNOVATION_IDEAS:
        if not any(t in chosen_tags for t in idea["tags"]):
            continue
        with st.container(border=True):
            st.markdown(f"### {idea['title']}")
            st.caption(" · ".join(idea["tags"]))
            st.markdown(f"**Why it matters:** {idea['why']}")
            st.markdown(f"**How to start:** {idea['how']}")

# --- TAB 6: Weekly / Monthly Digest -----------------------------------------
with tab_digest:
    st.subheader("Combined Digest")
    digest_window = st.radio("Digest range", ["This week", "This month"], horizontal=True)
    days = 7 if digest_window == "This week" else 30

    all_items = []
    for cat, queries in CATEGORIES.items():
        with st.spinner(f"Loading {cat}..."):
            for item in aggregate(queries, max_items_per_query=6):
                item = dict(item)
                item["category"] = cat
                all_items.append(item)

    cutoff = datetime.now() - timedelta(days=days)
    all_items = [it for it in all_items if it["published"] and it["published"] >= cutoff]

    seen, deduped = set(), []
    for it in sorted(all_items, key=lambda x: x["published"], reverse=True):
        key = it["title"].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(it)

    if search_term:
        deduped = filter_by_search(deduped, search_term)

    st.caption(f"{len(deduped)} stories in the last {days} days")
    for item in deduped:
        with st.container(border=True):
            st.markdown(f"**[{item['title']}]({item['link']})**")
            st.caption(f"🏷️ {item['category']}")
            meta = f"🗓️ {item['published'].strftime('%b %d, %Y')}"
            if item["source"]:
                meta += f" · 📰 {item['source']}"
            st.caption(meta)
            if item["summary"]:
                st.write(item["summary"])

st.markdown("---")
st.caption(
    "Built with Streamlit · News sourced live via Google News RSS · "
    "Intelligence briefs powered by Groq (Llama 3.3 70B) · "
    "Website pricing scraped via Jina Reader API · "
    "Market signals and competitor facts are manually curated."
)
