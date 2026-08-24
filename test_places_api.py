"""
Google Places API — Competitor Finder Test
Tests Nearby Search (New) API for car wash competitors.

What the API CAN return:
  ✅ Business name, address, phone
  ✅ Website URL
  ✅ Rating & review count
  ✅ Price level ($ / $$ / $$$ / $$$$)  — categorical, NOT actual prices
  ❌ Actual dollar prices (Google does NOT expose real pricing data)

Run: streamlit run test_places_api.py
"""

import os
import json
import math
import requests
import streamlit as st
import folium
from streamlit_folium import st_folium
from dotenv import load_dotenv

load_dotenv()

# ── Price level mapping ──────────────────────────────────────────────────────
PRICE_LEVEL_MAP = {
    "PRICE_LEVEL_FREE":         ("Free",       "🟢"),
    "PRICE_LEVEL_INEXPENSIVE":  ("Budget ($)",  "💚"),
    "PRICE_LEVEL_MODERATE":     ("Mid-range ($$)", "💛"),
    "PRICE_LEVEL_EXPENSIVE":    ("Premium ($$$)", "🟠"),
    "PRICE_LEVEL_VERY_EXPENSIVE": ("Luxury ($$$$)", "🔴"),
}

# ── Google Places API (New) — Nearby Search ──────────────────────────────────
NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"

FIELD_MASK = ",".join([
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.location",
    "places.rating",
    "places.userRatingCount",
    "places.websiteUri",
    "places.nationalPhoneNumber",
    "places.priceLevel",
    "places.businessStatus",
    "places.regularOpeningHours",
    "places.primaryTypeDisplayName",
])


def search_nearby_competitors(api_key, lat, lng, radius_m):
    """Call the Google Places Nearby Search (New) API."""
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": FIELD_MASK,
    }
    body = {
        "includedTypes": ["car_wash"],
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": float(radius_m),
            }
        },
        "maxResultCount": 20,
        "languageCode": "en",
    }
    response = requests.post(NEARBY_URL, headers=headers, json=body, timeout=15)
    return response


def format_price_level(raw):
    if not raw:
        return "N/A"
    label, emoji = PRICE_LEVEL_MAP.get(raw, ("Unknown", "❓"))
    return f"{emoji} {label}"


# ── Streamlit UI ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Google Places — Competitor Finder",
    page_icon="🚗",
    layout="wide",
)

# Custom CSS
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

