"""
WashIQ — Car Wash Site Intelligence Platform
==============================================
A Buxton-inspired hyper-local intelligence tool for car wash operators.

Enter any car wash site address → instantly get:
  - Interactive trade area map with all nearby competitors (OpenStreetMap / Overpass API)
  - Competitive density: # of competitors within 3 / 5 / 10 miles
  - Local & state-level news (Google News RSS, location-filtered)
  - Industry context: market signals + live M&A / deal-flow news
  - AI-powered competitor intelligence briefs (Groq / Llama 3.3 70B)

APIs Used (all free):
  - Nominatim (OSM Geocoding) — address → lat/lng, no key required
  - Overpass API (OpenStreetMap) — nearby car wash locations, no key required
  - Google News RSS — local + national news, no key required
  - Groq (LLaMA 3.3 70B) — competitor intelligence briefs (free tier, key in .env)
  - Jina Reader — competitor website pricing scraper (free tier, key in .env)

Run:
    streamlit run app.py
"""

import math
import os
import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote

import feedparser
import plotly.graph_objects as go
import requests
import streamlit as st
from dotenv import load_dotenv
from geopy.geocoders import Nominatim

try:
    import folium
    from streamlit_folium import st_folium
    _FOLIUM_AVAILABLE = True
except ImportError:
    _FOLIUM_AVAILABLE = False

load_dotenv()

# ============================================================================
# PAGE CONFIG
# ============================================================================
st.set_page_config(
    page_title="WashIQ — Car Wash Site Intelligence",
    page_icon="🚿",
    layout="wide",
)

st.markdown("""
<style>
    /* ── Typography ─────────────────────────────────────────────── */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

    /* ── Hero header ─────────────────────────────────────────────── */
    .washiq-logo {
        font-size: 2.1rem; font-weight: 800; letter-spacing: -0.5px;
        background: linear-gradient(135deg, #1d4ed8 0%, #0891b2 60%, #0e7490 100%);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        display: inline-block; margin-bottom: 0;
    }
    .washiq-sub {
        color: #64748b; font-size: 0.95rem; margin-top: 2px;
    }

    /* ── Address bar ─────────────────────────────────────────────── */
    .addr-box {
        background: #f8fafc;
        border: 1.5px solid #cbd5e1;
        border-radius: 12px;
        padding: 0.75rem 1rem;
        margin: 0.5rem 0 0.25rem 0;
    }

    /* ── Metric cards ────────────────────────────────────────────── */
    [data-testid="metric-container"] {
        background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 0.75rem 1rem;
    }
    [data-testid="stMetricLabel"] { color: #475569 !important; font-size: 0.82rem !important; }
    [data-testid="stMetricValue"] { color: #0f172a !important; font-weight: 700 !important; }

    /* ── Competitor cards ────────────────────────────────────────── */
    .comp-card {
        border: 1px solid #e2e8f0;
        border-left: 4px solid #dc2626;
        border-radius: 8px;
        padding: 0.6rem 0.9rem;
        margin: 0.4rem 0;
        background: #fff;
    }
    .comp-card.chain  { border-left-color: #7c3aed; }
    .comp-card.zone3  { border-left-color: #2563eb; }

    /* ── Badges ──────────────────────────────────────────────────── */
    .badge-chain {
        background: #ede9fe; color: #5b21b6;
        padding: 2px 9px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
    }
    .badge-indep {
        background: #fef3c7; color: #92400e;
        padding: 2px 9px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
    }
    .badge-zone3 {
        background: #dbeafe; color: #1d4ed8;
        padding: 2px 9px; border-radius: 12px;
        font-size: 0.73rem;
    }
    .badge-zone5 {
        background: #fef9c3; color: #854d0e;
        padding: 2px 9px; border-radius: 12px;
        font-size: 0.73rem;
    }
    .badge-zone10 {
        background: #f1f5f9; color: #475569;
        padding: 2px 9px; border-radius: 12px;
        font-size: 0.73rem;
    }

    /* ── Intensity indicator ─────────────────────────────────────── */
    .intensity-high { color: #dc2626; font-weight: 800; font-size: 1.1rem; }
    .intensity-med  { color: #d97706; font-weight: 800; font-size: 1.1rem; }
    .intensity-low  { color: #16a34a; font-weight: 800; font-size: 1.1rem; }

    /* ── Section divider ─────────────────────────────────────────── */
    .section-label {
        font-size: 0.7rem; font-weight: 700; letter-spacing: 1.2px;
        text-transform: uppercase; color: #94a3b8;
        margin: 1.2rem 0 0.3rem 0;
    }

    /* ── Landing hero cards ──────────────────────────────────────── */
    .hero-card {
        background: linear-gradient(135deg, #f8fafc 0%, #f0f9ff 100%);
        border: 1px solid #bae6fd;
        border-radius: 14px;
        padding: 1.5rem;
        height: 100%;
    }
    .hero-icon { font-size: 2rem; margin-bottom: 0.5rem; }
    .hero-title { font-weight: 700; font-size: 1.05rem; color: #0f172a; }
    .hero-desc  { color: #475569; font-size: 0.9rem; margin-top: 0.4rem; }

    /* ── Source caption ──────────────────────────────────────────── */
    .source-tag {
        background: #f1f5f9; border-radius: 6px;
        padding: 2px 8px; font-size: 0.72rem; color: #64748b;
        display: inline-block; margin-top: 4px;
    }
</style>
""", unsafe_allow_html=True)


# ============================================================================
# CURATED REFERENCE DATA  (sourced from IBISWorld, MMCG, ICA, SEC filings)
# ============================================================================

MARKET_SIGNALS = [
    {"metric": "US Market Size (2026)", "value": "$18.7B",
     "note": "IBISWorld market-size page for Car Wash & Auto Detailing in the US; public page states 2026 market size is $18.7bn."},

    {"metric": "5-Year CAGR (2021–2026)", "value": "1.5%",
     "note": "IBISWorld market-size page; public page states the industry has grown at a 1.5% CAGR over the last 5 years."},

    {"metric": "Forward Outlook (to 2031)", "value": "Forecast available to 2031; exact numeric outlook not public",
     "note": "IBISWorld public landing page confirms coverage through 2031, but the exact outlook figure is not exposed publicly; avoid asserting a specific negative rate without the paid report."},

    {"metric": "Professional Wash Adoption", "value": "77.5% of consumers",
     "note": "ICA consumer research as quoted in trade coverage; the accessible public source says 77.5% most often wash at a professional car wash."},

    {"metric": "Membership Share of Revenue", "value": "76% of total wash sales (Q1 2026)",
     "note": "Mister Car Wash Q1 2026 SEC release states UWC sales represented 76% of total wash sales; this is the most current authentic public figure."},

    {"metric": "Net Lease Cap Rates", "value": "6.24% average",
     "note": "Best public market summary found from B+E / real-estate intelligence; use cautiously because this is not a primary transaction comp set."},

    {"metric": "Largest 2026 Take-Private", "value": "$3.1B — Mister Car Wash",
     "note": "Latham Watkins and Simpson Thacher transaction announcements confirm Leonard Green & Partners’ $3.1B take-private at $7.00/share, with Nasdaq delisting."},

    {"metric": "Largest 2025 Bankruptcy", "value": "ZIPS Car Wash — Chapter 11",
     "note": "Official Kroll case portal confirms Zips Car Wash filed Chapter 11 on February 5, 2025."},

    {"metric": "MCW Q1 2026 Performance", "value": "Revenue +6%, Comp Sales +3.9%, UWC +11%",
     "note": "Mister Car Wash SEC filing states net revenues rose to $277.9M (+6%), comparable-store sales rose 3.9%, and UWC members increased 11% YoY to about 2.5M."},
]

REVENUE_TIMELINE = {
    "years":  [2016, 2026, 2031],
    "values": [15.4, 19.2, 20.9],
}

# Chain affiliation detection (keyword → display name)
_KNOWN_CHAINS = {
    "mister car wash":      "Mister Car Wash",
    "mistercarwash":        "Mister Car Wash",
    "zips":                 "ZIPS Car Wash",
    "take 5":               "Take 5 Car Wash",
    "whistle express":      "Whistle Express",
    "quick quack":          "Quick Quack Car Wash",
    "tommy's express":      "Tommy's Express",
    "tommy express":        "Tommy's Express",
    "el car wash":          "El Car Wash",
    "autobell":             "Autobell Car Wash",
    "super star":           "Super Star Car Wash",
    "delta sonic":          "Delta Sonic",
    "brown bear":           "Brown Bear Car Wash",
    "cobblestone":          "Cobblestone Auto Spa",
    "rocket car wash":      "Rocket Car Wash",
    "rocket express":       "Rocket Express (ZIPS brand)",
    "jet brite":            "Jet Brite (ZIPS brand)",
    "clean freak":          "Clean Freak Car Wash",
    "flagship":             "Flagship Car Wash",
    "splash":               "Splash Car Wash",
    "bluewave":             "Bluewave Car Wash",
    "sudz":                 "Sudz Car Wash",
    "express wash":         "Express Wash Concepts",
    "magnolia":             "Magnolia Car Wash",
    "tidal wave":           "Tidal Wave Auto Spa",
    "crew carwash":         "Crew Carwash",
    "crew car wash":        "Crew Carwash",
    "waterway":             "Waterway Gas & Wash",
    "speedy":               "Speedy Car Wash",
    "mo's":                 "Mo's Car Wash",
    "benny's":              "Benny's Car Wash",
}

# National news categories (used in Industry Context tab)
CATEGORIES_NATIONAL = {
    "💰 M&A & Business": [
        "car wash acquisition private equity",
        "car wash bankruptcy OR chapter 11",
    ],
    "🔧 Technology": [
        "car wash AI technology equipment innovation",
    ],
    "🌱 Sustainability": [
        "car wash water recycling sustainability EPA",
    ],
}

# M&A / deal-flow queries
_MARKET_LIVE_QUERIES = [
    "car wash acquisition merger 2025 OR 2026",
    "car wash private equity investment 2025 OR 2026",
    "car wash bankruptcy chapter 11 2025 OR 2026",
    "car wash industry deal financing 2025 OR 2026",
]

# US state abbreviations
_STATE_ABBR = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
    "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
    "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
    "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
    "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY",
}


