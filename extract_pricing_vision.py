"""
Standalone Car Wash Pricing Extractor (Robust Method 2 Pipeline)
----------------------------------------------------------------
1. Renders full webpage via Playwright (Firefox headless).
2. Extracts DOM text and checks for pricing sub-links (/pricing, /wash-plans, /unlimited, etc.).
3. Scrapes image elements, photo banners, and menu flyers.
4. Runs EasyOCR on photo banners to extract text embedded inside images.
5. Synthesizes DOM text + OCR text and feeds it to Groq Llama 3.3 70B for JSON price extraction.
"""

import os
import re
import json
import urllib.parse
import requests
from typing import Dict, Any, List, Tuple
from dotenv import load_dotenv
from groq import Groq
from playwright.sync_api import sync_playwright
import easyocr

load_dotenv()

# List of target car wash competitors provided by user
TARGET_COMPETITORS = [
    {
        "name": "WhiteWater Express Car Wash (Cedar Park)",
        "url": "https://whitewatercw.com/locations/cedar-park",
        "address": "1312 N Bell Blvd, Cedar Park, TX 78613, USA",
    },
    {
        "name": "GO Car Wash (620)",
        "url": "https://gocarwash.com/locations/620",
        "address": "15518 Ranch Rd 620 N, Austin, TX 78717, USA",
    },
    {
        "name": "Surf Thru Express Car Wash",
        "url": "https://surfthruexpress.com/",
        "address": "13200 Ranch Rd 620 N, Austin, TX 78717, USA",
    },
    {
        "name": "Leander Laundry & Car Wash",
        "url": "https://www.leanderlaundrytx.com/",
        "address": "105 Sonny Dr, Leander, TX 78641, USA",
    },
    {
        "name": "GO Car Wash (Lakeline)",
        "url": "https://gocarwash.com/locations/lakeline",
        "address": "1900 S Lakeline Blvd, Cedar Park, TX 78613, USA",
    },
    {
        "name": "WhiteWater Express Car Wash (Round Rock)",
        "url": "https://whitewatercw.com/locations/round-rock",
        "address": "651 University Blvd, Round Rock, TX 78665, USA",
    },
    {
        "name": "GO Car Wash (Round Rock)",
        "url": "https://gocarwash.com/location/roundrock/?referrer=listings",
        "address": "615 E Palm Valley Blvd, Round Rock, TX 78664, USA",
    },
    {
        "name": "Palms Car Wash (Research Blvd)",
        "url": "http://www.palmscarwash.com/",
        "address": "13691 Research Blvd, Austin, TX 78750, USA",
    },
    {
        "name": "The Wash Tub (Round Rock)",
        "url": "http://washtub.com/",
        "address": "1001 E Palm Valley Blvd, Round Rock, TX 78664, USA",
    },
    {
        "name": "Mister Car Wash (Round Rock)",
        "url": "https://mistercarwash.com/store/round-rock/?utm_source=google&utm_medium=organic&utm_campaign=gbp",
        "address": "2720 I-35, Round Rock, TX 78681, USA",
    },
    {
        "name": "Xpress Carwash",
        "url": "",
        "address": "6508 McNeil Dr, Austin, TX 78729, USA",
    },
    {
        "name": "Mister Car Wash (Gattis)",
        "url": "https://mistercarwash.com/store/gattis/?utm_source=google&utm_medium=organic&utm_campaign=gbp",
        "address": "1821 Gattis School Rd, Round Rock, TX 78664, USA",
    },
    {
        "name": "Club Car Wash (Georgetown)",
        "url": "https://clubcarwash.com/csp/en/locations/rapid-georgetown-2-r08?id=ccw_location_details&sys_id=71a6592ec3c8221031dc3ffc050131a2&utm_source=google&utm_medium=organic&utm_campaign=gbp&utm_content=R08",
        "address": "1311 W University Ave, Georgetown, TX 78628, USA",
    },
    {
        "name": "Island Shine Car Wash LLC",
        "url": "http://islandshinecarwash.com/",
        "address": "11885 Jollyville Rd, Austin, TX 78759, USA",
    },
    {
        "name": "GO Car Wash (Pflugerville)",
        "url": "https://gocarwash.com/locations/pflugerville",
        "address": "1300 W Pflugerville Pkwy, Round Rock, TX 78664, USA",
    },
    {
        "name": "Grand Washes",
        "url": "",
        "address": "1497 Grand Ave Pkwy, Pflugerville, TX 78660, USA",
    },
    {
        "name": "Mister Car Wash (Pflugerville)",
        "url": "https://mistercarwash.com/store/pflugerville/?utm_source=google&utm_medium=organic&utm_campaign=gbp",
        "address": "15400 FM1825, Pflugerville, TX 78660, USA",
    },
    {
        "name": "Palms Car Wash (Parmer Ln)",
        "url": "https://www.palmscarwash.com/",
        "address": "2011 W Parmer Ln, Austin, TX 78727, USA",
    },
]

PRICING_SUBPATHS = ["pricing", "packages", "wash-plans", "unlimited", "membership", "services", "menu"]

