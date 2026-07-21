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
    {"metric": "US Market Size (2026)", "value": "$18.7B – $19.2B",
     "note": "IBISWorld / MMCG estimates, up from ~$15.4B in 2016."},
    {"metric": "5-Year CAGR (2021–2026)", "value": "1.5% – 1.7%",
     "note": "Mature, low-growth industry — not a high-growth category."},
    {"metric": "Forward Outlook (to 2031)", "value": "Flat to slightly negative",
     "note": "MMCG projects mild −0.3%/yr; ICA Pulse frames 2026 as 'recalibration.'"},
    {"metric": "Professional Wash Adoption", "value": "79% of US drivers",
     "note": "Up from ~50% mid-1990s — most conversion runway is gone."},
    {"metric": "Membership Share of Revenue", "value": "~75–76% of wash sales",
     "note": "At Mister Car Wash; subscriptions are the industry's revenue engine."},
    {"metric": "Net Lease Cap Rates", "value": "6.2% – 6.4%",
     "note": "~100 bps wider than 2022 peak — real-estate capital more cautious."},
    {"metric": "Largest 2026 Take-Private", "value": "$3.1B — Mister Car Wash",
     "note": "Leonard Green & Partners; completed May 2026. MCW delisted from Nasdaq."},
    {"metric": "Largest 2025 Bankruptcy", "value": "ZIPS Car Wash — Chapter 11",
     "note": "$653.9M funded debt; ~41 leases (16% of fleet) rejected/closed."},
    {"metric": "MCW Q1 2026 Performance", "value": "Revenue +6%, Comp Sales +3.9%",
     "note": "UWC members +11% YoY to 2.5M — healthiest large operator right now."},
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
        summary = re.sub("<[^<]+?>", "", entry.get("summary", "")).strip()
        if len(summary) > 500:
            summary = summary[:500].rsplit(" ", 1)[0] + "…"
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


def render_news_items(items: list, empty_msg: str = "No recent articles found."):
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


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_live_market_activity(max_items: int = 10) -> list:
    """Live M&A / restructuring news — Google News RSS, no AI."""
    return aggregate(_MARKET_LIVE_QUERIES, max_items_per_query=max_items)


# ============================================================================
# LOCATION INTELLIGENCE  (Nominatim + Overpass API — both free, no key)
# ============================================================================

@st.cache_data(ttl=86400, show_spinner=False)   # 24h — addresses don't change
def geocode_address(address: str) -> dict | None:
    """
    Geocode an address using Nominatim (OpenStreetMap, free, no API key).
    Returns {lat, lng, display_name, city, state, state_abbr} or None.
    Usage policy: 1 req/sec max, must include User-Agent.
    """
    try:
        geolocator = Nominatim(user_agent="washiq_carwash_intel_v1_app")
        location = geolocator.geocode(address, addressdetails=True, timeout=12)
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
    return R * 2 * math.asin(math.sqrt(min(1.0, a)))