.competitor-card {
    background: linear-gradient(135deg, #1a1d2e 0%, #16192a 100%);
    border: 1px solid rgba(99,102,241,0.2);
    border-radius: 16px;
    padding: 20px 24px;
    margin-bottom: 16px;
}

.card-title {
    font-size: 1.15rem;
    font-weight: 700;
    color: #e2e8f0;
    margin-bottom: 4px;
}
.card-type {
    font-size: 0.78rem;
    color: #6366f1;
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: 12px;
}
.badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 20px;
    font-size: 0.75rem;
    font-weight: 600;
    margin-right: 6px;
    margin-bottom: 4px;
}
.badge-open   { background: rgba(34,197,94,0.15);  color: #22c55e; border: 1px solid rgba(34,197,94,0.3); }
.badge-closed { background: rgba(239,68,68,0.15);  color: #ef4444; border: 1px solid rgba(239,68,68,0.3); }
.badge-rating { background: rgba(251,191,36,0.15); color: #fbbf24; border: 1px solid rgba(251,191,36,0.3); }
.badge-price  { background: rgba(99,102,241,0.15); color: #818cf8; border: 1px solid rgba(99,102,241,0.3); }

.info-row { font-size: 0.85rem; color: #94a3b8; margin: 4px 0; }
.info-row a { color: #818cf8; text-decoration: none; }

.limitation-box {
    background: rgba(251,191,36,0.08);
    border: 1px solid rgba(251,191,36,0.3);
    border-radius: 12px;
    padding: 14px 18px;
    color: #fbbf24;
    font-size: 0.85rem;
    margin-top: 8px;
}
</style>
""", unsafe_allow_html=True)

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("## 🚗 Google Places API — Competitor Finder")
st.markdown("Find nearby **car wash competitors**, their websites, and price levels.")

st.markdown("""
<div class="limitation-box">
⚠️ <strong>Important:</strong> Google Places API returns a <em>categorical</em> price level
($ / $$ / $$$ / $$$$), <strong>not actual dollar prices</strong>.
Real pricing data is not available through any public Google API.
To get actual service prices, you would need to scrape each competitor's website separately.
</div>
""", unsafe_allow_html=True)

st.divider()

# ── Sidebar / Inputs ──────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🔑 API Configuration")
    api_key = st.text_input(
        "Google Places API Key",
        type="password",
        placeholder="AIza...",
        help="Needs Places API (New) enabled in Google Cloud Console",
    )

    st.markdown("### 📍 Search Location")
    col1, col2 = st.columns(2)
    with col1:
        lat = st.number_input("Latitude",  value=28.6139, format="%.6f")
    with col2:
        lng = st.number_input("Longitude", value=77.2090, format="%.6f")

    radius = st.slider("Search Radius (meters)", min_value=500, max_value=10000, value=3000, step=500)

    st.markdown("### ⚙️ Options")
    show_raw = st.checkbox("Show raw API response", value=False)
    search_btn = st.button("🔍 Search Competitors", type="primary", use_container_width=True)

    st.markdown("---")
    st.markdown("""
    **Fields requested from API:**
    - `displayName` — Business name
    - `formattedAddress` — Full address
    - `websiteUri` — Website URL ✅
    - `nationalPhoneNumber` — Phone
    - `priceLevel` — Price tier ✅
    - `rating` + `userRatingCount`
    - `regularOpeningHours`
    - `businessStatus`
    """)

# ── Main Content ──────────────────────────────────────────────────────────────
if not search_btn:
    st.info("👈 Enter your API key and location in the sidebar, then click **Search Competitors**.")
    st.stop()

if not api_key.strip():
    st.error("❌ Please enter your Google Places API key in the sidebar.")
    st.stop()

# ── API Call ──────────────────────────────────────────────────────────────────
with st.spinner("Searching Google Places..."):
    try:
        resp = search_nearby_competitors(api_key.strip(), lat, lng, radius)
    except requests.exceptions.Timeout:
        st.error("❌ Request timed out. Check your internet connection.")
        st.stop()
    except Exception as e:
        st.error(f"❌ Request failed: {e}")
        st.stop()

# ── API Error Handling ────────────────────────────────────────────────────────
if resp.status_code != 200:
    st.error(f"❌ API Error **{resp.status_code}**")
    try:
        err_data = resp.json()
        err_msg = err_data.get("error", {}).get("message", resp.text)
        st.code(err_msg, language="text")
        if resp.status_code == 403:
            st.warning("💡 **Fix**: Enable **Places API (New)** in Google Cloud Console → APIs & Services → Library")
        elif resp.status_code == 400:
            st.warning("💡 **Fix**: Check your API key is valid and has Places API enabled.")
    except Exception:
        st.code(resp.text, language="text")
    st.stop()

data = resp.json()
places = data.get("places", [])

# ── Raw JSON ──────────────────────────────────────────────────────────────────
if show_raw:
    with st.expander("📦 Raw API Response", expanded=False):
        st.json(data)

# ── Results ───────────────────────────────────────────────────────────────────
if not places:
    st.warning(f"No car wash businesses found within {radius}m of ({lat}, {lng}).")
    st.stop()

# Summary metrics
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("Competitors Found", len(places))
with col2:
    with_website = sum(1 for p in places if p.get("websiteUri"))
    st.metric("Have Website", with_website)
with col3:
    with_price = sum(1 for p in places if p.get("priceLevel"))
    st.metric("Have Price Level", with_price)
with col4:
    ratings = [p["rating"] for p in places if p.get("rating")]
    avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else 0
    st.metric("Avg Rating", f"⭐ {avg_rating}" if avg_rating else "N/A")

st.markdown(f"### 🗺️ Competitor Map — {radius/1000:.1f} km radius")

# ── Folium Map ────────────────────────────────────────────────────────────────
def build_competitor_map(center_lat, center_lng, radius_m, places_data):
    m = folium.Map(
        location=[center_lat, center_lng],
        zoom_start=14,
        tiles="CartoDB positron",
    )

    # Search radius ring
    folium.Circle(
        location=[center_lat, center_lng],
        radius=float(radius_m),
        color="#6366f1",
        fill=True,
        fill_opacity=0.05,
        weight=2,
        dash_array="8 5",
        tooltip=f"Search radius: {radius_m/1000:.1f} km",
    ).add_to(m)

    # Your location — blue star
    folium.Marker(
        location=[center_lat, center_lng],
        popup=folium.Popup(
            "<b style='color:#1d4ed8'>⭐ YOUR LOCATION</b><br><small>Search center</small>",
            max_width=220,
        ),
        tooltip="⭐ Your Location",
        icon=folium.Icon(color="blue", icon="star", prefix="fa"),
    ).add_to(m)

    # Competitor markers
    for i, place in enumerate(places_data, 1):
        name      = place.get("displayName", {}).get("text", "Unknown")
        loc       = place.get("location", {})
        p_lat     = loc.get("latitude")
        p_lng     = loc.get("longitude")
        if p_lat is None or p_lng is None:
            continue

        address   = place.get("formattedAddress", "")
        rating    = place.get("rating", None)
        rev_count = place.get("userRatingCount", 0)
        website   = place.get("websiteUri", None)
        price_raw = place.get("priceLevel", None)
        status    = place.get("businessStatus", "UNKNOWN")

        price_str  = format_price_level(price_raw) if price_raw else ""
        rating_str = f"⭐ {rating} ({rev_count:,} reviews)" if rating else "No rating"
        web_str    = f"<br>🌐 <a href='{website}' target='_blank'>Website</a>" if website else ""
        status_str = "✅ Open" if status == "OPERATIONAL" else "❌ Closed"

        popup_html = (
            f"<b>#{i} {name}</b><br>"
            f"{status_str}<br>"
            f"{rating_str}<br>"
            f"{price_str}"
            f"<br>📍 <small>{address}</small>"
            f"{web_str}"
        )

        # Green = high-rated (≥4.5), orange = mid (≥3.5), red = low/unknown
        if rating and rating >= 4.5:
            color = "green"
        elif rating and rating >= 3.5:
            color = "orange"
        else:
            color = "red"

        folium.Marker(
            location=[p_lat, p_lng],
            popup=folium.Popup(popup_html, max_width=280),
            tooltip=f"{'🟢' if color == 'green' else '🟠' if color == 'orange' else '🔴'} #{i} {name}",
            icon=folium.Icon(color=color, icon="tint", prefix="fa"),
        ).add_to(m)

    return m

comp_map = build_competitor_map(lat, lng, radius, places)
st_folium(comp_map, width="100%", height=500, returned_objects=[], key="competitor_map")

st.caption("🔵 Blue star = your location · 🟢 Green = highly rated (≥4.5) · 🟠 Orange = mid-rated · 🔴 Red = lower/unknown rating")

st.divider()
st.markdown(f"### 🏪 Competitor Details — {radius/1000:.1f} km radius")

# ── Cards ─────────────────────────────────────────────────────────────────────
for i, place in enumerate(places, 1):
    name      = place.get("displayName", {}).get("text", "Unknown")
    address   = place.get("formattedAddress", "N/A")
    website   = place.get("websiteUri", None)
    phone     = place.get("nationalPhoneNumber", "N/A")
    rating    = place.get("rating", None)
    rev_count = place.get("userRatingCount", 0)
    price_raw = place.get("priceLevel", None)
    status    = place.get("businessStatus", "UNKNOWN")
    ptype     = place.get("primaryTypeDisplayName", {}).get("text", "Car Wash")
    hours     = place.get("regularOpeningHours", None)

    price_display = format_price_level(price_raw)
    status_badge  = "badge-open" if status == "OPERATIONAL" else "badge-closed"
    status_text   = "Open" if status == "OPERATIONAL" else "Closed/Unknown"

    rating_badge = f'<span class="badge badge-rating">⭐ {rating} ({rev_count:,} reviews)</span>' if rating else ""
    price_badge  = f'<span class="badge badge-price">{price_display}</span>' if price_raw else ""
    stat_badge   = f'<span class="badge {status_badge}">{status_text}</span>'

    website_html = (
        f'<div class="info-row">🌐 <a href="{website}" target="_blank">{website}</a></div>'
        if website else
        '<div class="info-row" style="color:#ef4444;">🌐 No website listed</div>'
    )

    hours_html = ""
    if hours:
        weekday = hours.get("weekdayDescriptions", [])
        if weekday:
            hours_list = "<br>".join(weekday)
            hours_html = f'<details style="color:#94a3b8;font-size:0.82rem;margin-top:8px;"><summary>🕐 Opening Hours</summary><div style="margin-top:6px;">{hours_list}</div></details>'

    st.markdown(f"""
    <div class="competitor-card">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;">
            <div>
                <div class="card-title">#{i} {name}</div>
                <div class="card-type">{ptype}</div>
            </div>
            <div style="text-align:right;">{stat_badge}{rating_badge}</div>
        </div>
        {price_badge}
        <div class="info-row">📍 {address}</div>
        <div class="info-row">📞 {phone}</div>
        {website_html}
        {hours_html}
    </div>
    """, unsafe_allow_html=True)

# ── Summary Table ─────────────────────────────────────────────────────────────
st.divider()
st.markdown("### 📊 Quick Comparison Table")

table_data = []
for i, place in enumerate(places, 1):
    name       = place.get("displayName", {}).get("text", "Unknown")
    website    = place.get("websiteUri", "—")
    rating     = place.get("rating", "—")
    rev_count  = place.get("userRatingCount", "—")
    price_raw  = place.get("priceLevel", None)
    price_disp = format_price_level(price_raw) if price_raw else "—"
    address    = place.get("formattedAddress", "—")

    table_data.append({
        "#":           i,
        "Business":    name,
        "Price Level": price_disp,
        "Rating":      rating,
        "Reviews":     rev_count,
        "Website":     website,
        "Address":     address,
    })

st.dataframe(table_data, use_container_width=True, hide_index=True)

# ── What's missing ────────────────────────────────────────────────────────────
st.divider()
with st.expander("💡 What Google Places API can and cannot tell you", expanded=True):
    st.markdown("""
    | Data Point | Google Places API | Alternative |
    |---|---|---|
    | Business name | ✅ Yes | — |
    | Address | ✅ Yes | — |
    | Website URL | ✅ Yes | — |
    | Phone number | ✅ Yes | — |
    | Rating & reviews | ✅ Yes | — |
    | Price *level* ($/$$/$$$) | ✅ Yes (categorical only) | — |
    | **Actual service prices** | ❌ No | Scrape competitor websites |
    | Opening hours | ✅ Yes | — |
    | Photos | ✅ Yes (separate API call) | — |
    | Review text | ✅ Yes (Place Details call) | — |

    **To get actual prices**, you would need to:
    1. Collect `websiteUri` from Places API (done above ✅)
    2. Use `requests` + `BeautifulSoup` to scrape each competitor's pricing page
    3. Or use a paid scraping service / LLM to extract structured price data from their site
    """)