PROMPT_TEMPLATE = """You are an expert car wash industry analyst.
Analyze the following extracted text from a car wash competitor's website (including text extracted via OCR from their photo banners and image flyers).

Website Name: {comp_name}
Target URL: {url}

Extracted Page & Banner Text:
\"\"\"
{combined_text}
\"\"\"

Task:
Extract all single wash packages, unlimited monthly memberships, single wash ASP (Average Selling Price = average of single wash package prices), and membership ASP.

Return ONLY a raw, valid JSON object matching this structure:
{{
  "car_wash_name": "{comp_name}",
  "pricing_found": true,
  "single_washes": [
    {{"name": "Basic Wash", "price": "$10.00", "details": "Includes exterior wash and dry"}}
  ],
  "unlimited_memberships": [
    {{"name": "Unlimited Basic", "price": "$25.00/mo", "details": "Unlimited basic washes"}}
  ],
  "asp_single_wash": 10.00,
  "asp_membership": 25.00,
  "notes": "Any notes on promotional pricing or discounts"
}}

If no pricing data is found, return:
{{
  "car_wash_name": "{comp_name}",
  "pricing_found": false,
  "single_washes": [],
  "unlimited_memberships": [],
  "asp_single_wash": null,
  "asp_membership": null,
  "notes": "No pricing found in text or photo banners"
}}
"""

def extract_image_urls_from_page(page, base_url: str) -> List[str]:
    """Finds all candidate image banner URLs in DOM and CSS styles."""
    img_urls = set()
    try:
        # Extract <img> src and srcset
        imgs = page.query_selector_all("img")
        for img in imgs:
            src = img.get_attribute("src") or img.get_attribute("data-src")
            if src:
                full_url = urllib.parse.urljoin(base_url, src)
                if any(ext in full_url.lower() for ext in [".png", ".jpg", ".jpeg", ".webp"]):
                    img_urls.add(full_url)
        
        # Extract CSS background-images
        bg_imgs = page.evaluate("""() => {
            const urls = [];
            const elements = document.querySelectorAll('*');
            for (let el of elements) {
                const bg = window.getComputedStyle(el).backgroundImage;
                if (bg && bg.startsWith('url(')) {
                    let u = bg.replace(/^url\\(['"]?/, '').replace(/['"]?\\)$/, '');
                    urls.push(u);
                }
            }
            return urls;
        }""")
        for u in bg_imgs:
            if u:
                full_url = urllib.parse.urljoin(base_url, u)
                if any(ext in full_url.lower() for ext in [".png", ".jpg", ".jpeg", ".webp"]):
                    img_urls.add(full_url)
    except Exception as e:
        print(f"    Warning parsing image elements: {e}")
    
    # Filter out icons, small logos, tracking pixels
    filtered = []
    for u in img_urls:
        lu = u.lower()
        if any(skip in lu for skip in ["logo", "icon", "fav", "svg", "facebook", "instagram", "twitter"]):
            continue
        filtered.append(u)
    return filtered[:8]  # Limit to top 8 candidate banner images per site

def run_ocr_on_banner_images(image_urls: List[str], ocr_reader: easyocr.Reader) -> str:
    """Downloads candidate banner images and extracts embedded text using EasyOCR."""
    ocr_results = []
    os.makedirs("temp_banners", exist_ok=True)
    
    for idx, url in enumerate(image_urls, 1):
        try:
            resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code != 200 or len(resp.content) < 5000:
                continue
            
            ext = ".png" if ".png" in url.lower() else ".jpg"
            img_path = f"temp_banners/banner_{idx}{ext}"
            with open(img_path, "wb") as f:
                f.write(resp.content)
            
            text_lines = ocr_reader.readtext(img_path, detail=0)
            clean_text = " ".join(text_lines).strip()
            if len(clean_text) > 15:
                ocr_results.append(f"[Photo Banner Image OCR Result]: {clean_text}")
        except Exception:
            continue
    return "\n".join(ocr_results)