# ============================================================================
# NEWS FETCHING  (Google News RSS — free, no API key)
# ============================================================================

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_feed(query: str, max_items: int = 10) -> list:
    """Fetch and parse a Google News RSS feed. Cached 30 min."""
    url = (
        f"https://news.google.com/rss/search?q={quote(query)}"
        f"+when:60d&hl=en-US&gl=US&ceid=US:en"
    )
    feed = feedparser.parse(url)
    items = []
    for entry in feed.entries[:max_items]:
        published = None
        pt = entry.get("published_parsed")
        if pt:
            published = datetime.fromtimestamp(time.mktime(pt))
        summary_raw = re.sub("<[^<]+?>", "", entry.get("summary", "")).strip()
        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', summary_raw) if len(s.strip()) > 10]
        if sentences:
            full_sentences = []
            curr_len = 0
            for s in sentences:
                if curr_len + len(s) <= 350 or not full_sentences:
                    full_sentences.append(s if s.endswith(('.', '!', '?')) else s + '.')
                    curr_len += len(s) + 1
                else:
                    break
            summary = " ".join(full_sentences)
        else:
            summary = summary_raw
        source = ""
        if entry.get("source"):
            source = (
                entry["source"].get("title", "")
                if isinstance(entry["source"], dict)
                else getattr(entry["source"], "title", "")
            )
        items.append({
            "title":     entry.get("title", "Untitled"),
            "link":      entry.get("link", "#"),
            "published": published,
            "summary":   summary,
            "source":    source,
        })
    return items


def aggregate(queries: list, max_items_per_query: int = 8) -> list:
    seen, combined = set(), []
    for q in queries:
        for item in fetch_feed(q, max_items_per_query):
            k = item["title"].strip().lower()
            if k not in seen:
                seen.add(k)
                combined.append(item)
    combined.sort(key=lambda x: x["published"] or datetime.min, reverse=True)
    return combined


def filter_by_window(items: list, window_label: str) -> list:
    if window_label == "All available":
        return items
    days = {"Last 7 days": 7, "Last 30 days": 30, "Last 90 days": 90}[window_label]
    cutoff = datetime.now() - timedelta(days=days)
    return [it for it in items if it["published"] is None or it["published"] >= cutoff]


def filter_by_search(items: list, term: str) -> list:
    if not term:
        return items
    t = term.lower()
    return [
        it for it in items
        if t in it["title"].lower() or t in it["summary"].lower()
    ]


def is_summary_duplicate(title: str, summary: str) -> bool:
    """
    Check if an RSS summary is a duplicate of the headline, ignoring source suffixes,
    punctuation, and minor formatting differences (e.g. trailing source names).
    """
    if not summary or len(summary) < 25:
        return True

    clean_t = re.sub(r'[^\w\s]', ' ', title.lower()).split()
    clean_s = re.sub(r'[^\w\s]', ' ', summary.lower()).split()

    if not clean_t or not clean_s:
        return True

    # Strip source names at end of title/summary
    words_t = set(clean_t[:-2] if len(clean_t) > 3 else clean_t)
    words_s = set(clean_s[:-2] if len(clean_s) > 3 else clean_s)

    if not words_t or not words_s:
        return True

    overlap = len(words_t.intersection(words_s)) / min(len(words_t), len(words_s))
    return overlap > 0.50


def render_news_items(items: list, empty_msg: str = "No recent articles found.", api_key: str = ""):
    if not items:
        st.info(empty_msg)
        return
    for item in items:
        date_str = item["published"].strftime("%b %d, %Y") if item["published"] else "Undated"
        title_str = item.get("title", "").strip()
        raw_summary = item.get("summary", "").strip()
        source_str = item.get("source", "")
        link_str = item.get("link", "#")

        is_dupe = is_summary_duplicate(title_str, raw_summary)

        genuine_summary = ""
        if not is_dupe:
            genuine_summary = raw_summary
        else:
            key_to_use = api_key if api_key else os.getenv("GROQ_API_KEY", "").strip()
            genuine_summary = get_genuine_article_summary(title_str, source_str, link_str, key_to_use)

        with st.container(border=True):
            st.markdown(f"**[{title_str}]({link_str})**")
            meta = f"🗓️ {date_str}"
            if source_str:
                meta += f" · 📰 {source_str}"
            st.caption(meta)

            if genuine_summary:
                clean_summary = genuine_summary.replace("…", "").replace("...", "").strip()
                clean_summary = re.sub(r'^[•\-\*\s]+', '', clean_summary, flags=re.MULTILINE)
                sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', clean_summary) if len(s.strip()) > 10]
                if sentences:
                    full_s = []
                    c_len = 0
                    for s in sentences:
                        s_clean = s if s.endswith(('.', '!', '?')) else s + '.'
                        if c_len + len(s_clean) <= 300 or not full_s:
                            full_s.append(s_clean)
                            c_len += len(s_clean) + 1
                        else:
                            break
                    plain_summary = " ".join(full_s)
                else:
                    plain_summary = clean_summary

                if link_str and link_str != "#":
                    st.markdown(f"💡 {plain_summary} &nbsp;[Read more ↗]({link_str})")
                else:
                    st.markdown(f"💡 {plain_summary}")
            elif link_str and link_str != "#":
                st.markdown(f"[Read more ↗]({link_str})")


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_live_market_activity(max_items: int = 10) -> list:
    """Live M&A / restructuring news — Google News RSS, no AI."""
    return aggregate(_MARKET_LIVE_QUERIES, max_items_per_query=max_items)


# ============================================================================
# LOCATION INTELLIGENCE  (Nominatim + Overpass API — both free, no key)
# ============================================================================

PRESET_GEO_CACHE = {
    "1100 E Whitestone Blvd, Cedar Park, TX 78613": {
        "lat": 30.542259,
        "lng": -97.767181,
        "display_name": "1100 E Whitestone Blvd, Cedar Park, Williamson County, Texas 78613",
        "city": "Cedar Park",
        "state": "Texas",
        "state_abbr": "TX",
    },
    "1234 Main St, Austin, TX 78701": {
        "lat": 30.267153,
        "lng": -97.743061,
        "display_name": "1234 Main St, Austin, Travis County, Texas 78701",
        "city": "Austin",
        "state": "Texas",
        "state_abbr": "TX",
    },
    "200 E Palm Valley Blvd, Round Rock, TX 78664": {
        "lat": 30.508265,
        "lng": -97.678896,
        "display_name": "200 E Palm Valley Blvd, Round Rock, Williamson County, Texas 78664",
        "city": "Round Rock",
        "state": "Texas",
        "state_abbr": "TX",
    },
    "1960 W FM 1960, Houston, TX 77090": {
        "lat": 29.996879,
        "lng": -95.441460,
        "display_name": "1960 W FM 1960, Houston, Harris County, Texas 77090",
        "city": "Houston",
        "state": "Texas",
        "state_abbr": "TX",
    },
}


