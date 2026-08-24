import os
import base64
from dotenv import load_dotenv
from groq import Groq
from playwright.sync_api import sync_playwright

load_dotenv()

groq_key = os.getenv("GROQ_API_KEY")
print("Groq key loaded:", bool(groq_key))

url = "https://whitewatercw.com/locations/cedar-park"
screenshot_path = "test_whitewater.png"

with sync_playwright() as p:
    browser = None
    # Try firefox first, then webkit, then chromium channel chrome
    for b_type in [p.firefox, p.webkit, p.chromium]:
        try:
            print(f"Trying launch with {b_type.name}...")
            browser = b_type.launch(headless=True)
            print(f"Successfully launched {b_type.name}!")
            break
        except Exception as e:
            print(f"Failed to launch {b_type.name}: {e}")

    if not browser:
        print("Could not launch any Playwright browser.")
        exit(1)

    page = browser.new_page(viewport={"width": 1280, "height": 1600})
    print(f"Navigating to {url}...")
    try:
        page.goto(url, wait_until="networkidle", timeout=30000)
    except Exception as e:
        print("Navigation warning:", e)
    
    page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2);")
    page.wait_for_timeout(2000)
    page.evaluate("window.scrollTo(0, 0);")
    page.wait_for_timeout(1000)
    
    page.screenshot(path=screenshot_path, full_page=True)
    browser.close()
    print(f"Screenshot saved to {screenshot_path}")

client = Groq(api_key=groq_key)
with open(screenshot_path, "rb") as image_file:
    base64_image = base64.b64encode(image_file.read()).decode('utf-8')

prompt = """Extract all car wash packages, single wash prices, unlimited monthly membership prices, and included features shown anywhere on the page or in photo banners/graphics. Return strictly JSON."""

try:
    response = client.chat.completions.create(
        model="llama-3.2-11b-vision-preview",
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}"
                        },
                    },
                ],
            }
        ],
        temperature=0.1,
        max_tokens=1000,
    )
    print("\n--- VISION RESPONSE ---")
    print(response.choices[0].message.content)
except Exception as e:
    print("Groq Vision Error:", e)