def scrape_car_wash_pricing(comp: Dict[str, str], playwright_inst, ocr_reader: easyocr.Reader, groq_client: Groq) -> Dict[str, Any]:
    c_name = comp["name"]
    url = comp["url"]
    print(f"\n🌊 Processing: {c_name}")
    print(f"   URL: {url}")
    
    if not url:
        print("   ⚠️ No URL provided, skipping web scrape.")
        return {
            "car_wash_name": c_name,
            "url": "",
            "pricing_found": False,
            "single_washes": [],
            "unlimited_memberships": [],
            "asp_single_wash": None,
            "asp_membership": None,
            "notes": "No website URL provided"
        }

    browser = playwright_inst.firefox.launch(headless=True)
    context = browser.new_context(
        viewport={"width": 1280, "height": 1800},
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    page = context.new_page()
    
    combined_dom_text = ""
    target_scrape_url = url
    candidate_img_urls = []

    try:
        page.goto(url, wait_until="domcontentloaded", timeout=15000)
        page.wait_for_timeout(2000)
        
        # Scroll to trigger lazy loading of image banners
        page.evaluate("window.scrollTo(0, document.body.scrollHeight / 3);")
        page.wait_for_timeout(1000)
        page.evaluate("window.scrollTo(0, (document.body.scrollHeight / 3) * 2);")
        page.wait_for_timeout(1000)
        
        # Check if page has sub-links to pricing pages if main page is sparse
        links = page.evaluate("""() => {
            return Array.from(document.querySelectorAll('a'))
                .map(a => ({ href: a.href, text: a.innerText }))
                .filter(a => a.href && a.href.startsWith('http'));
        }""")
        
        pricing_sublink = None
        for l in links:
            href_lower = l["href"].lower()
            text_lower = l["text"].lower()
            if any(sp in href_lower or sp in text_lower for sp in PRICING_SUBPATHS):
                if href_lower != url.rstrip("/").lower():
                    pricing_sublink = l["href"]
                    break
        
        if pricing_sublink:
            print(f"   Sub-pricing link found: {pricing_sublink}")
            try:
                page.goto(pricing_sublink, wait_until="domcontentloaded", timeout=12000)
                page.wait_for_timeout(1500)
                target_scrape_url = pricing_sublink
            except Exception:
                pass
        
        # Extract visible DOM text
        combined_dom_text = page.evaluate("() => document.body.innerText")
        candidate_img_urls = extract_image_urls_from_page(page, target_scrape_url)
        browser.close()
    except Exception as e:
        print(f"   ❌ Page loading failed: {e}")
        try:
            browser.close()
        except Exception:
            pass

    # Run OCR on candidate photo banners
    print(f"   📷 Found {len(candidate_img_urls)} potential photo banners. Running EasyOCR...")
    ocr_banner_text = run_ocr_on_banner_images(candidate_img_urls, ocr_reader)
    if ocr_banner_text:
        print(f"   ✨ Extracted text from photo banners!")

    full_context = f"{combined_dom_text}\n\n{ocr_banner_text}".strip()
    if len(full_context) > 8000:
        full_context = full_context[:8000]

    if not full_context or len(full_context) < 30:
        return {
            "car_wash_name": c_name,
            "url": target_scrape_url,
            "pricing_found": False,
            "single_washes": [],
            "unlimited_memberships": [],
            "asp_single_wash": None,
            "asp_membership": None,
            "notes": "Could not access website text or photo banners"
        }

    # Pass synthesized text to Groq LLM
    print("   🧠 Sending DOM + Photo Banner OCR text to Groq LLM...")
    prompt = PROMPT_TEMPLATE.format(comp_name=c_name, url=target_scrape_url, combined_text=full_context[:3500])
    
    try:
        res = groq_client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=1000,
        )
        raw_resp = res.choices[0].message.content.strip()
        json_match = re.search(r"\{[\s\S]*\}", raw_resp)
        if json_match:
            try:
                parsed_data = json.loads(json_match.group(0))
            except Exception:
                import json_repair
                parsed_data = json_repair.loads(json_match.group(0))
            parsed_data["scraped_url"] = target_scrape_url
            return parsed_data
        else:
            raise ValueError(f"No JSON object found in response: {raw_resp[:100]}")
    except Exception as e:
        print(f"   ⚠️ LLM processing error: {e}")
        return {
            "car_wash_name": c_name,
            "scraped_url": target_scrape_url,
            "pricing_found": False,
            "single_washes": [],
            "unlimited_memberships": [],
            "asp_single_wash": None,
            "asp_membership": None,
            "notes": f"LLM parsing failed: {e}"
        }

def main():
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        print("❌ Error: GROQ_API_KEY missing from environment or .env file.")
        return

    print("🚀 Initializing EasyOCR Engine and Groq Client...")
    ocr_reader = easyocr.Reader(['en'], gpu=False)
    groq_client = Groq(api_key=groq_api_key)
    
    final_results = []
    output_filename = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pricing_results_vision.json")
    
    with sync_playwright() as p:
        for comp in TARGET_COMPETITORS:
            res = scrape_car_wash_pricing(comp, p, ocr_reader, groq_client)
            final_results.append(res)

    with open(output_filename, "w") as f:
        json.dump(final_results, f, indent=2)
        f.flush()
        os.fsync(f.fileno())

    print("\n" + "=" * 105)
    print(f"{'Competitor Name':<38} | {'Single Wash ASP':<16} | {'Membership ASP':<16} | {'Status':<12} | {'Scraped URL'}")
    print("=" * 105)
    for item in final_results:
        name = item.get("car_wash_name", "")[:36]
        sw_asp = f"${item.get('asp_single_wash'):.2f}" if item.get("asp_single_wash") is not None else "—"
        mem_asp = f"${item.get('asp_membership'):.2f}" if item.get("asp_membership") is not None else "—"
        status = "✅ Found" if item.get("pricing_found") else "❌ No Price"
        scraped_url = item.get("scraped_url", "")[:35]
        print(f"{name:<38} | {sw_asp:<16} | {mem_asp:<16} | {status:<12} | {scraped_url}")
    print("=" * 105)
    print(f"\n🎉 Extraction finished! Full results saved to `{output_filename}`\n")

if __name__ == "__main__":
    main()