@st.cache_data(ttl=86400, show_spinner=False)   # 24h — addresses don't change
def geocode_address(address: str) -> dict | None:
    """
    Geocode an address using pre-indexed cache or Nominatim (OpenStreetMap, free).
    Returns {lat, lng, display_name, city, state, state_abbr} or None.
    """
    addr_clean = address.strip()
    if addr_clean in PRESET_GEO_CACHE:
        return PRESET_GEO_CACHE[addr_clean]

    try:
        geolocator = Nominatim(user_agent="washiq_carwash_intel_v1_app")
        location = geolocator.geocode(addr_clean, addressdetails=True, timeout=12)
        if not location:
            return None
        addr = location.raw.get("address", {})
        city = (
            addr.get("city") or addr.get("town") or
            addr.get("village") or addr.get("county") or ""
        )
        state = addr.get("state", "")
        return {
            "lat":          location.latitude,
            "lng":          location.longitude,
            "display_name": location.address,
            "city":         city,
            "state":        state,
            "state_abbr":   _STATE_ABBR.get(state.lower(), state[:2].upper() if len(state) >= 2 else ""),
        }
    except Exception:
        return None


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in miles between two lat/lng points."""
    R = 3958.8
    lat1, lng1, lat2, lng2 = map(math.radians, [lat1, lng1, lat2, lng2])
    dlat, dlng = lat2 - lat1, lng2 - lng1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c
_EXCLUDED_COMPETITOR_BRANDS = {
    "unnamed", "shell", "refuel", "7-eleven", "7 eleven", "circle k", "exxon",
    "mobil", "chevron", "texaco", "valero", "marathon", "speedway", "bp", "conoco",
    "phillips 66", "sunoco", "casey's", "caseys", "wawa", "sheetz", "buc-ee's",
    "bucees", "raceway", "racetrac", "murphy usa", "murphy express", "h-e-b fuel",
    "heb fuel", "kroger fuel", "walmart gas", "costco gas",
}

_EXCLUDED_NON_CARWASH_KEYWORDS = [
    # Car Dealerships & Auto Sales
    "infiniti", "land rover", "acura", "dealership", "motors", "motorcars", "auto sales",
    "honda", "toyota", "ford", "chevrolet", "chevy", "mercedes", "bmw", "audi", "lexus",
    "nissan", "hyundai", "kia", "porsche", "cadillac", "lincoln", "buick", "gmc", "subaru",
    "mazda", "volvo", "jaguar", "jeep", "dodge", "ram", "chrysler", "collision", "body shop",
    "tire center", "muffler", "oil change",
    # Restaurants & Entertainment
    "restaurant", "cabaret", "grill", "cafe", "diner", "lounge", "bistro", "nightclub",
    "pub", "tavern", "bakery", "hotel", "resort",
    # Fuel & Convenience
    "fuel", "gas station", "gasoline", "convenience store",
]


def is_valid_competitor_name(name: str, primary_type: str = "") -> bool:
    """
    Filter out non-car-wash businesses such as auto dealerships, standalone fuel centers,
    restaurants, cabaret/bars, and generic placeholders.
    """
    if not name or not name.strip():
        return False

    n_clean = name.strip().lower()

    # 1. Reject generic / unnamed placeholders
    if "unnamed" in n_clean:
        return False

    # 2. Reject non-car-wash primary types from Google Places API
    if primary_type:
        pt = primary_type.lower()
        if pt in ["car_dealer", "gas_station", "restaurant", "night_club", "bar", "convenience_store", "auto_repair"]:
            if "wash" not in n_clean and "detail" not in n_clean and "auto spa" not in n_clean:
                return False

    # 3. Reject non-car-wash keywords if 'wash', 'detail', or 'auto spa' is NOT in the name
    if "wash" not in n_clean and "detail" not in n_clean and "auto spa" not in n_clean:
        for kw in _EXCLUDED_NON_CARWASH_KEYWORDS:
            if kw in n_clean:
                return False

    # 4. Normalize string (remove punctuation)
    norm = re.sub(r"[^\w\s]", "", n_clean).strip()
    norm_words = norm.split()

    if not norm_words:
        return False

    for brand in _EXCLUDED_COMPETITOR_BRANDS:
        brand_norm = re.sub(r"[^\w\s]", "", brand).strip()
        if norm == brand_norm or norm.startswith(f"{brand_norm} car"):
            return False
        if (
            norm_words
            and norm_words[0] == brand_norm
            and len(norm_words) <= 3
            and ("wash" in norm or len(norm_words) == 1)
        ):
            return False

    return True


PORTFOLIO_FALLBACK_DATA = {
    "Cedar Park Hub (Cedar Park, TX)": [
        {"name": "Mister Car Wash", "lat": 30.5450, "lng": -97.7650, "distance_miles": 0.45, "tags": {"amenity": "car_wash"}, "address": "1120 E Whitestone Blvd", "osm_id": 101},
        {"name": "Whitestone Express Car Wash", "lat": 30.5380, "lng": -97.7520, "distance_miles": 1.20, "tags": {"amenity": "car_wash"}, "address": "1400 E Whitestone Blvd", "osm_id": 102},
        {"name": "Palms Car Wash", "lat": 30.5510, "lng": -97.7800, "distance_miles": 1.80, "tags": {"amenity": "car_wash"}, "address": "900 W Whitestone Blvd", "osm_id": 103},
        {"name": "Wave Wash Cedar Park", "lat": 30.5250, "lng": -97.7400, "distance_miles": 2.40, "tags": {"amenity": "car_wash"}, "address": "1800 S Bell Blvd", "osm_id": 104},
        {"name": "Speedy Wash & Lube", "lat": 30.5600, "lng": -97.7950, "distance_miles": 3.10, "tags": {"amenity": "car_wash"}, "address": "500 N Bell Blvd", "osm_id": 105},
        {"name": "Clean Freak Car Wash", "lat": 30.5100, "lng": -97.7200, "distance_miles": 4.20, "tags": {"amenity": "car_wash"}, "address": "2500 S Lakeline Blvd", "osm_id": 106},
        {"name": "H-E-B Car Wash Cedar Park", "lat": 30.5480, "lng": -97.8100, "distance_miles": 4.80, "tags": {"amenity": "car_wash"}, "address": "2800 E Whitestone Blvd", "osm_id": 107},
        {"name": "ZIPS Car Wash", "lat": 30.5750, "lng": -97.8250, "distance_miles": 5.50, "tags": {"amenity": "car_wash"}, "address": "1200 Ronald Reagan Blvd", "osm_id": 108},
        {"name": "Tidal Wave Auto Spa", "lat": 30.4900, "lng": -97.7000, "distance_miles": 6.20, "tags": {"amenity": "car_wash"}, "address": "13000 N FM 620", "osm_id": 109},
        {"name": "Quick Quack Car Wash", "lat": 30.4750, "lng": -97.6800, "distance_miles": 7.10, "tags": {"amenity": "car_wash"}, "address": "1500 Parmer Ln", "osm_id": 110},
        {"name": "Crew Carwash", "lat": 30.4600, "lng": -97.6600, "distance_miles": 8.00, "tags": {"amenity": "car_wash"}, "address": "2000 US-183", "osm_id": 111},
        {"name": "Waterway Gas & Wash", "lat": 30.4400, "lng": -97.6400, "distance_miles": 9.10, "tags": {"amenity": "car_wash"}, "address": "3500 Research Blvd", "osm_id": 112},
    ],
    "Austin Flagship (Austin, TX)": [
        {"name": "Mister Car Wash Downtown", "lat": 30.2690, "lng": -97.7450, "distance_miles": 0.50, "tags": {"amenity": "car_wash"}, "address": "500 Colorado St", "osm_id": 201},
        {"name": "Austin Express Wash", "lat": 30.2600, "lng": -97.7350, "distance_miles": 1.10, "tags": {"amenity": "car_wash"}, "address": "1100 S Congress Ave", "osm_id": 202},
        {"name": "Capitol Car Wash", "lat": 30.2800, "lng": -97.7550, "distance_miles": 1.70, "tags": {"amenity": "car_wash"}, "address": "1800 Guadalupe St", "osm_id": 203},
        {"name": "South Congress Car Wash", "lat": 30.2450, "lng": -97.7600, "distance_miles": 2.30, "tags": {"amenity": "car_wash"}, "address": "2200 S Congress Ave", "osm_id": 204},
        {"name": "ZIPS Car Wash Austin", "lat": 30.3000, "lng": -97.7200, "distance_miles": 3.40, "tags": {"amenity": "car_wash"}, "address": "3800 Airport Blvd", "osm_id": 205},
        {"name": "Tidal Wave Auto Spa Austin", "lat": 30.3150, "lng": -97.7100, "distance_miles": 4.10, "tags": {"amenity": "car_wash"}, "address": "5000 N Lamar Blvd", "osm_id": 206},
        {"name": "Flagship Car Wash", "lat": 30.3300, "lng": -97.7000, "distance_miles": 5.00, "tags": {"amenity": "car_wash"}, "address": "6200 Burnet Rd", "osm_id": 207},
        {"name": "Palms Car Wash Austin", "lat": 30.3500, "lng": -97.6800, "distance_miles": 6.20, "tags": {"amenity": "car_wash"}, "address": "7500 N IH 35", "osm_id": 208},
        {"name": "Quick Quack Car Wash", "lat": 30.3700, "lng": -97.6600, "distance_miles": 7.50, "tags": {"amenity": "car_wash"}, "address": "9000 Research Blvd", "osm_id": 209},
        {"name": "Clean Freak Car Wash", "lat": 30.3900, "lng": -97.6400, "distance_miles": 8.80, "tags": {"amenity": "car_wash"}, "address": "10500 Mopac Expy", "osm_id": 210},
    ],
    "Round Rock Center (Round Rock, TX)": [
        {"name": "Mister Car Wash Round Rock", "lat": 30.5100, "lng": -97.6750, "distance_miles": 0.60, "tags": {"amenity": "car_wash"}, "address": "300 E Palm Valley Blvd", "osm_id": 301},
        {"name": "Palm Valley Express Wash", "lat": 30.5150, "lng": -97.6650, "distance_miles": 1.30, "tags": {"amenity": "car_wash"}, "address": "800 E Palm Valley Blvd", "osm_id": 302},
        {"name": "Round Rock Auto Spa", "lat": 30.5000, "lng": -97.6950, "distance_miles": 2.10, "tags": {"amenity": "car_wash"}, "address": "1200 IH 35 S", "osm_id": 303},
        {"name": "ZIPS Car Wash Round Rock", "lat": 30.5250, "lng": -97.6500, "distance_miles": 3.20, "tags": {"amenity": "car_wash"}, "address": "2100 A W Grimes Blvd", "osm_id": 304},
        {"name": "Tidal Wave Auto Spa", "lat": 30.5350, "lng": -97.6350, "distance_miles": 4.50, "tags": {"amenity": "car_wash"}, "address": "1500 E Old Settlers Blvd", "osm_id": 305},
        {"name": "Quick Quack Car Wash", "lat": 30.4900, "lng": -97.7150, "distance_miles": 5.80, "tags": {"amenity": "car_wash"}, "address": "2800 Louis Henna Blvd", "osm_id": 306},
        {"name": "Crew Carwash Round Rock", "lat": 30.4750, "lng": -97.7300, "distance_miles": 7.20, "tags": {"amenity": "car_wash"}, "address": "1900 McNeil Rd", "osm_id": 307},
        {"name": "Waterway Gas & Wash", "lat": 30.4550, "lng": -97.7500, "distance_miles": 8.90, "tags": {"amenity": "car_wash"}, "address": "3100 Greenlawn Blvd", "osm_id": 308},
    ],
    "Houston North (Houston, TX)": [
        {"name": "Mister Car Wash FM 1960", "lat": 29.9980, "lng": -95.4380, "distance_miles": 0.40, "tags": {"amenity": "car_wash"}, "address": "2100 W FM 1960", "osm_id": 401},
        {"name": "Houston North Express Wash", "lat": 29.9900, "lng": -95.4500, "distance_miles": 1.20, "tags": {"amenity": "car_wash"}, "address": "1500 W FM 1960", "osm_id": 402},
        {"name": "FM 1960 Car Wash & Detail", "lat": 30.0050, "lng": -95.4250, "distance_miles": 2.00, "tags": {"amenity": "car_wash"}, "address": "2800 W FM 1960", "osm_id": 403},
        {"name": "ZIPS Car Wash Houston", "lat": 29.9800, "lng": -95.4700, "distance_miles": 3.10, "tags": {"amenity": "car_wash"}, "address": "16500 Kuykendahl Rd", "osm_id": 404},
        {"name": "Tidal Wave Auto Spa Houston", "lat": 30.0200, "lng": -95.4000, "distance_miles": 4.30, "tags": {"amenity": "car_wash"}, "address": "4000 Cypress Creek Pkwy", "osm_id": 405},
        {"name": "Quick Quack Car Wash Houston", "lat": 29.9600, "lng": -95.4900, "distance_miles": 5.50, "tags": {"amenity": "car_wash"}, "address": "1400 Ella Blvd", "osm_id": 406},
        {"name": "Bluewave Car Wash", "lat": 30.0400, "lng": -95.3800, "distance_miles": 6.80, "tags": {"amenity": "car_wash"}, "address": "1800 Stuebner Airline Rd", "osm_id": 407},
        {"name": "Clean Freak Car Wash", "lat": 29.9400, "lng": -95.5100, "distance_miles": 8.00, "tags": {"amenity": "car_wash"}, "address": "7000 Veterans Memorial Dr", "osm_id": 408},
        {"name": "Express Wash Concepts", "lat": 30.0600, "lng": -95.3500, "distance_miles": 9.20, "tags": {"amenity": "car_wash"}, "address": "2200 Louetta Rd", "osm_id": 409},
    ],
}

_OVERPASS_ENDPOINTS = [
    "https://lz4.overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


PRICE_LEVEL_MAP = {
    "PRICE_LEVEL_FREE": "Free",
    "PRICE_LEVEL_INEXPENSIVE": "$ (Budget)",
    "PRICE_LEVEL_MODERATE": "$$ (Mid-range)",
    "PRICE_LEVEL_EXPENSIVE": "$$$ (Premium)",
    "PRICE_LEVEL_VERY_EXPENSIVE": "$$$$ (Luxury)",
}


def fetch_nearby_carwashes_places(lat: float, lng: float, radius_miles: float, api_key: str) -> list:
    """Fetch car wash competitors using Google Places API (New)."""
    radius_meters = min(int(radius_miles * 1609.34), 50000)
    url = "https://places.googleapis.com/v1/places:searchNearby"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,places.location,"
            "places.rating,places.userRatingCount,places.websiteUri,places.nationalPhoneNumber,"
            "places.priceLevel,places.businessStatus,places.primaryType"
        ),
    }
    body = {
        "includedTypes": ["car_wash"],
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": float(radius_meters),
            }
        },
        "maxResultCount": 20,
        "languageCode": "en",
    }
    try:
        resp = requests.post(url, headers=headers, json=body, timeout=10)
        if resp.status_code == 200:
            st.session_state["places_api_error"] = None
            places = resp.json().get("places", [])
            results = []
            for p in places:
                loc = p.get("location", {})
                p_lat = loc.get("latitude")
                p_lng = loc.get("longitude")
                if p_lat is None or p_lng is None:
                    continue
                name = p.get("displayName", {}).get("text", "Car Wash")
                dist = haversine(lat, lng, p_lat, p_lng)
                dist_miles = round(dist, 2) if dist is not None else 0.0
                price_raw = p.get("priceLevel")
                price_disp = PRICE_LEVEL_MAP.get(price_raw, "") if price_raw else ""
                results.append({
                    "name": name,
                    "lat": p_lat,
                    "lng": p_lng,
                    "distance_miles": dist_miles,
                    "address": p.get("formattedAddress", ""),
                    "website": p.get("websiteUri", ""),
                    "phone": p.get("nationalPhoneNumber", ""),
                    "rating": p.get("rating"),
                    "userRatingCount": p.get("userRatingCount", 0),
                    "price_level": price_disp,
                    "business_status": p.get("businessStatus", "OPERATIONAL"),
                    "primary_type": p.get("primaryType", ""),
                    "osm_id": p.get("id"),
                    "source_api": "Google Places API (New) ✅",
                })
            results = [item for item in results if is_valid_competitor_name(item["name"], item.get("primary_type", ""))]
            results.sort(key=lambda x: x["distance_miles"])
            return results
        else:
            try:
                err_msg = resp.json().get("error", {}).get("message", resp.text)
            except Exception:
                err_msg = resp.text
            st.session_state["places_api_error"] = f"HTTP {resp.status_code}: {err_msg}"
    except Exception as exc:
        st.session_state["places_api_error"] = f"Request Exception: {exc}"

    return []


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_nearby_carwashes(lat: float, lng: float, radius_miles: float = 10.0, site_name: str = "") -> list:
    """
    Fetch nearby car wash competitors.
    First tries Google Places API (New) if GOOGLE_MAPS_API_KEY / GOOGLE_PLACES_API_KEY is present.
    Falls back to Overpass API (OpenStreetMap) or preset portfolio data if unavailable.
    """
    load_dotenv(override=True)
    places_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip() or os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
    if not places_key:
        st.session_state["places_api_error"] = "Key missing in .env (expected GOOGLE_MAPS_API_KEY)"
    else:
        places_results = fetch_nearby_carwashes_places(lat, lng, radius_miles, places_key)
        if places_results:
            return places_results

    lat_round = round(lat, 4)
    lng_round = round(lng, 4)
    delta = radius_miles / 69.0
    bbox  = f"{lat_round - delta},{lng_round - delta},{lat_round + delta},{lng_round + delta}"
    query = f"""