@st.cache_data(ttl=3600, show_spinner=False)    # 1h — OSM data changes slowly
def fetch_nearby_carwashes(lat: float, lng: float, radius_miles: float = 10.0) -> list:
    """
    Query Overpass API (OpenStreetMap community) for car wash POIs
    within radius_miles of (lat, lng). Returns list sorted by distance.
    Data source: https://overpass-api.de  |  Tag: amenity=car_wash
    """
    delta = radius_miles / 69.0          # ~69 miles per degree latitude
    bbox  = f"{lat - delta},{lng - delta},{lat + delta},{lng + delta}"
    query = f"""
[out:json][timeout:30];
(
  node["amenity"="car_wash"]({bbox});
  way["amenity"="car_wash"]({bbox});
  relation["amenity"="car_wash"]({bbox});
);
out center tags;
"""
    try:
        resp = requests.post(
            "https://overpass-api.de/api/interpreter",
            data={"data": query},
            headers={"User-Agent": "WashIQ/1.0 (car wash site intelligence tool)"},
            timeout=35,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    results = []
    for el in data.get("elements", []):
        if el["type"] == "node":
            el_lat, el_lng = el.get("lat"), el.get("lon")
        else:
            center = el.get("center", {})
            el_lat, el_lng = center.get("lat"), center.get("lon")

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

        dist = haversine(lat, lng, el_lat, el_lng)
        results.append({
            "name":           name,
            "lat":            el_lat,
            "lng":            el_lng,
            "distance_miles": round(dist, 2),
            "tags":           tags,
            "address":        address_str,
            "osm_id":         el.get("id"),
        })

    # Exclude the site itself (< 0.05 mi), sort by distance
    results = [r for r in results if r["distance_miles"] > 0.05]
    results.sort(key=lambda x: x["distance_miles"])
    return results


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
            radius=r * 1609.34,          # miles → meters
            color=color, fill=True, fill_opacity=0.04,
            weight=2.5, dash_array="7 5",
            tooltip=label,
        ).add_to(m)

    # Your site — blue star
    folium.Marker(
        location=[site_lat, site_lng],
        popup=folium.Popup(
            f"<b style='color:#1d4ed8'>⭐ YOUR SITE</b><br>"
            f"<small>{site_name}</small>",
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
        addr_line  = f"<br>📍 <small>{comp['address']}</small>" if comp["address"] else ""
        popup_html = (
            f"<b>{comp['name']}</b><br>"
            f"{affil_line}<br>"
            f"📏 {comp['distance_miles']:.2f} miles"
            + addr_line
        )
        folium.Marker(
            location=[comp["lat"], comp["lng"]],
            popup=folium.Popup(popup_html, max_width=300),
            tooltip=(
                f"{'🟣' if chain else '🔴'} {comp['name']} "
                f"· {comp['distance_miles']:.1f} mi"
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


def build_intel_prompt(competitor_name: str, articles: list, website_pricing: str = "") -> str:
    article_block = "(No recent articles found.)" if not articles else "\n".join(
        f"{i}.[{a['published'].strftime('%b %d') if a['published'] else '?'}"
        f"/{a['source'] or '?'}] {a['title']}. "
        f"{(a['summary'] or '')[:_PROMPT_CHARS]}"
        for i, a in enumerate(articles, 1)
    )
    pricing_block = (
        f"\nOFFICIAL WEBSITE PRICING (primary source):\n---\n{website_pricing}\n---\n"
        if website_pricing else ""
    )
    return (
        f"Car-wash industry analyst: write a competitive intelligence brief on "
        f"{competitor_name}. No invented facts — only use provided data.\n"
        f"{pricing_block}\n"
        f"Respond with these exact markdown sections:\n"
        f"## Executive Summary\n## Latest News\n## Pricing & Packages\n"
        f"## Organizational Changes\n## Expansion & Locations\n"
        f"## Key Takeaways & Competitive Risks\n\n"
        f"NEWS ARTICLES ({len(articles)} total):\n{article_block}"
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


def extract_pricing_display(website_text: str, competitor_name: str,
                             api_key: str, fallback: str = "") -> str:
    combined = website_text + (f"\n\n--- SUPPLEMENTAL DATA ---\n{fallback}" if fallback else "")
    prompt = (
        f"Extract ALL pricing from the data below for '{competitor_name}'.\n"
        f"Include: package names, single-wash prices, monthly prices, what each tier includes, "
        f"membership/cancellation terms.\n\n"
        f"Format your response as:\n"
        f"### Wash Packages\n"
        f"Markdown table: | Plan | Single Wash | Monthly | Includes |\n\n"
        f"### Membership Notes\n2-3 sentences on terms.\n\n"
        f"Use ONLY data provided below. Do not invent values.\n\nDATA:\n{combined[:3000]}"
    )
    try:
        return call_groq(prompt, api_key)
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
    "📍 Competitor locations: OpenStreetMap / Overpass API\n\n"
    "🗺️ Maps: Folium / Leaflet (OSM tiles)\n\n"
    "🌐 Geocoding: Nominatim (OSM)\n\n"
    "📰 News: Google News RSS (live, cached 30 min)\n\n"
    "🤖 AI briefs: Groq / Llama 3.3 70B\n\n"
    "💰 Pricing: Jina Reader API\n\n"
    "📊 Market data: IBISWorld, MMCG, ICA Pulse, SEC"
)

# ============================================================================
# MAIN — HEADER + ADDRESS INPUT
# ============================================================================

col_logo, col_refresh = st.columns([8, 1])
with col_logo:
    st.markdown('<div class="washiq-logo">🚿 WashIQ</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="washiq-sub">'
        'Car Wash Site Intelligence Platform &nbsp;·&nbsp; '
        'Hyper-local competitive analysis for car wash operators'
        '</div>',
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# Session state
if "site_geo"   not in st.session_state:
    st.session_state["site_geo"] = None
if "site_input" not in st.session_state:
    st.session_state["site_input"] = ""

# Address input row
addr_col, btn_col = st.columns([6, 1])
with addr_col:
    address_input = st.text_input(
        "site_address",
        placeholder="📍  Enter your car wash site address  —  e.g. 1234 Main St, Austin, TX 78701",
        label_visibility="collapsed",
        key="address_widget",
        value=st.session_state.get("site_input", ""),
    )
with btn_col:
    analyze_btn = st.button("🔍 Analyze", type="primary", use_container_width=True)

# Geocode on button click
if analyze_btn and address_input.strip():
    with st.spinner("📍 Locating address…"):
        geo_result = geocode_address(address_input.strip())
    if geo_result:
        st.session_state["site_geo"]   = geo_result
        st.session_state["site_input"] = address_input.strip()
    else:
        st.error(
            "❌ Could not locate this address. "
            "Try adding the city and state, e.g. **'1234 Main St, Austin, TX'**"
        )
        st.session_state["site_geo"] = None

geo = st.session_state.get("site_geo")

# ============================================================================
# EMPTY STATE — no address entered yet
# ============================================================================
if not geo:
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown(
        "#### Enter your site address above to get started",
        help="WashIQ analyzes the competitive landscape around your specific location."
    )
    st.markdown("<br>", unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3)
    with c1:
        with st.container(border=True):
            st.markdown("### 📍 Hyper-Local Map")
            st.markdown(
                "See every car wash competitor within 3, 5, and 10 miles of your site "
                "pinned on an interactive trade area map — Buxton-style rings included."
            )
            st.markdown('<span class="source-tag">OpenStreetMap / Overpass API</span>', unsafe_allow_html=True)
    with c2:
        with st.container(border=True):
            st.markdown("### 📰 Local Market News")
            st.markdown(
                "News filtered to **your city and state** — not generic national headlines. "
                "Know what's happening in your specific market and service corridor."
            )
            st.markdown('<span class="source-tag">Google News RSS</span>', unsafe_allow_html=True)
    with c3:
        with st.container(border=True):
            st.markdown("### 🧠 Competitor Intelligence")
            st.markdown(
                "Select any nearby competitor to generate an AI-powered brief: "
                "live news, pricing, organizational changes, expansion plans, and risks."
            )
            st.markdown('<span class="source-tag">Groq · Jina Reader · Google News</span>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("---")
    st.caption(
        "WashIQ uses OpenStreetMap (Overpass API) for competitor locations and Nominatim for geocoding — "
        "both free and requiring no API key. AI features require a free Groq key (14,400 req/day)."
    )
    st.stop()

# ============================================================================
# LOADED STATE — address geocoded, show all tabs
# ============================================================================

site_lat    = geo["lat"]
site_lng    = geo["lng"]
site_city   = geo["city"]
site_state  = geo["state"]
site_abbr   = geo["state_abbr"]
site_addr   = st.session_state["site_input"]

# Pull competitor data
with st.spinner("🗺️ Fetching nearby car washes from OpenStreetMap / Overpass API…"):
    all_competitors = fetch_nearby_carwashes(site_lat, site_lng, radius_miles=10.0)

within_3  = [c for c in all_competitors if c["distance_miles"] <= 3.0]
within_5  = [c for c in all_competitors if c["distance_miles"] <= 5.0]
within_10 = all_competitors
nearest   = all_competitors[0]["distance_miles"] if all_competitors else None
n_chains  = sum(1 for c in all_competitors if identify_chain(c["name"]))
n_indep   = len(all_competitors) - n_chains
intens_label, intens_icon, intens_css = competitive_intensity(len(within_3))

# Site header banner
banner_cols = st.columns([10, 2])
with banner_cols[0]:
    st.success(
        f"📍 **{geo['display_name']}** &nbsp; · &nbsp; "
        f"**{len(all_competitors)}** competitors found within 10 miles "
        f"(OpenStreetMap data)",
        icon=None,
    )
with banner_cols[1]:
    st.caption(f"Last refreshed: {datetime.now().strftime('%H:%M')}")

# Tabs
tab_local, tab_map, tab_news, tab_context, tab_intel = st.tabs([
    "📍 Local Site View",
    "🗺️ Market Map",
    "📰 Local News",
    "📊 Industry Context",
    "🔍 Competitor Intel",
])


# ============================================================================
# TAB 1 — LOCAL SITE VIEW  (HERO)
# ============================================================================
with tab_local:
    st.subheader(f"📍 Competitive Landscape — {site_city}, {site_abbr}")
    st.caption(
        "Competitor locations from OpenStreetMap via Overpass API · "
        "OSM data may not include every site, especially newly built locations"
    )

    # ── KPI row ──────────────────────────────────────────────────────────
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Within 3 mi", f"{len(within_3)} competitors")
    k2.metric("Within 5 mi", f"{len(within_5)} competitors")
    k3.metric("Within 10 mi", f"{len(within_10)} competitors")
    k4.metric(
        "Nearest Competitor",
        f"{nearest:.1f} mi" if nearest is not None else "None found"
    )
    with k5:
        st.metric("Competitive Intensity", f"{intens_icon} {intens_label}")
        if len(within_3) >= 5:
            st.caption("🔴 Highly saturated — 5+ rivals within 3 miles")
        elif len(within_3) >= 2:
            st.caption("🟡 Moderate — 2–4 rivals within 3 miles")
        else:
            st.caption("🟢 Lightly contested within 3 miles")

    # ── Chain vs. Independent breakdown ──────────────────────────────────
    bd1, bd2, bd3 = st.columns(3)
    bd1.metric("Known Chains (10 mi)", n_chains)
    bd2.metric("Independents (10 mi)", n_indep)
    avg_dist = (
        round(sum(c["distance_miles"] for c in within_10) / len(within_10), 1)
        if within_10 else 0
    )
    bd3.metric("Avg Competitor Distance", f"{avg_dist} mi" if within_10 else "—")

    st.markdown("")

    # ── Map + competitor table ────────────────────────────────────────────
    map_col, list_col = st.columns([3, 2], gap="medium")

    with map_col:
        if _FOLIUM_AVAILABLE:
            with st.spinner("Building trade area map…"):
                site_map = build_site_map(
                    site_name=site_addr,
                    site_lat=site_lat, site_lng=site_lng,
                    competitors=within_10,
                    rings_miles=[3, 5],
                    zoom_start=13,
                )
            st_folium(site_map, width=680, height=490, returned_objects=[], key="map_tab1_local")
            st.caption(
                "⭐ Blue star = your site &nbsp;·&nbsp; "
                "🟣 Purple = known chain &nbsp;·&nbsp; "
                "🔴 Red = independent &nbsp;·&nbsp; "
                "Dashed rings: 3 mi (blue) / 5 mi (amber) &nbsp;·&nbsp; "
                "Map © [OpenStreetMap](https://openstreetmap.org)"
            )
        else:
            st.warning(
                "⚠️ `folium` and `streamlit-folium` are not installed. "
                "Run: `pip install folium streamlit-folium`"
            )

    with list_col:
        st.markdown("#### Nearby Competitors")
        if not all_competitors:
            st.info(
                "No car wash locations found in OpenStreetMap within 10 miles. "
                "OSM coverage may be incomplete for this area — "
                "newer or smaller sites may not yet be mapped by the community."
            )
        else:
            for comp in within_10[:16]:
                chain = identify_chain(comp["name"])
                # Zone badge
                if comp["distance_miles"] <= 3:
                    zone_badge = "<span class='badge-zone3'>🔵 3-mi zone</span>"
                elif comp["distance_miles"] <= 5:
                    zone_badge = "<span class='badge-zone5'>🟡 5-mi zone</span>"
                else:
                    zone_badge = "<span class='badge-zone10'>⚪ 10-mi zone</span>"
                # Affiliation badge
                if chain:
                    affil_badge = f"<span class='badge-chain'>🏢 {chain}</span>"
                else:
                    affil_badge = "<span class='badge-indep'>🔧 Independent</span>"

                with st.container(border=True):
                    st.markdown(
                        f"**{comp['name']}** &nbsp; {zone_badge} &nbsp; {affil_badge}",
                        unsafe_allow_html=True,
                    )
                    detail = f"📏 **{comp['distance_miles']:.2f} mi**"
                    if comp["address"]:
                        detail += f" &nbsp;·&nbsp; <small>{comp['address']}</small>"
                    st.markdown(detail, unsafe_allow_html=True)


# ============================================================================
# TAB 2 — MARKET MAP  (multi-scale)
# ============================================================================
with tab_map:
    st.subheader("🗺️ Market Map")

    zoom_choice = st.radio(
        "Geographic view",
        [
            f"📍 Local — 10-mile trade area ({site_city})",
            f"🏙️ City / Metro ({site_city} area)",
            f"🗺️ State / Region ({site_state})",
        ],
        horizontal=True,
    )

    if "Local" in zoom_choice:
        z, rings, comps = 13, [3, 5], within_10
        view_desc = f"10-mile radius around your site in {site_city}"
    elif "City" in zoom_choice:
        z, rings, comps = 11, [5], within_10
        view_desc = f"{site_city} metro area view"
    else:
        z, rings, comps = 8, [], within_10
        view_desc = f"{site_state} state-level overview"

    if _FOLIUM_AVAILABLE:
        with st.spinner("Building map…"):
            market_map = build_site_map(
                site_name=site_addr,
                site_lat=site_lat, site_lng=site_lng,
                competitors=comps,
                rings_miles=rings,
                zoom_start=z,
            )
        st_folium(market_map, width="100%", height=580, returned_objects=[], key="map_tab2_market")
        st.caption(f"View: {view_desc} · Data: OpenStreetMap / Overpass API")
    else:
        st.warning("Install `folium` and `streamlit-folium` for interactive maps.")

    st.markdown("---")
    st.subheader("Competitive Density Summary")
    dc1, dc2, dc3, dc4 = st.columns(4)
    dc1.metric("Chains (10 mi)", n_chains)
    dc2.metric("Independents (10 mi)", n_indep)
    dc3.metric("Avg. Distance", f"{avg_dist} mi" if within_10 else "—")
    dc4.metric("Saturation Level", f"{intens_icon} {intens_label}")

    if within_10:
        st.markdown("---")
        st.subheader("All Competitors in Area (sorted by distance)")
        st.caption(f"{len(within_10)} locations within 10 miles · Source: OpenStreetMap")
        comp_data = [
            {
                "Name":        c["name"],
                "Distance":    f"{c['distance_miles']:.2f} mi",
                "Type":        identify_chain(c["name"]) or "Independent",
                "Address":     c["address"] or "—",
            }
            for c in within_10
        ]
        st.dataframe(comp_data, use_container_width=True, hide_index=True)


# ============================================================================
# TAB 3 — LOCAL NEWS
# ============================================================================
with tab_news:
    st.subheader(f"📰 Car Wash News — {site_city}, {site_state}")

    news_scope = st.radio(
        "News scope",
        [
            f"📍 {site_city} (city-level)",
            f"📌 {site_state} (state-wide)",
            "🇺🇸 National industry",
        ],
        horizontal=True,
    )

    if "city" in news_scope.lower() or site_city.lower() in news_scope.lower():
        queries = [
            f'"{site_city}" car wash',
            f'"{site_city}" car wash subscription OR membership OR expansion',
        ]
        scope_label = site_city
    elif "state" in news_scope.lower() or site_state.lower() in news_scope.lower():
        queries = [
            f'"{site_state}" car wash',
            f'"{site_state}" car wash acquisition OR franchise OR expansion',
        ]
        scope_label = site_state
    else:
        queries = [
            "car wash industry United States 2025 OR 2026",
            "car wash acquisition merger bankruptcy",
        ]
        scope_label = "National"

    with st.spinner(f"Fetching {scope_label} car wash news…"):
        news_items = aggregate(queries, max_items_per_query=10)

    news_items = filter_by_window(news_items, time_window)
    news_items = filter_by_search(news_items, search_term)

    if news_items:
        st.caption(
            f"{len(news_items)} articles · Scope: {scope_label} · "
            f"Source: Google News RSS · Cached 30 min"
        )
        render_news_items(news_items[:12])
    else:
        st.info(
            f"No recent news found for '{scope_label}' car wash. "
            "Try switching to State or National scope, or expand the time window in the sidebar."
        )

    # National news as collapsible fallback
    if "city" in news_scope.lower() or "state" in news_scope.lower():
        with st.expander("📰 Also show national industry news"):
            with st.spinner("Fetching national news…"):
                natl = aggregate(
                    ["car wash industry 2025 OR 2026", "car wash acquisition merger"],
                    max_items_per_query=8,
                )
            natl = filter_by_window(natl, time_window)
            render_news_items(natl[:8])


# ============================================================================
# TAB 4 — INDUSTRY CONTEXT
# ============================================================================
with tab_context:
    st.subheader("📊 US Car Wash Industry Context")
    st.caption(
        "Research benchmarks sourced from IBISWorld, MMCG Investment Advisors, "
        "ICA CAR WASH Pulse™ Q4 2025, and SEC/press releases. "
        "Manually curated — not AI-generated."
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
    st.caption(
        "Sources: IBISWorld (2026), MMCG Investment Advisors industry model, "
        "ICA CAR WASH Pulse™ Q4 2025."
    )

    st.markdown("---")
    st.subheader("🔴 Live M&A, Deal-Flow & Restructuring Activity")
    st.caption(
        "Pulled live from Google News RSS — no AI generation. "
        "Covers acquisitions, PE investments, bankruptcies, and closures."
    )
    with st.spinner("Fetching deal-flow news…"):
        deal_news = fetch_live_market_activity(max_items=10)
    deal_news = filter_by_window(deal_news, time_window)
    deal_news = filter_by_search(deal_news, search_term)
    if deal_news:
        render_news_items(deal_news[:10])
    else:
        st.info("No M&A stories found for selected time window. Try 'Last 90 days' or 'All available'.")


# ============================================================================
# TAB 5 — COMPETITOR INTELLIGENCE  (Groq AI briefs)
# ============================================================================
with tab_intel:
    st.subheader("🔍 Competitor Intelligence Brief")
    st.caption(
        f"Select any competitor — nearby ones from OpenStreetMap are pre-loaded — "
        "or enter any name. The app fetches live news, scrapes their pricing page "
        "(Jina Reader), then uses Groq (Llama 3.3 70B) to compile a structured brief."
    )

    # Pre-populate nearby competitors from Overpass data
    nearby_names = [c["name"] for c in within_10[:12]]
    _placeholder = "— select a nearby competitor or type below →"
    all_preset_options = [_placeholder] + nearby_names

    # Reset intel_preset if it references a competitor no longer in the list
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

    col_preset, col_custom = st.columns([1, 2])
    with col_preset:
        st.selectbox(
            "Nearby competitor (from OpenStreetMap)",
            all_preset_options,
            key="intel_preset",
            on_change=_on_preset,
        )
    with col_custom:
        st.text_input(
            "Or enter any competitor name",
            placeholder="e.g. Mister Car Wash, Quick Quack, or any local name",
            key="intel_text",
            on_change=_on_text,
        )

    _preset = st.session_state["intel_preset"]
    _text   = st.session_state["intel_text"].strip()
    final_name = _text if _text else (_preset if _preset != _placeholder else "")

    if not _llm_key:
        st.warning(
            "🔑 No Groq API key configured. "
            "Add `GROQ_API_KEY` to `.env` and restart. "
            "[Get a free key →](https://console.groq.com/keys)"
        )

    if not final_name:
        st.info("👆 Select a nearby competitor above or type a custom name.")

    gen_btn = st.button(
        f"🧠 Generate Intelligence Brief{' for: ' + final_name if final_name else ''}",
        disabled=not final_name or not _llm_key,
        type="primary",
        key="intel_gen",
    )

    if gen_btn and final_name and _llm_key:
        # Step 1: Fetch articles
        with st.spinner(f"📡 Fetching news about **{final_name}**…"):
            articles = fetch_competitor_articles(final_name, max_items=5)
        article_count = len(articles)
        if article_count == 0:
            st.warning(
                f"No recent news articles found for **{final_name}**. "
                "The brief will note the data gap. Try a slightly different spelling."
            )

        # Step 2: Discover website + scrape pricing
        website_pricing_text, scraped_page_url = "", ""
        if _jina_ready:
            with st.spinner(f"🔍 Finding official website for **{final_name}**…"):
                resolved_url = find_official_website_ddg(final_name, _jina_key)
            if resolved_url:
                st.info(f"🌐 Website found: {resolved_url}")
                with st.spinner(f"Scraping pricing from {resolved_url}…"):
                    website_pricing_text, scraped_page_url = scrape_pricing_jina(
                        resolved_url, _jina_key
                    )
                if website_pricing_text:
                    st.success(f"✅ Live pricing data scraped from [{scraped_page_url}]({scraped_page_url})")
                    with st.spinner("Formatting pricing data…"):
                        pricing_display = extract_pricing_display(
                            website_pricing_text, final_name, _llm_key
                        )
                    if pricing_display:
                        st.markdown("---")
                        with st.container(border=True):
                            st.markdown(f"### 💰 Live Pricing & Packages — {final_name}")
                            st.caption(
                                f"Sourced directly from: {scraped_page_url} &nbsp;·&nbsp; "
                                f"Formatted by Groq / Llama 3.3"
                            )
                            st.markdown(pricing_display)
                    st.markdown("---")
                else:
                    st.caption(f"⚠️ Could not extract pricing from {resolved_url} — using news only.")
            else:
                st.caption("🌐 Could not locate official website — using news articles only.")

        # Step 3: Build prompt and call Groq
        prompt = build_intel_prompt(final_name, articles, website_pricing=website_pricing_text)
        with st.spinner("🤖 Generating intelligence brief via Groq…"):
            brief = call_llm(prompt, _llm_key)

        st.markdown("---")

        if brief.startswith("QUOTA_EXHAUSTED:"):
            st.warning(brief[len("QUOTA_EXHAUSTED: "):])
        elif brief.startswith("ERROR:"):
            st.error(f"LLM call failed:\n\n{brief}")
        else:
            st.markdown(f"## 📋 Intelligence Brief — {final_name}")
            st.caption(
                f"Generated {datetime.now().strftime('%B %d, %Y at %H:%M')} · "
                f"{article_count} source articles · Groq / Llama 3.3 70B"
            )
            st.markdown(brief)
            st.download_button(
                label="⬇️ Download brief as Markdown",
                data=(
                    f"# Intelligence Brief — {final_name}\n\n"
                    f"*Generated {datetime.now().strftime('%B %d, %Y at %H:%M')} "
                    f"· {article_count} source articles*\n\n"
                    + brief
                ),
                file_name=f"{final_name.replace(' ', '_').lower()}_intel_brief.md",
                mime="text/markdown",
                key="intel_download",
            )

        # Source expanders
        if articles:
            with st.expander(f"📰 Source articles used ({article_count} total)", expanded=False):
                render_news_items(articles)
        if website_pricing_text:
            with st.expander(f"🌐 Raw pricing text from {scraped_page_url}", expanded=False):
                st.markdown(website_pricing_text)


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
