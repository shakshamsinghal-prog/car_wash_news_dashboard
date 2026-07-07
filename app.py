"""
Car Wash Industry Intelligence Dashboard
==========================================
A Streamlit dashboard that:
  - Pulls LIVE car wash industry news from Google News RSS (no API key needed),
    grouped into Technology, Events, Marketing/Campaigns, M&A, and Sustainability.
  - Shows curated Market Signals (market size, growth, M&A, financing trends).
  - Tracks named competitors with quick facts + live competitor-specific news.
  - Lists actionable Innovation Ideas for efficiency & profitability, tagged by focus area.
  - Rolls everything into a Weekly / Monthly digest view.

Run locally with:
    pip install -r requirements.txt
    streamlit run app.py

NOTE ON DATA FRESHNESS:
  - The news feed sections are LIVE (refetched on demand, cached for 30 min).
  - MARKET_SIGNALS, COMPETITORS, and INNOVATION_IDEAS below are curated from
    research and are meant to be periodically updated by hand -- edit the
    dictionaries near the top of this file as new reports/deals come out.
"""

import re
import time
from datetime import datetime, timedelta
from urllib.parse import quote

import feedparser
import plotly.graph_objects as go
import streamlit as st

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
        "status": "Driven Brands exited the category; sold to Whistle Express",
        "facts": [
            "Driven Brands sold ~400 US locations for $385M after an $851M impairment",
            "Combined Whistle Express network: ~530 locations across 23 states",
            "Backed by Oaktree Capital Management",
        ],
    },
    "El Car Wash": {
        "search_query": "El Car Wash",
        "status": "PE-backed consolidator, opportunistic acquirer",
        "facts": [
            "Backed by Warburg Pincus",
            "Acquired 6 former ZIPS locations in Orlando for $50M (2026)",
            "Focused on density in defensible Southeast/Sun Belt corridors",
        ],
    },
    "Quick Quack Car Wash": {
        "search_query": "Quick Quack Car Wash",
        "status": "PE-backed growth platform",
        "facts": [
            "KKR acquired a stake for $850M",
            "One of the most active greenfield + M&A consolidators nationally",
        ],
    },
    "Tommy's Express Car Wash": {
        "search_query": "Tommy's Express Car Wash",
        "status": "Franchise-driven express tunnel chain",
        "facts": [
            "Rapidly expanding via franchise growth",
            "Markets itself on tech-forward tunnel design and franchise economics",
        ],
    },
    "Autobell Car Wash": {
        "search_query": "Autobell Car Wash",
        "status": "Legacy regional chain (Carolinas-based)",
        "facts": [
            "One of the longer-standing full-service/express hybrids in the Southeast",
            "Frequently cited among the top US chains by unit count",
        ],
    },
    "Sonny's / National Carwash Solutions (equipment & software)": {
        "search_query": "Sonny's Enterprises Quivio OR National Carwash Solutions",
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
        if len(summary) > 220:
            summary = summary[:220].rsplit(" ", 1)[0] + "…"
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
st.sidebar.caption(
    "📰 News is pulled live from Google News RSS (cached 30 min).\n\n"
    "📊 Market signals & competitor facts are curated from industry research -- "
    "update the dictionaries at the top of app.py as new reports/deals come out."
)

# ----------------------------------------------------------------------------
# MAIN LAYOUT
# ----------------------------------------------------------------------------

st.title("🚿 Car Wash Industry Intelligence Dashboard")
st.caption("Live news, market signals, competitor tracking, and innovation ideas for the US car wash industry.")

tab_news, tab_signals, tab_competitors, tab_ideas, tab_digest = st.tabs(
    ["📰 Industry News", "📊 Market Signals", "🏢 Competitor Tracker", "💡 Innovation Ideas", "🗓️ Weekly/Monthly Digest"]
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

# --- TAB 4: Innovation Ideas -------------------------------------------------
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

# --- TAB 5: Weekly / Monthly Digest -----------------------------------------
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
    "Built with Streamlit. News sourced live via Google News RSS (unofficial, free, no API key). "
    "Market signals and competitor facts are manually curated and should be refreshed periodically."
)