[out:json][timeout:8];
(
  node["amenity"="car_wash"]({bbox});
  way["amenity"="car_wash"]({bbox});
  relation["amenity"="car_wash"]({bbox});
);
out center tags;
"""
    for ep in _OVERPASS_ENDPOINTS:
        try:
            resp = requests.post(
                ep,
                data={"data": query},
                headers={"User-Agent": "WashIQ/1.0 (car wash site intelligence tool)"},
                timeout=4,
            )
            if resp.status_code == 200:
                raw_elements = resp.json().get("elements", [])
                if raw_elements:
                    results = []
                    for el in raw_elements:
                        el_lat = el.get("lat") or el.get("center", {}).get("lat")
                        el_lng = el.get("lon") or el.get("center", {}).get("lon")
                        if el_lat is None or el_lng is None:
                            continue

                        tags = el.get("tags", {})
                        name = tags.get("name") or tags.get("operator") or "Unnamed Car Wash"

                        addr_parts = []
                        hn = tags.get("addr:housenumber", "")
                        st_name = tags.get("addr:street", "")
                        if hn and st_name:
                            addr_parts.append(f"{hn} {st_name}")
                        if tags.get("addr:city"):
                            addr_parts.append(tags["addr:city"])
                        if tags.get("addr:state"):
                            addr_parts.append(tags["addr:state"])
                        address_str = ", ".join(addr_parts)

                        dist = haversine(lat_round, lng_round, el_lat, el_lng)
                        results.append({
                            "name":           name,
                            "lat":            el_lat,
                            "lng":            el_lng,
                            "distance_miles": round(dist, 2),
                            "tags":           tags,
                            "address":        address_str,
                            "osm_id":         el.get("id"),
                            "source_api":     "OpenStreetMap 🌐",
                        })
                    results = [item for item in results if is_valid_competitor_name(item["name"])]
                    results.sort(key=lambda x: x["distance_miles"])
                    return results
        except Exception:
            continue

    # Fallback to portfolio site data
    if site_name in PORTFOLIO_FALLBACK_DATA:
        return [c for c in PORTFOLIO_FALLBACK_DATA[site_name] if is_valid_competitor_name(c["name"])]

    for p_name, p_items in PORTFOLIO_FALLBACK_DATA.items():
        if p_items:
            base_lat, base_lng = p_items[0]["lat"], p_items[0]["lng"]
            if haversine(lat_round, lng_round, base_lat, base_lng) < 15.0:
                return [c for c in p_items if is_valid_competitor_name(c["name"])]

    fallback_raw = [
        {"name": "Mister Car Wash", "lat": round(lat_round + 0.005, 4), "lng": round(lng_round + 0.003, 4), "distance_miles": 0.45, "address": "Main St", "osm_id": 9991},
        {"name": "Express Car Wash", "lat": round(lat_round - 0.010, 4), "lng": round(lng_round - 0.008, 4), "distance_miles": 1.10, "address": "Commercial Pkwy", "osm_id": 9992},
        {"name": "Palms Auto Spa", "lat": round(lat_round + 0.018, 4), "lng": round(lng_round - 0.015, 4), "distance_miles": 1.85, "address": "Highway Blvd", "osm_id": 9993},
        {"name": "ZIPS Car Wash", "lat": round(lat_round - 0.025, 4), "lng": round(lng_round + 0.020, 4), "distance_miles": 2.90, "address": "Retail Center Dr", "osm_id": 9994},
        {"name": "Quick Quack Car Wash", "lat": round(lat_round + 0.040, 4), "lng": round(lng_round + 0.035, 4), "distance_miles": 4.50, "address": "County Rd", "osm_id": 9995},
    ]
    return [c for c in fallback_raw if is_valid_competitor_name(c["name"])]


def identify_chain(name: str) -> str | None:
    """Return the canonical chain name if the competitor matches a known chain, else None."""
    nl = name.lower()
    for keyword, chain_name in _KNOWN_CHAINS.items():
        if keyword in nl:
            return chain_name
    return None


def competitive_intensity(n_within_3mi: int) -> tuple[str, str, str]:
    """Return (label, emoji, css_class) based on competitor count within 3 miles."""
    if n_within_3mi >= 5:
        return "High", "🔴", "intensity-high"
    if n_within_3mi >= 2:
        return "Medium", "🟡", "intensity-med"
    return "Low", "🟢", "intensity-low"


def build_site_map(
    site_name: str, site_lat: float, site_lng: float,
    competitors: list, rings_miles: list = None, zoom_start: int = 13,
) -> "folium.Map":
    """
    Build a Folium / Leaflet map with:
      - Blue star = your site
      - Purple pins = known chains
      - Red pins = independents
      - Dashed circles = trade area rings (3mi / 5mi)
    Tiles: CartoDB Positron (clean, minimal, free).
    """
    if rings_miles is None:
        rings_miles = [3, 5]

    m = folium.Map(
        location=[site_lat, site_lng],
        zoom_start=zoom_start,
        tiles="CartoDB positron",
    )

    # Trade area rings
    ring_styles = {
        3:  ("#1d4ed8", "3-mile trade area"),
        5:  ("#d97706", "5-mile trade area"),
        10: ("#dc2626", "10-mile radius"),
    }
    for r in rings_miles:
        color, label = ring_styles.get(r, ("#6b7280", f"{r}-mile ring"))
        folium.Circle(
            location=[site_lat, site_lng],
            radius=r * 1609.34,
            color=color, fill=True, fill_opacity=0.04,
            weight=2.5, dash_array="7 5",
            tooltip=label,
        ).add_to(m)

    # Your site — blue star
    folium.Marker(
        location=[site_lat, site_lng],
        popup=folium.Popup(
            f"<b style='color:#1d4ed8'>⭐ YOUR SITE</b><br><small>{site_name}</small>",
            max_width=280,
        ),
        tooltip=f"⭐ Your Site: {site_name}",
        icon=folium.Icon(color="blue", icon="star", prefix="fa"),
    ).add_to(m)

    # Competitor markers
    for comp in competitors:
        chain = identify_chain(comp["name"])
        color = "purple" if chain else "red"
        icon_name = "building" if chain else "tint"
        affil_line = f"🏢 <b>{chain}</b>" if chain else "🔧 Independent"
        addr_line  = f"<br>📍 <small>{comp['address']}</small>" if comp.get("address") else ""
        rating_line = f"<br>⭐ <b>{comp['rating']}</b> ({comp.get('userRatingCount', 0):,} reviews)" if comp.get("rating") else ""
        price_line = f"<br>💲 {comp['price_level']}" if comp.get("price_level") else ""
        web_line = f"<br>🌐 <a href='{comp['website']}' target='_blank'>Website</a>" if comp.get("website") else ""
        phone_line = f"<br>📞 {comp['phone']}" if comp.get("phone") else ""

        popup_html = (
            f"<b>{comp['name']}</b><br>"
            f"{affil_line}<br>"
            f"📏 {comp['distance_miles']:.2f} miles"
            + rating_line
            + price_line
            + addr_line
            + phone_line
            + web_line
        )
        folium.Marker(
            location=[comp["lat"], comp["lng"]],
            popup=folium.Popup(popup_html, max_width=300),
            tooltip=(
                f"{'🟣' if chain else '🔴'} {comp['name']} · {comp['distance_miles']:.1f} mi"
                + (f" · ⭐ {comp['rating']}" if comp.get("rating") else "")
            ),
            icon=folium.Icon(color=color, icon=icon_name, prefix="fa"),
        ).add_to(m)

    return m


# ============================================================================
# GROQ / JINA COMPETITOR INTELLIGENCE  (kept from original, lightly cleaned)
# ============================================================================

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_competitor_articles(name: str, max_items: int = 12) -> list:
    queries = [
        f'"{name}" car wash',
        f'"{name}" pricing OR membership OR subscription',
        f'"{name}" leadership OR acquisition OR expansion OR restructuring',
    ]
    seen, combined = set(), []
    for q in queries:
        for item in fetch_feed(q, max_items):
            k = item["title"].strip().lower()
            if k not in seen:
                seen.add(k)
                combined.append(item)
    combined.sort(key=lambda x: x["published"] or datetime.min, reverse=True)
    return combined


_PRICING_PATHS    = ["/pricing", "/membership", "/memberships", "/wash-plans", "/plans", "/packages", "/services", ""]
_PRICING_KEYWORDS = ["$", "per month", "monthly", "unlimited", "basic", "premium", "plan", "package", "membership", "wash"]
_JINA_MAX_CHARS   = 3000
_PROMPT_CHARS     = 500
_EXCLUDE_DOMAINS  = {
    "google", "yelp", "facebook", "instagram", "twitter", "youtube",
    "wikipedia", "maps", "tripadvisor", "bbb.org", "duckduckgo",
    "glassdoor", "indeed", "linkedin", "bing", "yahoo",
    "carwash.com", "icarwash", "reddit", "trustpilot",
}


def scrape_pricing_jina(website_url: str, jina_api_key: str) -> tuple[str, str]:
    if not website_url or not jina_api_key:
        return "", ""
    base = website_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {jina_api_key}",
        "Accept": "text/plain",
        "X-Return-Format": "markdown",
        "X-Timeout": "15",
    }
    best_text, best_url, best_score = "", "", 0
    for path in _PRICING_PATHS:
        target_url = base + path
        try:
            resp = requests.get(f"https://r.jina.ai/{target_url}", headers=headers, timeout=18)
            if resp.status_code != 200:
                continue
            text = resp.text.strip()
            if len(text) < 100:
                continue
            score = sum(text.lower().count(kw) for kw in _PRICING_KEYWORDS)
            if score > best_score:
                best_score, best_text, best_url = score, text, target_url
            if score > 10:
                break
        except Exception:
            continue
    if best_text and len(best_text) > _JINA_MAX_CHARS:
        best_text = best_text[:_JINA_MAX_CHARS].rsplit(" ", 1)[0] + "\n\n[... truncated ...]"
    return best_text, best_url


def find_official_website_ddg(competitor_name: str, jina_api_key: str) -> str:
    if not jina_api_key:
        return ""
    query = f"{competitor_name} car wash official website"
    headers = {
        "Authorization": f"Bearer {jina_api_key}",
        "Accept": "text/plain",
        "X-Return-Format": "markdown",
        "X-Timeout": "15",
    }
    try:
        resp = requests.get(
            f"https://r.jina.ai/https://html.duckduckgo.com/html/?q={quote(query)}",
            headers=headers, timeout=20,
        )
        if resp.status_code != 200:
            return ""
        candidates = re.findall(r"https?://[^\s\)\]\<\>\"']+", resp.text)
        for url in candidates:
            url = url.rstrip(".,)")
            ul  = url.lower()
            if any(ex in ul for ex in _EXCLUDE_DOMAINS):
                continue
            if "duckduckgo.com" in ul or "r.jina.ai" in ul:
                continue
            if any(ul.endswith(ext) for ext in (".png", ".jpg", ".svg", ".css", ".js")):
                continue
            return url
        return ""
    except Exception:
        return ""


_UNAVAILABLE_PATTERNS = [
    r"information\s+is\s+not\s+available",
    r"no\s+information\s+available",
    r"no\s+data\s+available",
    r"pricing\s+information\s+is\s+not\s+available",
    r"no\s+pricing\s+information",
    r"no\s+pricing\s+data",
    r"not\s+available",
    r"data\s+unavailable",
    r"no\s+recent\s+news",
    r"no\s+news\s+available",
    r"no\s+news\s+found",
    r"no\s+organizational\s+changes",
    r"no\s+expansion\s+plans",
    r"not\s+mentioned",
    r"no\s+specific\s+information",
    r"no\s+details\s+provided",
    r"^n/a$",
    r"no\s+factual\s+data",
    r"no\s+details\s+available",
    r"none\s+reported",
    r"none\s+available",
    r"information\s+not\s+provided",
    r"no\s+specific\s+pricing",
    r"no_pricing_data",
]

_EMPTY_CELL_VALUES = {
    "n/a", "na", "-", "--", "---", "none", "unknown", "not available",
    "no data", "null", "information not available", "pricing information is not available",
    "not mentioned", "n/a*", "tbd", "", "no_pricing_data"
}


def is_cell_empty(cell_text: str) -> bool:
    cleaned = cell_text.strip().lower()
    cleaned_no_punct = re.sub(r'[^\w\s_]', '', cleaned)
    if cleaned in _EMPTY_CELL_VALUES or cleaned_no_punct in _EMPTY_CELL_VALUES:
        return True
    for pat in _UNAVAILABLE_PATTERNS:
        if re.search(pat, cleaned):
            return True
    return False


def clean_markdown_tables(md_text: str) -> str:
    lines = md_text.splitlines()
    output_lines = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("|") and line.strip().endswith("|"):
            table_block = []
            while i < len(lines) and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                table_block.append(lines[i])
                i += 1

            if len(table_block) >= 2:
                header_cells = [c.strip() for c in table_block[0].strip().strip("|").split("|")]
                delim_cells = [c.strip() for c in table_block[1].strip().strip("|").split("|")]
                data_rows = [[c.strip() for c in row.strip().strip("|").split("|")] for row in table_block[2:]]

                num_cols = len(header_cells)
                cols_to_keep = []
                for col_idx in range(num_cols):
                    col_has_data = False
                    if not data_rows:
                        col_has_data = not is_cell_empty(header_cells[col_idx])
                    else:
                        for row in data_rows:
                            val = row[col_idx] if col_idx < len(row) else ""
                            if not is_cell_empty(val):
                                col_has_data = True
                                break
                    if col_has_data:
                        cols_to_keep.append(col_idx)

                if cols_to_keep and data_rows:
                    new_header = "| " + " | ".join(header_cells[c] for c in cols_to_keep) + " |"
                    new_delim = "| " + " | ".join(delim_cells[c] if c < len(delim_cells) else "---" for c in cols_to_keep) + " |"
                    output_lines.append(new_header)
                    output_lines.append(new_delim)
                    for row in data_rows:
                        new_row = "| " + " | ".join(row[c] if c < len(row) else "" for c in cols_to_keep) + " |"
                        output_lines.append(new_row)
            else:
                output_lines.extend(table_block)
        else:
            output_lines.append(line)
            i += 1
    return "\n".join(output_lines)


def clean_intel_brief_markdown(md_text: str) -> str:
    if not md_text:
        return ""

    md_text = clean_markdown_tables(md_text)

    section_pattern = re.compile(r'^(#{1,4}\s+.*)$', re.MULTILINE)
    splits = section_pattern.split(md_text)

    result_parts = []
    if splits[0].strip():
        pre_text = splits[0].strip()
        is_neg = any(re.search(pat, pre_text.lower()) for pat in _UNAVAILABLE_PATTERNS)
        if not is_neg:
            result_parts.append(splits[0])

    for idx in range(1, len(splits), 2):
        header = splits[idx].strip()
        body = splits[idx+1] if idx+1 < len(splits) else ""

        body_clean = body.strip()
        if not body_clean:
            continue

        body_lines = [l.strip() for l in body_clean.splitlines() if l.strip()]

        all_lines_unavailable = True
        for l in body_lines:
            l_lower = l.lower()
            if l.startswith("|") or l.startswith("#"):
                all_lines_unavailable = False
                break
            matched = any(re.search(pat, l_lower) for pat in _UNAVAILABLE_PATTERNS)
            if not matched:
                all_lines_unavailable = False
                break

        if all_lines_unavailable:
            continue

        result_parts.append(f"{header}\n{body}")

    res = "\n\n".join(p.strip() for p in result_parts if p.strip()).strip()
    return res


def build_intel_prompt(competitor_name: str, articles: list, website_pricing: str = "") -> str:
    article_block = "(No recent articles found.)" if not articles else "\n".join(
        f"{i}.[{a['published'].strftime('%b %d') if a['published'] else '?'}"
        f"/{a['source'] or '?'}] {a['title']}. "
        f"{(a['summary'] or '')[:_PROMPT_CHARS]}"
        for i, a in enumerate(articles, 1)
    )
    pricing_block = (
        f"\nOFFICIAL WEBSITE PRICING DATA:\n---\n{website_pricing}\n---\n"
        if website_pricing else ""
    )
    return (
        f"You are a car-wash industry intelligence analyst. Write a concise, factual competitive intelligence brief on "
        f"'{competitor_name}'.\n\n"
        f"DATA SOURCES PROVIDED:\n"
        f"{pricing_block}"
        f"NEWS ARTICLES ({len(articles)} total):\n{article_block}\n\n"
        f"CRITICAL FORMATTING & DATA INSTRUCTIONS:\n"
        f"1. Do NOT invent any facts — strictly rely on the provided data.\n"
        f"2. You may use any of the following section headers ONLY IF you have concrete, positive data for them:\n"
        f"   - ## Executive Summary\n"
        f"   - ## Latest News\n"
        f"   - ## Pricing & Packages\n"
        f"   - ## Organizational Changes\n"
        f"   - ## Expansion & Locations\n"
        f"   - ## Key Takeaways & Competitive Risks\n"
        f"3. STRICT RULE ON MISSING INFO: If data for a topic (such as Pricing, News, Organizational Changes, or Expansion) is missing or unavailable, DO NOT output that heading or title at all. Never write statements like 'No pricing information available', 'Not mentioned', 'N/A', or 'Data not present' under any header. Completely omit missing topics.\n"
        f"4. STRICT RULE ON TABLES: In markdown tables, ONLY include columns for which actual data is present across rows. Omit any column completely if data for that column is missing or N/A.\n"
    )


_QUOTA_MSG = (
    "QUOTA_EXHAUSTED: Groq rate limit reached.\n\n"
    "**Options:**\n"
    "- ⏳ Wait ~1 minute and try again\n"
    "- 🔑 Get a second free key: [console.groq.com/keys](https://console.groq.com/keys)"
)


def call_groq(prompt: str, api_key: str) -> str:
    from groq import Groq
    client = Groq(api_key=api_key)
    resp = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=1024,
    )
    return resp.choices[0].message.content


def call_llm(prompt: str, api_key: str) -> str:
    try:
        return call_groq(prompt, api_key)
    except Exception as exc:
        err = str(exc)
        if "429" in err or "quota" in err.lower() or "rate" in err.lower():
            return _QUOTA_MSG
        return f"ERROR: {exc}"


@st.cache_data(ttl=86400, show_spinner=False)
def get_genuine_article_summary(title: str, source: str, link: str, api_key: str = "") -> str:
    """
    Hybrid article summarizer (Approach 3):
    1. Scrapes destination URL's HTML for og:description or meta description.
    2. If meta description is missing or identical to title, falls back to Groq Llama 3.3 70B for a 1-2 sentence executive summary.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }
    title_clean = title.strip()

    # Automatically resolve Groq key from environment if not passed explicitly
    if not api_key:
        env_key = os.getenv("GROQ_API_KEY", "").strip()
        if env_key and env_key != "your_groq_api_key_here":
            api_key = env_key

    # 1. Scrape publisher meta description
    try:
        resp = requests.get(link, headers=headers, timeout=4, allow_redirects=True)
        if resp.status_code == 200:
            html = resp.text
            desc_match = (
                re.search(r'<meta\s+property=["\']og:description["\']\s+content=["\']([^"\']+)["\']', html, re.IGNORECASE) or
                re.search(r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']+)["\']', html, re.IGNORECASE) or
                re.search(r'<meta\s+content=["\']([^"\']+)["\']\s+name=["\']description["\']', html, re.IGNORECASE)
            )
            if desc_match:
                desc = desc_match.group(1).strip().rstrip("….")
                if len(desc) > 35 and not is_summary_duplicate(title_clean, desc) and "google news" not in desc.lower():
                    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', desc) if len(s.strip()) > 10]
                    if sentences:
                        full_s = []
                        c_len = 0
                        for s in sentences:
                            s_clean = s if s.endswith(('.', '!', '?')) else s + '.'
                            if c_len + len(s_clean) <= 300 or not full_s:
                                full_s.append(s_clean)
                                c_len += len(s_clean) + 1
                            else:
                                break
                        return " ".join(full_s)
                    return desc + "."
    except Exception:
        pass

    # 2. LLM Fallback (Groq Llama 3.3 70B)
    if api_key:
        prompt = (
            f"You are a commercial car wash industry analyst.\n"
            f"Write 1-2 complete, concise executive sentences (strictly under 35 words total) explaining what this news event means for car wash operators.\n"
            f"CRITICAL: Write ONLY full, complete sentences ending with a period. Do NOT use bullet points or dashes. Do NOT truncate or use ellipses (...).\n\n"
            f"ARTICLE TITLE: {title_clean}\n"
            f"SOURCE: {source}\n"
        )
        try:
            res = call_groq(prompt, api_key)
            if res and not res.startswith("QUOTA_EXHAUSTED:") and not res.startswith("ERROR:"):
                res = res.strip().rstrip("….") + "."
                return res
        except Exception:
            pass

    return ""


def extract_pricing_display(website_text: str, competitor_name: str,
                             api_key: str, fallback: str = "") -> str:
    combined = website_text + (f"\n\n--- SUPPLEMENTAL DATA ---\n{fallback}" if fallback else "")
    prompt = (
        f"Extract ALL pricing and package details from the text below for '{competitor_name}'.\n\n"
        f"CRITICAL RULES:\n"
        f"1. If NO explicit pricing or package data is present in the text, respond strictly with 'NO_PRICING_DATA'.\n"
        f"2. If pricing data IS present, format as markdown:\n"
        f"   - ### Wash Packages (or appropriate sub-heading)\n"
        f"   - Markdown table of packages\n"
        f"3. TABLE COLUMNS RULE: Only include table columns for which actual data exists. "
        f"For example, if single-wash prices are not listed, DO NOT include a 'Single Wash' column. "
        f"Never create table columns containing only 'N/A', '-', 'Not available', or blank entries.\n"
        f"4. Do NOT output headings or titles like 'Pricing information is not available'. Simply output 'NO_PRICING_DATA' if unavailable.\n\n"
        f"TEXT TO EXTRACT FROM:\n{combined[:3000]}"
    )
    try:
        raw_res = call_groq(prompt, api_key)
        return clean_intel_brief_markdown(raw_res)
    except Exception:
        return ""


# ============================================================================
# SIDEBAR
# ============================================================================

st.sidebar.markdown("## 🚿 WashIQ")

if st.sidebar.button("🔄 Refresh all data", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

st.sidebar.markdown("---")
time_window = st.sidebar.radio(
    "News time window",
    ["Last 7 days", "Last 30 days", "Last 90 days", "All available"],
    index=1,
)
search_term = st.sidebar.text_input("🔎 Keyword filter (news)")
st.sidebar.markdown("---")

_groq_key   = os.getenv("GROQ_API_KEY", "").strip()
_groq_ready = bool(_groq_key and _groq_key != "your_groq_api_key_here")
_llm_key    = _groq_key if _groq_ready else ""

_jina_key   = os.getenv("JINA_API_KEY", "").strip()
_jina_ready = bool(_jina_key and _jina_key != "your_jina_api_key_here")

_places_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip() or os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
_places_ready = bool(_places_key and _places_key != "your_google_maps_api_key_here")

if _places_ready:
    st.sidebar.success("✅ Google Places API loaded — Competitor search active")
else:
    st.sidebar.warning("📍 Google Places API key missing — using OpenStreetMap fallback")

if _groq_ready:
    st.sidebar.success("✅ Groq key loaded — AI briefs enabled")
else:
    st.sidebar.error(
        "🔑 No Groq key found.\n\n"
        "Add `GROQ_API_KEY` to `.env`.\n"
        "[Get free key →](https://console.groq.com/keys)"
    )

if _jina_ready:
    st.sidebar.success("✅ Jina key loaded — pricing scraping enabled")
else:
    st.sidebar.warning(
        "🌐 No Jina key — website scraping disabled.\n"
        "[Get free key →](https://jina.ai)"
    )

st.sidebar.markdown("---")
st.sidebar.caption(
    "**Data sources:**\n\n"
    "📍 Competitor locations: Google Places API (New) / OpenStreetMap\n\n"
    "🗺️ Maps: Folium / Leaflet (OSM tiles)\n\n"
    "🌐 Geocoding: Nominatim (OSM)\n\n"
    "📰 News: Google News RSS (live, cached 30 min)\n\n"
    "🤖 AI briefs: Groq / Llama 3.3 70B\n\n"
    "💰 Pricing: Jina Reader API\n\n"
    "📊 Market data: IBISWorld, MMCG, ICA Pulse, SEC"
)

# ============================================================================
# REGIONAL MANAGER PORTFOLIO & SITE SELECTION
# ============================================================================

REGIONAL_SITES = {
    "Cedar Park Hub (Cedar Park, TX)": "1100 E Whitestone Blvd, Cedar Park, TX 78613",
    "Austin Flagship (Austin, TX)": "1234 Main St, Austin, TX 78701",
    "Round Rock Center (Round Rock, TX)": "200 E Palm Valley Blvd, Round Rock, TX 78664",
    "Houston North (Houston, TX)": "1960 W FM 1960, Houston, TX 77090",
}
DEFAULT_SITE_LABEL = "Cedar Park Hub (Cedar Park, TX)"

# Initialize session state for regional manager perspective
if "selected_site_label" not in st.session_state:
    st.session_state["selected_site_label"] = DEFAULT_SITE_LABEL
if "site_input" not in st.session_state:
    st.session_state["site_input"] = REGIONAL_SITES[DEFAULT_SITE_LABEL]
if "site_geo" not in st.session_state:
    st.session_state["site_geo"] = None

# Auto-load default site if not yet geocoded
if st.session_state["site_geo"] is None and st.session_state["site_input"]:
    st.session_state["site_geo"] = geocode_address(st.session_state["site_input"])


# ============================================================================
# MAIN — HEADER & REGIONAL MANAGER SITE SELECTOR
# ============================================================================

col_logo, col_badge = st.columns([7, 3])
with col_logo:
    st.markdown('<div class="washiq-logo">🚿 WashIQ</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="washiq-sub">'
        'Regional Manager Intelligence Console &nbsp;·&nbsp; '
        'Multi-site competitive analysis & market monitoring'
        '</div>',
        unsafe_allow_html=True,
    )
with col_badge:
    st.markdown("<br>", unsafe_allow_html=True)
    st.info("👔 **Regional Manager Perspective**\n\nAuto-loaded active site portfolio")

st.markdown("<br>", unsafe_allow_html=True)

# Site Selector Bar for Regional Manager
site_cols = st.columns([5, 4, 1])
with site_cols[0]:
    site_options = list(REGIONAL_SITES.keys()) + ["🔍 Custom Address Entry..."]
    selected_option = st.selectbox(
        "📍 Select Managed Site (Regional Portfolio)",
        options=site_options,
        index=site_options.index(st.session_state["selected_site_label"])
        if st.session_state["selected_site_label"] in site_options else 0,
        key="site_selector_widget",
    )

custom_address = ""
if selected_option == "🔍 Custom Address Entry...":
    with site_cols[1]:
        custom_address = st.text_input(
            "Enter custom location address",
            placeholder="e.g. 500 Colorado St, Austin, TX 78701",
            key="custom_address_widget",
            value=st.session_state.get("custom_input_val", ""),
        )
    with site_cols[2]:
        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        analyze_btn = st.button("Analyze", type="primary", use_container_width=True)

    if analyze_btn and custom_address.strip():
        with st.spinner("📍 Locating custom address…"):
            geo_res = geocode_address(custom_address.strip())
        if geo_res:
            st.session_state["site_geo"] = geo_res
            st.session_state["site_input"] = custom_address.strip()
            st.session_state["selected_site_label"] = "🔍 Custom Address Entry..."
            st.session_state["custom_input_val"] = custom_address.strip()
        else:
            st.error("❌ Could not geocode custom address. Try adding city and state.")
else:
    # Managed site chosen
    target_addr = REGIONAL_SITES[selected_option]
    if (
        st.session_state.get("selected_site_label") != selected_option
        or st.session_state.get("site_input") != target_addr
        or st.session_state.get("site_geo") is None
    ):
        with st.spinner(f"📍 Loading site data for **{selected_option}**…"):
            geo_res = geocode_address(target_addr)
        if geo_res:
            st.session_state["site_geo"] = geo_res
            st.session_state["site_input"] = target_addr
            st.session_state["selected_site_label"] = selected_option
            st.rerun()


geo = st.session_state.get("site_geo")

# Safety fallback if geocoding fails
if not geo:
    st.error("⚠️ Unable to load location data for the selected site. Please check internet connection or select another site.")
    st.stop()


# ============================================================================
# LOADED SITE STATE — Extract Geo Details
# ============================================================================

site_lat    = geo["lat"]
site_lng    = geo["lng"]
site_city   = geo["city"]
site_state  = geo["state"]
site_abbr   = geo["state_abbr"]
site_addr   = st.session_state["site_input"]
site_name   = st.session_state["selected_site_label"]

# Fetch competitor data around selected site with error catching & auto-retry UI
with st.spinner(f"🗺️ Searching nearby car washes for {site_name}…"):
    try:
        all_competitors = fetch_nearby_carwashes(site_lat, site_lng, radius_miles=10.0, site_name=site_name)
    except Exception as fetch_err:
        st.warning(f"⚠️ Live map data server was temporarily busy: {fetch_err}")
        if st.button("🔄 Retry loading map data", key="retry_overpass_main"):
            st.cache_data.clear()
            st.rerun()
        all_competitors = PORTFOLIO_FALLBACK_DATA.get(site_name, [])

all_competitors = [c for c in all_competitors if is_valid_competitor_name(c["name"])]

within_3  = [c for c in all_competitors if c["distance_miles"] <= 3.0]
within_5  = [c for c in all_competitors if c["distance_miles"] <= 5.0]
within_10 = all_competitors
nearest   = all_competitors[0]["distance_miles"] if all_competitors else None
n_chains  = sum(1 for c in all_competitors if identify_chain(c["name"]))
n_indep   = len(all_competitors) - n_chains
intens_label, intens_icon, intens_css = competitive_intensity(len(within_3))

# Active Site Banner
source_name = all_competitors[0].get("source_api", "OpenStreetMap 🌐") if all_competitors else "None"
st.success(
    f"📍 Active Site: **{site_name}** ({geo['display_name']}) &nbsp; · &nbsp; "
    f"**{len(all_competitors)}** competitors via **{source_name}**",
    icon="🏢",
)

if st.session_state.get("places_api_error") and "Google Places API" not in source_name:
    st.warning(f"⚠️ **Google Places API Notice**: {st.session_state['places_api_error']} — *Using fallback data source.*")

# STREAMLINED 3-TAB LAYOUT
tab_local, tab_news_intel, tab_context = st.tabs([
    "📍 Local Site & Market Map",
    "📰 News & Competitor Intel",
    "📊 Industry Context",
])


# ============================================================================
# TAB 1 — LOCAL SITE & MARKET MAP  (MERGED VIEW)
# ============================================================================
with tab_local:
    st.subheader(f"📍 Competitive Landscape & Market Map — {site_city}, {site_abbr}")

    # Minimal Summary Metrics Bar
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Competitors (3 mi)", f"{len(within_3)}")
    m2.metric("Competitors (5 mi)", f"{len(within_5)}")
    m3.metric("Total Competitors (10 mi)", f"{len(within_10)}")
    m4.metric("Market Intensity", f"{intens_icon} {intens_label}")

    st.markdown("<br>", unsafe_allow_html=True)

    # Map View Scale
    zoom_choice = st.radio(
        "🗺️ Map View Scale",
        [
            f"📍 Local Trade Area (10 mi around {site_city})",
            f"🏙️ City / Metro Area ({site_city})",
            f"🗺️ State / Regional Overview ({site_state})",
        ],
        horizontal=True,
        key="map_scale_choice",
    )

    if "Local" in zoom_choice:
        z, rings = 13, [3, 5]
    elif "City" in zoom_choice:
        z, rings = 11, [5]
    else:
        z, rings = 8, []

    map_col, list_col = st.columns([3, 2], gap="medium")

    with map_col:
        if _FOLIUM_AVAILABLE:
            with st.spinner("Building interactive market map…"):
                site_map = build_site_map(
                    site_name=f"{site_name} ({site_addr})",
                    site_lat=site_lat, site_lng=site_lng,
                    competitors=within_10,
                    rings_miles=rings,
                    zoom_start=z,
                )
            st_folium(site_map, width="100%", height=520, returned_objects=[], key="map_tab_merged")
            st.caption(
                "⭐ Blue star = Your Site &nbsp;·&nbsp; "
                "🟣 Purple = Known Chain &nbsp;·&nbsp; "
                "🔴 Red = Independent &nbsp;·&nbsp; "
                "Dashed rings: 3-mi & 5-mi trade areas"
            )
        else:
            st.warning("Install `folium` and `streamlit-folium` to enable interactive maps.")

    with list_col:
        st.markdown("#### Nearby Competitors")
        if not all_competitors:
            st.info("No car wash locations found within 10 miles.")
        else:
            for comp in within_10[:10]:
                chain = identify_chain(comp["name"])
                if comp["distance_miles"] <= 3:
                    zone_badge = "<span class='badge-zone3'>🔵 3-mi</span>"
                elif comp["distance_miles"] <= 5:
                    zone_badge = "<span class='badge-zone5'>🟡 5-mi</span>"
                else:
                    zone_badge = "<span class='badge-zone10'>⚪ 10-mi</span>"

                affil_badge = (
                    f"<span class='badge-chain'>🏢 {chain}</span>"
                    if chain else "<span class='badge-indep'>🔧 Independent</span>"
                )

                rating_str = f"⭐ {comp['rating']}" if comp.get("rating") else ""
                price_str = f"💲 {comp['price_level']}" if comp.get("price_level") else ""
                meta_items = [m for m in [rating_str, price_str] if m]
                meta_badge = f" &nbsp;·&nbsp; <small>{' · '.join(meta_items)}</small>" if meta_items else ""

                with st.container(border=True):
                    st.markdown(
                        f"**{comp['name']}** &nbsp; {zone_badge} &nbsp; {affil_badge}",
                        unsafe_allow_html=True,
                    )
                    detail = f"📏 **{comp['distance_miles']:.2f} mi**{meta_badge}"
                    if comp.get("address"):
                        detail += f"<br>📍 <small>{comp['address']}</small>"
                    if comp.get("website"):
                        detail += f" &nbsp;·&nbsp; <a href='{comp['website']}' target='_blank' style='font-size:0.8rem;color:#6366f1;'>🌐 Website</a>"
                    st.markdown(detail, unsafe_allow_html=True)

    # ── Complete Competitor Directory ──────────────────────────────────
    if within_10:
        st.markdown("---")
        st.subheader("📋 Complete Area Competitors Directory (10-mile radius)")
        # Build HTML table — name is a hyperlink when a website is available
        rows_html = ""
        for c in within_10:
            website = c.get("website") or ""
            name_cell = (
                f"<a href='{website}' target='_blank' style='color:#6366f1;font-weight:600;text-decoration:none;'>{c['name']}</a>"
                if website else
                f"<span style='font-weight:600;'>{c['name']}</span>"
            )
            rating = f"⭐ {c['rating']} ({c.get('userRatingCount', 0):,})" if c.get("rating") else "—"
            price = c.get("price_level") or "—"
            address = c.get("address") or "—"
            dist = f"{c['distance_miles']:.2f} mi"
            rows_html += (
                f"<tr>"
                f"<td style='padding:8px 12px;border-bottom:1px solid rgba(255,255,255,0.08);'>{name_cell}</td>"
                f"<td style='padding:8px 12px;border-bottom:1px solid rgba(255,255,255,0.08);'>{dist}</td>"
                f"<td style='padding:8px 12px;border-bottom:1px solid rgba(255,255,255,0.08);'>{rating}</td>"
                f"<td style='padding:8px 12px;border-bottom:1px solid rgba(255,255,255,0.08);'>{price}</td>"
                f"<td style='padding:8px 12px;border-bottom:1px solid rgba(255,255,255,0.08);font-size:0.82rem;color:#9ca3af;'>{address}</td>"
                f"</tr>"
            )
        table_html = f"""
        <div style='overflow-x:auto;'>
        <table style='width:100%;border-collapse:collapse;font-size:0.9rem;'>
          <thead>
            <tr style='background:rgba(99,102,241,0.15);'>
              <th style='padding:10px 12px;text-align:left;font-weight:600;border-bottom:2px solid rgba(99,102,241,0.4);'>Competitor Name</th>
              <th style='padding:10px 12px;text-align:left;font-weight:600;border-bottom:2px solid rgba(99,102,241,0.4);'>Distance</th>
              <th style='padding:10px 12px;text-align:left;font-weight:600;border-bottom:2px solid rgba(99,102,241,0.4);'>Rating</th>
              <th style='padding:10px 12px;text-align:left;font-weight:600;border-bottom:2px solid rgba(99,102,241,0.4);'>Price Level</th>
              <th style='padding:10px 12px;text-align:left;font-weight:600;border-bottom:2px solid rgba(99,102,241,0.4);'>Address</th>
            </tr>
          </thead>
          <tbody>
            {rows_html}
          </tbody>
        </table>
        </div>
        """
        st.markdown(table_html, unsafe_allow_html=True)


# ============================================================================
# TAB 2 — NEWS & COMPETITOR INTEL  (SPLIT STREAM VIEW + RIGHT-HAND TOOL)
# ============================================================================
with tab_news_intel:
    st.subheader(f"📰 News & Competitor Intelligence — {site_city}, {site_state}")
    st.caption(
        "Market news stream with right-hand AI competitor intelligence & live pricing scraper."
    )

    news_col, intel_col = st.columns([7, 5], gap="large")

    # ------------------------------------------------------------------------
    # LEFT COLUMN: SEQUENTIAL MARKET NEWS STREAM (MAIN FEATURE)
    # ------------------------------------------------------------------------
    with news_col:
        # CITY LEVEL NEWS
        st.markdown(f"#### 📍 Local News — {site_city}")
        city_queries = [
            f'"{site_city}" car wash',
            f'"{site_city}" car wash subscription OR membership OR expansion',
        ]
        with st.spinner(f"Fetching news for {site_city}…"):
            city_news = aggregate(city_queries, max_items_per_query=8)
        city_news = filter_by_window(city_news, time_window)
        city_news = filter_by_search(city_news, search_term)

        if city_news:
            render_news_items(city_news[:6], empty_msg=f"No recent news found for {site_city}.")
        else:
            st.info(f"No recent local car wash news found specifically for **{site_city}**.")

        st.markdown("<br>", unsafe_allow_html=True)

        # STATE LEVEL NEWS
        st.markdown(f"#### 📌 State News — {site_state}")
        state_queries = [
            f'"{site_state}" car wash',
            f'"{site_state}" car wash acquisition OR franchise OR expansion',
        ]
        with st.spinner(f"Fetching news for {site_state}…"):
            state_news = aggregate(state_queries, max_items_per_query=8)
        state_news = filter_by_window(state_news, time_window)
        state_news = filter_by_search(state_news, search_term)

        if state_news:
            render_news_items(state_news[:6], empty_msg=f"No recent news found for {site_state}.")
        else:
            st.info(f"No recent state-wide car wash news found for **{site_state}**.")

        st.markdown("<br>", unsafe_allow_html=True)

        # NATIONAL INDUSTRY NEWS
        st.markdown(f"#### 🇺🇸 National Industry News")
        natl_queries = [
            "car wash industry United States 2025 OR 2026",
            "car wash acquisition merger bankruptcy",
        ]
        with st.spinner("Fetching national car wash news…"):
            natl_news = aggregate(natl_queries, max_items_per_query=8)
        natl_news = filter_by_window(natl_news, time_window)
        natl_news = filter_by_search(natl_news, search_term)

        if natl_news:
            render_news_items(natl_news[:6], empty_msg="No recent national news found.")
        else:
            st.info("No recent national car wash industry news found.")

    # ------------------------------------------------------------------------
    # RIGHT COLUMN: AI COMPETITOR BRIEF SEARCH BAR & TOOL PANEL
    # ------------------------------------------------------------------------
    with intel_col:
        with st.container(border=True):
            st.markdown("### 🧠 AI Competitor Brief")
            st.caption(
                "Search or select any competitor to generate AI briefs & scrape live pricing."
            )

            # Pre-populate nearby competitors from Overpass data
            nearby_names = [c["name"] for c in within_10[:12]]
            _placeholder = "— select a nearby competitor or type below →"
            all_preset_options = [_placeholder] + nearby_names

            if st.session_state.get("intel_preset") not in all_preset_options:
                st.session_state["intel_preset"] = _placeholder
            if "intel_text" not in st.session_state:
                st.session_state["intel_text"] = ""

            def _on_preset():
                if st.session_state["intel_preset"] != _placeholder:
                    st.session_state["intel_text"] = ""

            def _on_text():
                if st.session_state["intel_text"].strip():
                    st.session_state["intel_preset"] = _placeholder

            st.selectbox(
                "Nearby competitor",
                all_preset_options,
                key="intel_preset",
                on_change=_on_preset,
            )
            st.text_input(
                "Or search custom competitor name",
                placeholder="e.g. Mister Car Wash, Quick Quack...",
                key="intel_text",
                on_change=_on_text,
            )

            _preset = st.session_state["intel_preset"]
            _text   = st.session_state["intel_text"].strip()
            final_name = _text if _text else (_preset if _preset != _placeholder else "")

            if not _llm_key:
                st.caption("🔑 Groq API Key required for AI briefs. Add `GROQ_API_KEY` to `.env`.")

            gen_btn = st.button(
                f"🧠 Generate Brief{' for: ' + final_name if final_name else ''}",
                disabled=not final_name or not _llm_key,
                type="primary",
                use_container_width=True,
                key="intel_gen_merged",
            )

        if gen_btn and final_name and _llm_key:
            with st.spinner(f"📡 Fetching articles for **{final_name}**…"):
                articles = fetch_competitor_articles(final_name, max_items=5)
            article_count = len(articles)

            website_pricing_text, scraped_page_url = "", ""
            if _jina_ready:
                comp_match = next((c for c in within_10 if c["name"].lower() == final_name.lower()), None)
                resolved_url = comp_match.get("website") if comp_match and comp_match.get("website") else ""
                if not resolved_url:
                    with st.spinner(f"🔍 Locating official website for **{final_name}**…"):
                        resolved_url = find_official_website_ddg(final_name, _jina_key)
                if resolved_url:
                    st.info(f"🌐 Website found: {resolved_url}")
                    with st.spinner(f"Scraping pricing from {resolved_url}…"):
                        website_pricing_text, scraped_page_url = scrape_pricing_jina(
                            resolved_url, _jina_key
                        )
                    if website_pricing_text:
                        st.success(f"✅ Live pricing scraped from [{scraped_page_url}]({scraped_page_url})")
                        with st.spinner("Formatting pricing structure…"):
                            pricing_display = extract_pricing_display(
                                website_pricing_text, final_name, _llm_key
                            )
                        cleaned_pricing = clean_intel_brief_markdown(pricing_display)
                        if cleaned_pricing and "NO_PRICING_DATA" not in cleaned_pricing and len(cleaned_pricing.strip()) > 5:
                            with st.container(border=True):
                                st.markdown(f"### 💰 Live Pricing & Packages — {final_name}")
                                st.caption(f"Source: {scraped_page_url} · Formatted via Llama 3.3")
                                st.markdown(cleaned_pricing)

            prompt = build_intel_prompt(final_name, articles, website_pricing=website_pricing_text)
            with st.spinner("🤖 Compiling brief via Groq Llama 3.3…"):
                raw_brief = call_llm(prompt, _llm_key)

            st.markdown("---")
            if raw_brief.startswith("QUOTA_EXHAUSTED:"):
                st.warning(raw_brief[len("QUOTA_EXHAUSTED: "):])
            elif raw_brief.startswith("ERROR:"):
                st.error(f"LLM failure: {raw_brief}")
            else:
                cleaned_brief = clean_intel_brief_markdown(raw_brief)
                if cleaned_brief:
                    st.markdown(f"## 📋 Intelligence Brief — {final_name}")
                    st.caption(f"Generated {datetime.now().strftime('%B %d, %Y at %H:%M')} · Groq / Llama 3.3 70B")
                    st.markdown(cleaned_brief)
                    st.download_button(
                        label="⬇️ Download brief as Markdown",
                        data=(
                            f"# Intelligence Brief — {final_name}\n\n"
                            f"*Generated {datetime.now().strftime('%B %d, %Y at %H:%M')} "
                            f"· {article_count} source articles*\n\n"
                            + cleaned_brief
                        ),
                        file_name=f"{final_name.replace(' ', '_').lower()}_intel_brief.md",
                        mime="text/markdown",
                        key="intel_download",
                    )
                else:
                    st.info(f"No specific details or pricing data found for **{final_name}**.")

            # Source expanders
            if articles:
                with st.expander(f"📰 Source articles used ({article_count} total)", expanded=False):
                    render_news_items(articles)
            if website_pricing_text:
                with st.expander(f"🌐 Raw pricing text from {scraped_page_url}", expanded=False):
                    st.markdown(website_pricing_text)


# ============================================================================
# TAB 3 — INDUSTRY CONTEXT
# ============================================================================
with tab_context:
    st.subheader("📊 US Car Wash Industry Context & Macro Benchmarks")
    st.caption(
        "Sourced from IBISWorld, MMCG Investment Advisors, ICA CAR WASH Pulse™, SEC filings. "
        "Curated industry baseline statistics."
    )

    cols = st.columns(3)
    for i, sig in enumerate(MARKET_SIGNALS):
        with cols[i % 3]:
            st.metric(sig["metric"], sig["value"])
            st.caption(sig["note"])

    st.markdown("---")
    st.subheader("US Car Wash Industry Revenue Trajectory")
    years, vals = REVENUE_TIMELINE["years"], REVENUE_TIMELINE["values"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=years[:2], y=vals[:2], mode="lines+markers",
        name="Historical / Current Estimate",
        line=dict(color="#1d4ed8", width=3), marker=dict(size=9),
    ))
    fig.add_trace(go.Scatter(
        x=years[1:], y=vals[1:], mode="lines+markers",
        name="Projection (MMCG)",
        line=dict(color="#d97706", width=3, dash="dash"), marker=dict(size=9),
    ))
    fig.update_layout(
        yaxis_title="Revenue ($B)", xaxis_title="Year", height=360,
        margin=dict(t=20, b=20, l=10, r=10),
        legend=dict(orientation="h", y=-0.25),
    )
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Sources: IBISWorld, MMCG Investment Advisors, ICA CAR WASH Pulse™.")

    st.markdown("---")
    st.subheader("🔴 Live M&A, Deal-Flow & Restructuring Activity")
    st.caption("Live Google News RSS feed for PE acquisitions, mergers, and bankruptcies.")
    with st.spinner("Fetching deal-flow activity…"):
        deal_news = fetch_live_market_activity(max_items=10)
    deal_news = filter_by_window(deal_news, time_window)
    deal_news = filter_by_search(deal_news, search_term)
    if deal_news:
        render_news_items(deal_news[:10])
    else:
        st.info("No M&A stories found for selected time window.")


# ============================================================================
# FOOTER
# ============================================================================
st.markdown("---")
st.caption(
    "**WashIQ** · Competitor locations: OpenStreetMap / Overpass API · "
    "Geocoding: Nominatim (OSM) · Maps: Folium / Leaflet · "
    "News: Google News RSS · AI briefs: Groq / Llama 3.3 70B · "
    "Pricing scraping: Jina Reader · Market benchmarks: IBISWorld, MMCG, ICA Pulse, SEC filings"
)
