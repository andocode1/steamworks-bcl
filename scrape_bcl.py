import asyncio
import html as html_lib
import json
import os
import re
import sys
import time
from datetime import datetime
import pytz
from playwright.async_api import async_playwright

STARTING_REGION = "Sea-to-Sky, North Shore & Sunshine Coast"

REGION_ORDER = [
    "Sea-to-Sky, North Shore & Sunshine Coast",
    "Vancouver",
    "Burnaby, New West & Tri-Cities",
    "South of Fraser (Richmond / Surrey / Langley)",
    "Fraser Valley (East)",
    "Vancouver Island — South (Victoria)",
    "Vancouver Island — Mid & North",
    "Okanagan & Similkameen",
    "Thompson, Shuswap & Cariboo",
    "Kootenays & Rockies",
    "Northern BC",
    "Other BC",
]

CITY_TO_REGION = {}
_REGION_CITIES = {
    "Sea-to-Sky, North Shore & Sunshine Coast": [
        "pemberton", "whistler", "squamish", "west vancouver", "north vancouver",
        "gibsons", "sechelt", "madeira park", "pender harbour", "powell river", "bowen island",
    ],
    "Vancouver": ["vancouver", "ubc"],
    "Burnaby, New West & Tri-Cities": [
        "burnaby", "new westminster", "coquitlam", "port coquitlam", "port moody",
        "pitt meadows", "maple ridge", "anmore", "belcarra",
    ],
    "South of Fraser (Richmond / Surrey / Langley)": [
        "richmond", "delta", "tsawwassen", "ladner", "surrey", "white rock", "langley", "cloverdale",
    ],
    "Fraser Valley (East)": [
        "abbotsford", "mission", "chilliwack", "aldergrove", "agassiz", "hope", "harrison hot springs",
    ],
    "Vancouver Island — South (Victoria)": [
        "victoria", "saanich", "sidney", "langford", "colwood", "view royal", "esquimalt",
        "oak bay", "sooke", "mill bay", "ganges", "salt spring island", "pender island",
        "mayne island", "galiano island", "saturna island", "gabriola island", "brentwood bay",
    ],
    "Vancouver Island — Mid & North": [
        "duncan", "lake cowichan", "chemainus", "ladysmith", "nanaimo", "parksville",
        "qualicum beach", "port alberni", "ucluelet", "tofino", "courtenay", "comox",
        "cumberland", "campbell river", "gold river", "port mcneill", "port hardy",
        "alert bay", "tahsis", "quadra island", "cortes island", "hornby island", "denman island",
    ],
    "Okanagan & Similkameen": [
        "kelowna", "west kelowna", "westbank", "lake country", "vernon", "armstrong",
        "enderby", "lumby", "peachland", "summerland", "penticton", "oliver", "osoyoos",
        "keremeos", "princeton", "winfield", "ok falls", "okanagan falls",
    ],
    "Thompson, Shuswap & Cariboo": [
        "kamloops", "sun peaks", "merritt", "salmon arm", "sicamous", "sorrento", "chase",
        "clearwater", "barriere", "ashcroft", "cache creek", "lillooet", "lytton",
        "100 mile house", "williams lake", "quesnel", "wells", "bella coola", "logan lake",
    ],
    "Kootenays & Rockies": [
        "revelstoke", "golden", "invermere", "radium hot springs", "kimberley", "cranbrook",
        "fernie", "sparwood", "elkford", "creston", "nelson", "castlegar", "trail",
        "rossland", "grand forks", "greenwood", "nakusp", "kaslo", "new denver", "salmo", "fruitvale",
    ],
    "Northern BC": [
        "prince george", "vanderhoof", "fort st. james", "fort st james", "fraser lake",
        "burns lake", "houston", "smithers", "hazelton", "new hazelton", "terrace", "kitimat",
        "prince rupert", "stewart", "mackenzie", "chetwynd", "tumbler ridge", "dawson creek",
        "fort st. john", "fort st john", "fort nelson", "valemount", "mcbride", "dease lake",
        "atlin", "daajing giids", "queen charlotte", "masset", "sandspit",
    ],
}
for _reg, _cities in _REGION_CITIES.items():
    for _c in _cities:
        CITY_TO_REGION[_c] = _reg

SEA_TO_SKY_ORDER = [
    ("PEMBERTON", "Pemberton", "Pemberton"),
    ("WHISTLER MARKET PLACE", "Whistler Marketplace", "Whistler"),
    ("WHISTLER", "Whistler Village", "Whistler"),
    ("WHISTLER CREEKSIDE", "Whistler Creekside", "Whistler"),
    ("SQUAMISH", "Squamish", "Squamish"),
    ("CAULFEILD", "Caulfeild", "West Vancouver"),
    ("AMBLESIDE", "Ambleside", "West Vancouver"),
    ("PARK ROYAL", "Park Royal", "West Vancouver"),
    ("WESTVIEW", "Westview", "North Vancouver"),
    ("CAPILANO MALL", "Capilano Mall", "North Vancouver"),
    ("LYNN VALLEY", "Lynn Valley", "North Vancouver"),
    ("ESPLANADE", "Esplanade", "North Vancouver"),
    ("DOLLARTON", "Dollarton", "North Vancouver"),
    ("GIBSONS", "Gibsons", "Gibsons"),
    ("SECHELT", "Sechelt", "Sechelt"),
    ("MADEIRA PARK", "Madeira Park", "Madeira Park"),
    ("POWELL RIVER", "Powell River", "Powell River"),
]
STS_RANK = {sid: idx for idx, (sid, _, _) in enumerate(SEA_TO_SKY_ORDER)}

STORE_ALIASES = {
    "WHISTLER MARKETPLACE": "WHISTLER MARKET PLACE",
    "WHISTLER VILLAGE": "WHISTLER",
    "CREEKSIDE": "WHISTLER CREEKSIDE",
    "CAPILANO": "CAPILANO MALL",
}
DISPLAY_OVERRIDES = {sid: disp for sid, disp, _ in SEA_TO_SKY_ORDER}

GROUP_ORDER = [
    "LTO (On Sale)",
    "8x355ml Packs",
    "8x473ml Packs",
    "12 & 15 Packs",
    "473ml Singles",
    "Non-Alc 6-Packs",
    "Other",
]

MANUAL_LTO_SKUS = set()

CLEAN_LABELS = {
    "51210":  "Flagship IPA 8x355ml",
    "171617": "Hazy Pale 8x355ml",
    "289716": "John Oliver IPA 8x355ml",
    "289635": "John Oliver Lager 8x355ml",
    "111787": "Pale Ale 8x355ml",
    "102395": "Pilsner 8x355ml",
    "711686": "West Coast IPA 8x355ml",
    "153136": "Lions Gate Lager 8x355ml",
    "262422": "Halo Light IPA 8x355ml",
    "365161": "Steelhead Lager 8x355ml",
    "862375": "Classic Mash-Up 8x473ml",
    "763287": "Flagship IPA 8x473ml",
    "119523": "Hoppy Mash-Up 8x473ml",
    "46075":  "John Oliver Lager 15 pack",
    "311991": "Flagship IPA 15 pack",
    "463089": "Pilsner 15 pack",
    "239646": "Steelhead Lager 15 pack",
    "43334":  "12 Beers of Xmas 12 pack",
    "383573": "John Oliver Mix 12 pack",
    "175370": "Lions Gate Lager 12 pack",
    "62263":  "Mash-Up 12 pack",
    "724347": "Non-Alc Lions Gate 6x355ml",
    "189053": "Flagship IPA 473ml",
    "323612": "Grapefruit Radler 473ml",
    "132495": "Hazy Pale 473ml",
    "73387":  "Heroica Red 473ml",
    "348587": "John Oliver Bold 473ml",
    "551937": "Kolsch 473ml",
    "652735": "Pale Ale 473ml",
    "585182": "Pilsner 473ml",
    "436320": "Pumpkin Ale 473ml",
    "408705": "Salted Chocolate 473ml",
    "708756": "Triple Berry Sour 473ml",
    "711692": "West Coast IPA 473ml",
    "239643": "Steelhead Lager 473ml",
    "657762": "Rascal Ginger 473ml",
    "365329": "Rascal Paloma 473ml",
}

HIGH_DIST_PROBE_SKUS = ["102395", "51210", "189053", "862375", "46075", "171617"]
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

NOISE_LINE_RE = re.compile(
    r"^(OPEN NOW|CLOSED|DIRECTIONS|MORE DETAILS|STORE HOURS|SHOW MAP|FILTERS|RESET|WHERE TO BUY|"
    r"WE FOUND \d+|PLEASE CALL|SIGNATURE STORES|COLD ZONE|OPEN SUNDAYS|PRODUCT CONSULTANT|"
    r"\d{3}[-.\s]\d{3}[-.\s]\d{4}|\d{1,2}:\d{2}\s*(AM|PM))",
    re.I,
)
ADDR_LINE_RE = re.compile(
    r"^(#|UNIT\b|SUITE\b|STE\b|BLDG\b|BUILDING\b|BOX\b|P\.?O\.?\s*BOX\b|LOT\b|RR\s*\d|\d+)",
    re.I,
)
CITY_LINE_RE = re.compile(r"^([A-Za-z0-9 .'\-]+?),\s*BC(?:\s+[A-Z]\d[A-Z]\s*\d[A-Z]\d)?$", re.I)
NUM_IN_STOCK_RE = re.compile(r"\b\d+\s+IN\s+STOCK\b", re.I)


def canonical_store_id(raw_name):
    s = re.sub(r"\b\d+\s+IN\s+STOCK\b", "", str(raw_name or ""), flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" -:|").upper()
    return STORE_ALIASES.get(s, s)


def pretty_store_name(store_id):
    if store_id in DISPLAY_OVERRIDES:
        return DISPLAY_OVERRIDES[store_id]
    titled = store_id.title()
    for abbr in ["Ubc", "Bcls", "Bc", "Hwy", "Sw", "Nw", "Se", "Ne", "St."]:
        titled = re.sub(rf"\b{abbr}\b", abbr.upper() if abbr != "St." else "St.", titled)
    return titled


def assign_region(store_id, city):
    if store_id in STS_RANK:
        return "Sea-to-Sky, North Shore & Sunshine Coast"
    c_key = re.sub(r"\s+", " ", str(city or "")).strip().lower()
    if c_key in CITY_TO_REGION:
        return CITY_TO_REGION[c_key]
    for known_city, reg in CITY_TO_REGION.items():
        if known_city in c_key or known_city in store_id.lower():
            return reg
    return "Other BC"


def detect_lto_and_price(src):
    reg_price = None
    cur_price = None
    savings = 0.0
    explicit_sale = False

    def walk(node):
        nonlocal reg_price, cur_price, savings, explicit_sale
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            for k, v in node.items():
                kl = k.lower()
                if "wholesale" in kl:
                    continue
                if kl in ("regularprice", "regular_price", "listprice", "originalprice"):
                    try:
                        val = float(v)
                        if val > 0:
                            reg_price = val
                    except (TypeError, ValueError):
                        pass
                elif kl in ("currentprice", "current_price", "saleprice", "sale_price", "displayprice", "price"):
                    try:
                        val = float(v)
                        if val > 0 and (cur_price is None or val < cur_price):
                            cur_price = val
                    except (TypeError, ValueError):
                        pass
                elif any(w in kl for w in ["saving", "discount", "pricereduction", "price_reduction"]):
                    try:
                        val = float(v)
                        if val > savings:
                            savings = val
                    except (TypeError, ValueError):
                        pass
                elif kl in ("onsale", "on_sale", "islto", "is_lto", "limitedtimeoffer", "islimitedtimeoffer"):
                    if (isinstance(v, bool) and v) or (isinstance(v, str) and v.strip().lower() in ("true", "yes", "1")):
                        explicit_sale = True
                elif kl in ("saleend", "sale_end", "saleenddate", "sale_end_date", "ltoend", "lto_end"):
                    if isinstance(v, str) and v.strip().lower() not in ("", "0", "false", "none", "null"):
                        explicit_sale = True
                if isinstance(v, (dict, list)):
                    walk(v)

    walk(src)
    if reg_price is not None and cur_price is not None:
        is_lto = cur_price < reg_price - 0.001
    else:
        is_lto = (savings > 0.001) or explicit_sale

    sale_tag = f"${cur_price:.2f}" if (is_lto and cur_price is not None) else ""
    return is_lto, sale_tag


def auto_format_label(sku, src):
    if sku in CLEAN_LABELS:
        return CLEAN_LABELS[sku]
    raw_name = str(src.get("name") or src.get("title") or f"SKU {sku}").strip()
    name = re.sub(r"^STEAMWORKS\s*[-:]\s*", "", raw_name, flags=re.I)
    name = re.sub(r"\b(TALL\s*CANS?|8\s*CAN|12\s*CAN|15\s*CAN|CANS?|CAN)\b", "", name, flags=re.I)
    name = re.sub(r"\s+", " ", name).strip().title()
    name = re.sub(r"\bIpa\b", "IPA", name)
    units = src.get("unitsPerContainer") or src.get("containersPerPack") or src.get("packSize") or src.get("units")
    vol_raw = str(src.get("volume") or src.get("size") or src.get("containerSize") or "").lower()
    vol_ml = None
    m_ml = re.search(r"(\d+)\s*ml", vol_raw)
    if m_ml:
        vol_ml = int(m_ml.group(1))
    else:
        try:
            v_num = float(vol_raw)
            vol_ml = int(round(v_num * 1000)) if v_num < 10 else int(round(v_num))
        except (TypeError, ValueError):
            pass
    try:
        u_int = int(units) if units else 1
    except (TypeError, ValueError):
        u_int = 1
    if u_int in (12, 15):
        fmt = f"{u_int} pack"
    elif u_int > 1 and vol_ml:
        fmt = f"{u_int}x{vol_ml}ml"
    elif vol_ml:
        fmt = f"{vol_ml}ml"
    else:
        fmt = ""
    return f"{name} {fmt}".strip()


def base_pack_group(label):
    low = label.lower()
    if "non-alc" in low or "non alc" in low or "non-alcoholic" in low:
        return "Non-Alc 6-Packs"
    if re.search(r"8\s*x\s*355", low):
        return "8x355ml Packs"
    if re.search(r"8\s*x\s*473", low):
        return "8x473ml Packs"
    if re.search(r"\b(12|15)\s*(pack|pk|x)\b", low):
        return "12 & 15 Packs"
    if re.search(r"\b473\s*ml\b", low):
        return "473ml Singles"
    if re.search(r"\b6\s*(pack|pk|x)\b", low):
        return "Non-Alc 6-Packs"
    return "Other"


def extract_all_stores_from_text(raw):
    found = {}
    clean = html_lib.unescape(re.sub(r"<[^>]+>", "\n", raw or ""))
    lines = [re.sub(r"\s+", " ", l).strip() for l in clean.splitlines() if l.strip()]

    city_indices = [i for i, l in enumerate(lines) if CITY_LINE_RE.match(l)]
    for pos, ci in enumerate(city_indices):
        city = CITY_LINE_RE.match(lines[ci]).group(1).strip()
        prev_ci = city_indices[pos - 1] if pos > 0 else -1
        next_ci = city_indices[pos + 1] if pos + 1 < len(city_indices) else len(lines)

        store_name = ""
        name_idx = max(prev_ci + 1, ci - 5)
        for back in range(ci - 1, max(prev_ci, ci - 6), -1):
            cand = re.sub(r"\b\d+\s+IN\s+STOCK\b", "", lines[back], flags=re.I).strip(" -:|")
            if not cand or NOISE_LINE_RE.match(cand) or ADDR_LINE_RE.match(cand):
                continue
            store_name = cand
            name_idx = back
            break

        if not store_name:
            continue

        block_end = min(next_ci - 1 if next_ci < len(lines) else len(lines), ci + 7)
        qty = None
        for k in range(name_idx, max(name_idx + 1, block_end)):
            qm = re.search(r"(\d+)\s+IN\s+STOCK", lines[k], re.I)
            if qm:
                qty = int(qm.group(1))
                break

        if qty is not None:
            sid = canonical_store_id(store_name)
            if 2 <= len(sid) <= 55:
                found[sid] = (city, qty)
    return found


def extract_all_stores_from_json(obj, found=None):
    if found is None:
        found = {}
    if isinstance(obj, list):
        for item in obj:
            extract_all_stores_from_json(item, found)
    elif isinstance(obj, dict):
        if isinstance(obj.get("data"), str) and NUM_IN_STOCK_RE.search(obj["data"]):
            for sid, val in extract_all_stores_from_text(obj["data"]).items():
                found[sid] = val

        src_obj = obj.get("store") if isinstance(obj.get("store"), dict) else obj
        name_val = (
            src_obj.get("name")
            or src_obj.get("storeName")
            or src_obj.get("store_name")
            or src_obj.get("title")
            or src_obj.get("locationName")
        )
        qty_val = None
        for container in (obj, src_obj):
            for k, v in container.items():
                if any(w in k.lower() for w in ["qty", "quant", "stock", "avail", "inventory", "onhand"]):
                    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
                        qty_val = int(v)
                        break
                    elif isinstance(v, str) and v.strip().isdigit():
                        qty_val = int(v.strip())
                        break
            if qty_val is not None:
                break

        has_store_meta = any(
            k.lower() in ("city", "municipality", "address", "storenumber", "storeid", "store_id", "postalcode")
            for k in src_obj
        )
        if isinstance(name_val, str) and qty_val is not None and has_store_meta:
            sid = canonical_store_id(name_val)
            city = str(src_obj.get("city") or src_obj.get("municipality") or "").strip()
            if not city and isinstance(src_obj.get("address"), dict):
                city = str(src_obj["address"].get("city") or "").strip()
            if 2 <= len(sid) <= 55:
                found[sid] = (city, qty_val)

        for v in obj.values():
            if isinstance(v, (dict, list)):
                extract_all_stores_from_json(v, found)
    return found


def parse_payload_all(raw_text):
    if not raw_text:
        return {}
    s = raw_text.lstrip()
    if s.startswith("{") or s.startswith("["):
        try:
            res = extract_all_stores_from_json(json.loads(s))
            if res:
                return res
        except Exception:
            pass
    return extract_all_stores_from_text(raw_text)


def is_block_page(status, title, body_sample):
    if status in (403, 429, 503):
        return f"HTTP {status} from bcliquorstores.com"
    combined = f"{title} {body_sample}".upper()
    for marker in ["ACCESS DENIED", "JUST A MOMENT", "ATTENTION REQUIRED", "CLOUDFLARE", "REQUEST BLOCKED"]:
        if marker in combined:
            return f"Firewall block ({marker})"
    return None


async def setup_fast_routing(context):
    async def route_handler(route):
        req = route.request
        if req.resource_type in ("image", "media", "font"):
            await route.abort()
            return
        u = req.url.lower()
        if any(d in u for d in ("googletagmanager", "google-analytics", "doubleclick", "facebook", "hotjar", "bing.com")):
            await route.abort()
            return
        await route.continue_()

    await context.route("**/*", route_handler)


async def dismiss_overlays(page):
    for txt in ["Yes", "I am 19", "Enter", "Accept"]:
        btn = page.locator(f"button:visible:has-text('{txt}')").first
        try:
            if await btn.is_visible(timeout=250):
                await btn.click(timeout=2000)
                await page.wait_for_timeout(250)
                return
        except Exception:
            pass


async def fetch_live_skus_in_browser(page):
    sku_meta = {}
    block_reason = None

    try:
        resp = await page.goto(
            "https://www.bcliquorstores.com/product-catalogue?search=steamworks&sort=_score:desc&page=1",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        status = resp.status if resp else 0
        for _ in range(4):
            title = await page.title()
            body_sample = await page.evaluate("() => (document.body && document.body.innerText || '').slice(0, 400)")
            block_reason = is_block_page(status, title, body_sample)
            if not block_reason:
                break
            await page.wait_for_timeout(2000)
        if block_reason:
            return sku_meta, block_reason
        await dismiss_overlays(page)

        for term in ["steamworks", "steelhead", "rascal"]:
            res = None
            for attempt in range(2):
                res = await page.evaluate(
                    """async (t) => {
                        try {
                            const r = await fetch(`/ajax/browse?search=${encodeURIComponent(t)}&size=50&page=1`, {
                                headers: { 'Accept': 'application/json' }
                            });
                            return { status: r.status, text: await r.text() };
                        } catch (e) {
                            return { status: 0, text: String(e) };
                        }
                    }""",
                    term,
                )
                if res["status"] == 200:
                    break
                await page.wait_for_timeout(1200 * (attempt + 1))

            if not res or res["status"] != 200:
                if res and res["status"] in (403, 429, 503):
                    block_reason = f"Catalogue API HTTP {res['status']}"
                continue

            try:
                data = json.loads(res["text"])
                for h in data.get("hits", {}).get("hits", []):
                    src = h.get("_source", {})
                    sku = str(src.get("sku") or h.get("_id") or "").strip()
                    name = str(src.get("name") or src.get("title") or "").strip()
                    cat = str(src.get("categoryClass") or src.get("category") or "").upper()
                    if not sku or not sku.isdigit():
                        continue
                    if term == "steelhead" and ("WINE" in cat or "STEELHEAD" not in name.upper()):
                        continue
                    if term == "rascal" and ("WINE" in cat or "RASCAL" not in name.upper()):
                        continue
                    label = auto_format_label(sku, src)
                    is_lto, sale_tag = detect_lto_and_price(src)
                    if sku in MANUAL_LTO_SKUS:
                        is_lto = True
                    sku_meta[sku] = {
                        "sku": sku,
                        "label": label,
                        "is_lto": is_lto,
                        "sale_tag": sale_tag,
                        "base_group": base_pack_group(label),
                        "group": "LTO (On Sale)" if is_lto else base_pack_group(label),
                    }
            except Exception:
                pass
            await page.wait_for_timeout(200)
    except Exception as e:
        block_reason = f"Navigation error: {e}"

    return sku_meta, block_reason


async def scrape_sku_on_page(page, sku, capture_urls=False):
    captured = []
    tasks = []
    block_hit = None
    found = {}
    diag = ""

    async def handle_res(res):
        try:
            url = res.url
            url_l = url.lower()
            if res.status != 200 or url_l.rstrip("/").endswith(f"/product/{sku}"):
                return
            if any(ext in url_l for ext in (".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".woff", ".ico")):
                return
            ct = (res.headers.get("content-type") or "").lower()
            if not any(t in ct for t in ("json", "html", "text", "xml")):
                return
            body = await res.text()
            body_up = body.upper()
            if NUM_IN_STOCK_RE.search(body) or any(
                k in body_up for k in ("CAULFEILD", "PARK ROYAL", "AMBLESIDE", "WHISTLER MARKET")
            ):
                captured.append((url, body))
        except Exception:
            pass

    def on_res(r):
        tasks.append(asyncio.create_task(handle_res(r)))

    page.on("response", on_res)
    try:
        resp = await page.goto(f"https://www.bcliquorstores.com/product/{sku}", wait_until="domcontentloaded", timeout=30000)
        status = resp.status if resp else 0
        if status in (403, 429, 503):
            return found, [], f"HTTP {status}", f"sku={sku} status={status}"
        if status == 404:
            return found, [], None, f"sku={sku} status=404"

        await dismiss_overlays(page)

        # Explicitly wait for the visible Where to Buy button (do NOT use instant .count())
        wtb = page.locator("a:visible, button:visible").filter(has_text=re.compile(r"where to buy", re.I)).first
        try:
            await wtb.wait_for(state="visible", timeout=10000)
        except Exception:
            await dismiss_overlays(page)
            try:
                await wtb.wait_for(state="visible", timeout=5000)
            except Exception as e:
                title = await page.title()
                body_txt = await page.evaluate("() => (document.body && document.body.innerText || '').slice(0, 200)")
                block_hit = is_block_page(status, title, body_txt)
                diag = f"sku={sku} status={status} wtb_missing title={title[:40]!r}"
                return found, [], block_hit, diag

        # Let Drupal/JS finish binding the click handler before clicking
        await page.wait_for_timeout(450)
        try:
            await wtb.scroll_into_view_if_needed(timeout=4000)
        except Exception:
            pass
        try:
            await wtb.click(timeout=5000)
        except Exception:
            await wtb.click(force=True, timeout=5000)

        # Poll up to 12s for either an intercepted inventory payload or rendered numbered store stock
        retried_click = False
        poll_start = time.monotonic()
        while time.monotonic() - poll_start < 12.0:
            if captured:
                await page.wait_for_timeout(400)
                break
            has_dom_stock = await page.evaluate(
                "() => /\\b\\d+\\s+IN\\s+STOCK\\b/i.test(document.body ? document.body.innerText : '')"
            )
            if has_dom_stock:
                await page.wait_for_timeout(400)
                break
            if not retried_click and (time.monotonic() - poll_start) > 4.5:
                retried_click = True
                try:
                    if await wtb.is_visible():
                        await wtb.click(force=True, timeout=3000)
                except Exception:
                    pass
            await page.wait_for_timeout(300)

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

        for _, body in captured:
            net_parsed = parse_payload_all(body)
            if len(net_parsed) > len(found):
                found = net_parsed

        if len(found) < 5:
            body_txt = await page.evaluate("() => document.body ? document.body.innerText : ''")
            dom_parsed = extract_all_stores_from_text(body_txt)
            if len(dom_parsed) > len(found):
                found = dom_parsed
            if not found:
                title = await page.title()
                block_hit = is_block_page(status, title, body_txt[:400])
                diag = f"sku={sku} status={status} clicked_no_stock cap={len(captured)} title={title[:40]!r}"
    except Exception as e:
        diag = f"sku={sku} exc={type(e).__name__}: {str(e)[:80]}"
    finally:
        page.remove_listener("response", on_res)

    urls = [u for u, _ in captured] if capture_urls else []
    return found, urls, block_hit, diag


async def fetch_api_batch(page, items):
    return await page.evaluate(
        """async (batch) => {
            return await Promise.all(batch.map(async (it) => {
                const ctrl = new AbortController();
                const timer = setTimeout(() => ctrl.abort(), 25000);
                try {
                    const r = await fetch(it.url, { signal: ctrl.signal });
                    const txt = r.status === 200 ? await r.text() : "";
                    return { sku: it.sku, status: r.status, text: txt };
                } catch (e) {
                    return { sku: it.sku, status: 0, text: "" };
                } finally {
                    clearTimeout(timer);
                }
            }));
        }""",
        items,
    )


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <title>Steamworks Live BCL Inventory</title>
  <style>
    * { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; background: #111317; color: #f3f4f6; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; }
    .bcl-app { padding: 12px; max-width: 100vw; }
    .bcl-header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
    .bcl-title { margin: 0; font-size: 20px; font-weight: 700; color: #ffffff; }
    .bcl-updated { color: #ffd166; font-size: 12px; font-weight: 600; }
    .bcl-top { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
    .bcl-label { font-size: 14px; font-weight: 700; color: #ffd166; white-space: nowrap; }
    .bcl-select, .bcl-btn, .bcl-search {
      font-size: 16px;
      padding: 8px 11px; border-radius: 7px; border: 1px solid #3a3f4b;
      background: #1c2028; color: #fff; min-height: 42px;
    }
    .bcl-select { flex: 1 1 250px; max-width: 100%; border-color: #a66c00; }
    .bcl-btn { cursor: pointer; font-weight: 600; white-space: nowrap; }
    .bcl-btn:hover { background: #2a303c; }
    .bcl-btn-gold { background: #6b4400; border-color: #a66c00; }
    .bcl-btn-gold:hover { background: #855500; }
    .bcl-picker {
      display: none; background: #181b22; border: 1px solid #3a3f4b; border-radius: 8px;
      padding: 10px; margin-bottom: 12px; max-height: 48vh; overflow-y: auto; -webkit-overflow-scrolling: touch;
    }
    .bcl-picker.open { display: block; }
    .bcl-picker-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; position: sticky; top: 0; background: #181b22; padding-bottom: 8px; border-bottom: 1px solid #2d323e; z-index: 2; }
    .bcl-search { flex: 1 1 180px; }
    .bcl-small-btn { font-size: 13px; padding: 6px 10px; border-radius: 6px; border: 1px solid #3a3f4b; background: #242934; color: #fff; cursor: pointer; }
    .bcl-reg-block { margin-bottom: 8px; border: 1px solid #2a2f3a; border-radius: 6px; overflow: hidden; }
    .bcl-reg-hdr { display: flex; align-items: center; gap: 8px; background: #222733; padding: 8px 10px; font-weight: 700; font-size: 14px; cursor: pointer; }
    .bcl-reg-hdr input, .bcl-store-item input { width: 18px; height: 18px; accent-color: #ffd166; cursor: pointer; }
    .bcl-reg-stores { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 4px; padding: 8px 10px; background: #14171d; }
    .bcl-store-item { display: flex; align-items: center; gap: 7px; font-size: 13px; padding: 4px 2px; cursor: pointer; }
    .bcl-store-city { color: #9ca3af; font-size: 11px; }
    .bcl-meta { font-size: 13px; color: #d1d5db; margin: 4px 0 8px; }
    .bcl-wrap { max-width: 100%; max-height: 78vh; overflow: auto; -webkit-overflow-scrolling: touch; border: 1px solid #333; border-radius: 6px; }
    .bcl-tbl { border-collapse: collapse; width: max-content; background: #121212; color: #fff; font-size: 13px; }
    .bcl-tbl th, .bcl-tbl td { border: 1px solid #333; padding: 6px 8px; text-align: center; }
    .bcl-tbl thead { position: -webkit-sticky; position: sticky; top: 0; z-index: 4; }
    .bcl-tbl th.sticky { position: -webkit-sticky; position: sticky; left: 0; background: #1f1f1f; text-align: left; z-index: 5; white-space: nowrap; }
    .bcl-tbl thead th.sticky { z-index: 6; }
  </style>
</head>
<body>
<div class="bcl-app" id="bclApp">
  <div class="bcl-header">
    <h1 class="bcl-title">Steamworks Live BCL Inventory</h1>
    <span class="bcl-updated">Last Auto-Refresh: __TIMESTAMP__ <em style="color:#9ca3af;font-weight:400;">(auto-refreshes hourly)</em></span>
  </div>

  <div class="bcl-top">
    <span class="bcl-label">Choose Territory:</span>
    <select class="bcl-select js-region-select" aria-label="Choose Territory"></select>
    <button type="button" class="bcl-btn bcl-btn-gold js-picker-toggle">Customize Stores</button>
    <button type="button" class="bcl-btn js-export-csv">Export CSV</button>
  </div>

  <div class="bcl-picker js-picker-panel">
    <div class="bcl-picker-bar">
      <input type="text" class="bcl-search js-store-search" placeholder="Search store or city...">
      <button type="button" class="bcl-small-btn js-select-all">All BC</button>
      <button type="button" class="bcl-small-btn js-clear-all">Clear</button>
      <label style="font-size:13px;display:flex;align-items:center;gap:5px;cursor:pointer;">
        <input type="checkbox" class="js-hide-zero" checked style="width:16px;height:16px;"> Hide 0-stock SKUs
      </label>
    </div>
    <div class="js-region-groups"></div>
  </div>

  <div class="bcl-meta">
    <span class="js-status-summary"></span>
  </div>

  <div class="bcl-wrap js-table-container"></div>
</div>

<script>
(function() {
  const DATA = __DATA_JSON__;
  const STARTING_REGION = __STARTING_REGION_JSON__;
  const STORAGE_KEY = "sw_bcl_pages_pref_v1";

  const GROUP_BG = {
    "LTO (On Sale)": "#6b4400",
    "8x355ml Packs": "#1d3557",
    "8x473ml Packs": "#264653",
    "12 & 15 Packs": "#3a2e5c",
    "473ml Singles": "#2b2d42",
    "Non-Alc 6-Packs": "#1b4332",
    "Other": "#333333"
  };

  const regionSel = document.querySelector(".js-region-select");
  const pickerToggle = document.querySelector(".js-picker-toggle");
  const pickerPanel = document.querySelector(".js-picker-panel");
  const storeSearch = document.querySelector(".js-store-search");
  const regionGroups = document.querySelector(".js-region-groups");
  const statusSummary = document.querySelector(".js-status-summary");
  const tableContainer = document.querySelector(".js-table-container");
  const hideZeroEl = document.querySelector(".js-hide-zero");

  const selected = new Set();
  const validStoreIds = new Set(DATA.stores.map(s => s.id));
  let hideZeroSkus = true;

  const storesByRegion = {};
  DATA.regions.forEach(r => storesByRegion[r] = []);
  DATA.stores.forEach(st => {
    if (!storesByRegion[st.region]) storesByRegion[st.region] = [];
    storesByRegion[st.region].push(st);
  });

  function esc(str) {
    return String(str).replace(/[&<>"']/g, m => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));
  }

  function savePref(regVal) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        region: regVal || regionSel.value,
        stores: Array.from(selected),
        hideZeroSkus: hideZeroSkus
      }));
    } catch (e) {}
  }

  function loadPref() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }

  DATA.regions.forEach(r => {
    const cnt = (storesByRegion[r] || []).length;
    if (cnt === 0) return;
    const opt = document.createElement("option");
    opt.value = r;
    opt.textContent = `${r} (${cnt} stores)`;
    regionSel.appendChild(opt);
  });
  const customOpt = document.createElement("option");
  customOpt.value = "Custom Selection";
  customOpt.textContent = "Custom Store Selection";
  regionSel.appendChild(customOpt);

  const allOpt = document.createElement("option");
  allOpt.value = "All BC Stores";
  allOpt.textContent = `All BC Stores (${DATA.stores.length} stores)`;
  regionSel.appendChild(allOpt);

  function applyRegionSelection(regName, persist = true) {
    if (regName === "Custom Selection") return;
    selected.clear();
    if (regName === "All BC Stores") {
      DATA.stores.forEach(st => selected.add(st.id));
    } else {
      (storesByRegion[regName] || []).forEach(st => selected.add(st.id));
    }
    if (selected.size === 0) {
      DATA.stores.forEach(st => selected.add(st.id));
      regionSel.value = "All BC Stores";
    } else {
      regionSel.value = regName;
    }
    if (persist) savePref(regionSel.value);
    renderPicker();
    renderTable();
  }

  function renderPicker() {
    const query = (storeSearch.value || "").trim().toLowerCase();
    regionGroups.innerHTML = "";

    DATA.regions.forEach(reg => {
      const regStores = storesByRegion[reg] || [];
      if (regStores.length === 0) return;
      const filtered = query
        ? regStores.filter(s => s.name.toLowerCase().includes(query) || s.city.toLowerCase().includes(query) || reg.toLowerCase().includes(query))
        : regStores;
      if (filtered.length === 0) return;

      const selCount = regStores.filter(s => selected.has(s.id)).length;
      const block = document.createElement("div");
      block.className = "bcl-reg-block";

      const hdr = document.createElement("label");
      hdr.className = "bcl-reg-hdr";
      const regCb = document.createElement("input");
      regCb.type = "checkbox";
      regCb.checked = selCount === regStores.length && regStores.length > 0;
      regCb.indeterminate = selCount > 0 && selCount < regStores.length;
      regCb.addEventListener("change", () => {
        regStores.forEach(s => regCb.checked ? selected.add(s.id) : selected.delete(s.id));
        regionSel.value = "Custom Selection";
        savePref("Custom Selection");
        renderPicker();
        renderTable();
      });
      hdr.appendChild(regCb);
      const titleSpan = document.createElement("span");
      titleSpan.textContent = `${reg} (${selCount}/${regStores.length})`;
      hdr.appendChild(titleSpan);
      block.appendChild(hdr);

      const grid = document.createElement("div");
      grid.className = "bcl-reg-stores";
      filtered.forEach(st => {
        const lbl = document.createElement("label");
        lbl.className = "bcl-store-item";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = selected.has(st.id);
        cb.addEventListener("change", () => {
          cb.checked ? selected.add(st.id) : selected.delete(st.id);
          regionSel.value = "Custom Selection";
          savePref("Custom Selection");
          renderPicker();
          renderTable();
        });
        lbl.appendChild(cb);
        const txt = document.createElement("span");
        txt.innerHTML = `${esc(st.name)}${st.city && st.city.toLowerCase() !== st.name.toLowerCase() ? ` <span class="bcl-store-city">(${esc(st.city)})</span>` : ""}`;
        lbl.appendChild(txt);
        grid.appendChild(lbl);
      });
      block.appendChild(grid);
      regionGroups.appendChild(block);
    });

    pickerToggle.textContent = `Customize Stores (${selected.size})`;
  }

  function getActiveView() {
    const activeStores = DATA.stores.filter(s => selected.has(s.id));
    const activeSkus = DATA.skus.filter(sk => {
      if (!hideZeroSkus) return true;
      return activeStores.some(st => ((DATA.inventory[st.id] || {})[sk.sku] || 0) > 0);
    });
    return { activeStores, activeSkus };
  }

  function cellStyle(val, isTotal, isDiv) {
    const div = isDiv ? "border-left:2px solid #888;" : "";
    if (isTotal) return `background:#1f2937;color:#ffffff;font-weight:bold;border-top:2px solid #777;${div}`;
    if (val === 0) return `background:#3b1414;color:#ff8a8a;font-weight:bold;${div}`;
    if (val <= 5) return `background:#3d2e0f;color:#ffd166;font-weight:bold;${div}`;
    return `background:#102e1a;color:#7ae582;font-weight:bold;${div}`;
  }

  function renderTable() {
    const { activeStores, activeSkus } = getActiveView();
    const ltoCnt = activeSkus.filter(s => s.is_lto).length;
    statusSummary.innerHTML =
      `Showing <strong>${activeStores.length}</strong> of ${DATA.stores.length} BC stores | Active SKUs: <strong>${activeSkus.length}</strong> | LTOs: <strong>${ltoCnt}</strong>`;

    if (activeStores.length === 0) {
      tableContainer.innerHTML = `<div style="padding:18px;color:#ffd166;">No stores selected. Pick a territory or tap Customize Stores above.</div>`;
      return;
    }
    if (activeSkus.length === 0) {
      tableContainer.innerHTML = `<div style="padding:18px;color:#ffd166;">Zero stock across selected stores. Uncheck "Hide 0-stock SKUs" in Customize Stores to view empty columns.</div>`;
      return;
    }

    const groupSpans = [];
    const groupStarts = new Set();
    activeSkus.forEach((sk, idx) => {
      if (!groupSpans.length || groupSpans[groupSpans.length - 1][0] !== sk.group) {
        groupSpans.push([sk.group, 1]);
        if (idx > 0) groupStarts.add(idx);
      } else {
        groupSpans[groupSpans.length - 1][1] += 1;
      }
    });

    let colCursor = 0;
    const bannerHtml = groupSpans.map(([grp, span]) => {
      const bg = GROUP_BG[grp] || "#333";
      const div = colCursor > 0 ? "border-left:2px solid #888;" : "";
      colCursor += span;
      return `<th colspan="${span}" style="background:${bg};color:#fff;font-size:11px;letter-spacing:0.5px;text-transform:uppercase;${div}">${esc(grp)}</th>`;
    }).join("");

    const skuHdrHtml = activeSkus.map((sk, idx) => {
      const div = groupStarts.has(idx) ? "border-left:2px solid #888;" : "";
      const bg = sk.is_lto ? "background:#3b2700;" : "background:#1f1f1f;";
      const badge = sk.is_lto ? `<span style="color:#ffd166;font-size:10px;">LTO ${esc(sk.sale_tag)}</span><br>` : "";
      return `<th style="${bg}${div}">${badge}${esc(sk.label)}<br><small style="color:#aaa;">[${esc(sk.sku)}]</small></th>`;
    }).join("");

    const totals = new Array(activeSkus.length).fill(0);
    const rowsHtml = activeStores.map(st => {
      const stInv = DATA.inventory[st.id] || {};
      const cells = activeSkus.map((sk, idx) => {
        const val = stInv[sk.sku] || 0;
        totals[idx] += val;
        return `<td style="${cellStyle(val, false, groupStarts.has(idx))}">${val}</td>`;
      }).join("");
      return `<tr><th class="sticky">${esc(st.name)}</th>${cells}</tr>`;
    }).join("");

    const totalCells = totals.map((val, idx) =>
      `<td style="${cellStyle(val, true, groupStarts.has(idx))}">${val}</td>`
    ).join("");

    tableContainer.innerHTML = `
      <table class="bcl-tbl">
        <thead>
          <tr><th class="sticky" rowspan="2">Store</th>${bannerHtml}</tr>
          <tr>${skuHdrHtml}</tr>
        </thead>
        <tbody>
          ${rowsHtml}
          <tr style="border-top:2px solid #777;"><th class="sticky">TERRITORY TOTAL</th>${totalCells}</tr>
        </tbody>
      </table>
    `;
    tableContainer.scrollTop = 0;
  }

  regionSel.addEventListener("change", e => applyRegionSelection(e.target.value));
  pickerToggle.addEventListener("click", () => pickerPanel.classList.toggle("open"));
  storeSearch.addEventListener("input", renderPicker);
  document.querySelector(".js-select-all").addEventListener("click", () => applyRegionSelection("All BC Stores"));
  document.querySelector(".js-clear-all").addEventListener("click", () => {
    selected.clear();
    regionSel.value = "Custom Selection";
    savePref("Custom Selection");
    renderPicker();
    renderTable();
  });
  hideZeroEl.addEventListener("change", e => {
    hideZeroSkus = e.target.checked;
    savePref();
    renderTable();
  });

  document.querySelector(".js-export-csv").addEventListener("click", () => {
    const { activeStores, activeSkus } = getActiveView();
    if (!activeStores.length || !activeSkus.length) return;
    const csvEsc = v => `"${String(v).replace(/"/g, '""')}"`;
    const header = ["Store", "City", "Region", ...activeSkus.map(s => `${s.is_lto ? "[LTO] " : ""}${s.label} [${s.sku}]`)];
    const lines = [header.map(csvEsc).join(",")];
    const totals = new Array(activeSkus.length).fill(0);
    activeStores.forEach(st => {
      const inv = DATA.inventory[st.id] || {};
      const vals = activeSkus.map((sk, i) => {
        const v = inv[sk.sku] || 0;
        totals[i] += v;
        return v;
      });
      lines.push([st.name, st.city, st.region, ...vals].map(csvEsc).join(","));
    });
    lines.push(["TERRITORY TOTAL", "", "", ...totals].map(csvEsc).join(","));
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "steamworks_bcl_inventory.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  });

  const saved = loadPref();
  if (saved && Array.isArray(saved.stores) && saved.stores.length > 0) {
    saved.stores.filter(id => validStoreIds.has(id)).forEach(id => selected.add(id));
    if (typeof saved.hideZeroSkus === "boolean") {
      hideZeroSkus = saved.hideZeroSkus;
      hideZeroEl.checked = hideZeroSkus;
    }
    if (selected.size > 0) {
      regionSel.value = saved.region || "Custom Selection";
      renderPicker();
      renderTable();
    } else {
      applyRegionSelection(STARTING_REGION, false);
    }
  } else {
    applyRegionSelection(STARTING_REGION, false);
  }
})();
</script>
</body>
</html>
"""


async def main():
    t_start = time.monotonic()
    per_sku_results = {}
    blocks = []
    failed_statuses = []
    probe_diags = []
    mode = "unknown"
    probe_url_log = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        try:
            context = await browser.new_context(
                user_agent=USER_AGENT,
                viewport={"width": 1280, "height": 900},
                locale="en-CA",
                timezone_id="America/Vancouver",
            )
            await context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', { get: () => undefined });"
            )
            await setup_fast_routing(context)

            main_page = await context.new_page()
            sku_meta, block_reason = await fetch_live_skus_in_browser(main_page)
            if not sku_meta:
                print(f"ERROR: {block_reason or 'No active SKUs returned from BCL.'}", flush=True)
                sys.exit(1)

            all_skus = list(sku_meta.keys())
            probe_candidates = [s for s in HIGH_DIST_PROBE_SKUS if s in sku_meta] + [
                s for s in all_skus if s not in HIGH_DIST_PROBE_SKUS
            ]

            probe_page = await context.new_page()
            api_template = None

            for p_sku in probe_candidates[:3]:
                found, urls, b_err, diag = await scrape_sku_on_page(probe_page, p_sku, capture_urls=True)
                if found:
                    per_sku_results[p_sku] = found
                if b_err:
                    blocks.append(b_err)
                if diag:
                    probe_diags.append(diag)
                probe_url_log.extend(urls[:3])

                if urls:
                    val_candidates = [s for s in probe_candidates if s != p_sku and s not in per_sku_results]
                    val_sku = val_candidates[0] if val_candidates else None
                    for u in urls:
                        if re.search(rf"(?<!\d){re.escape(p_sku)}(?!\d)", u):
                            cand = re.sub(rf"(?<!\d){re.escape(p_sku)}(?!\d)", "{sku}", u)
                            if val_sku:
                                test_res = (await fetch_api_batch(main_page, [{"sku": val_sku, "url": cand.replace("{sku}", val_sku)}]))[0]
                                parsed = parse_payload_all(test_res["text"]) if test_res["status"] == 200 else {}
                                if parsed:
                                    api_template = cand
                                    per_sku_results[val_sku] = parsed
                                    break
                            else:
                                api_template = cand
                                break
                if api_template:
                    break
                await main_page.wait_for_timeout(500)

            remaining = [s for s in all_skus if s not in per_sku_results]

            if api_template:
                mode = "fast-api"
                await probe_page.close()

                for i in range(0, len(remaining), 2):
                    batch = remaining[i:i + 2]
                    items = [{"sku": s, "url": api_template.replace("{sku}", s)} for s in batch]
                    fetched = await fetch_api_batch(main_page, items)
                    for item in fetched:
                        parsed = parse_payload_all(item["text"]) if item["status"] == 200 else {}
                        if parsed:
                            per_sku_results[item["sku"]] = parsed
                        else:
                            failed_statuses.append(f"{item['sku']}:{item['status']}")
                            if item["status"] in (403, 429, 503):
                                blocks.append(f"HTTP {item['status']}")
                    await main_page.wait_for_timeout(300)

                for delay_ms in (1500, 3000):
                    missing = [s for s in all_skus if not per_sku_results.get(s)]
                    if not missing:
                        break
                    await main_page.wait_for_timeout(delay_ms)
                    for s in missing:
                        res = (await fetch_api_batch(main_page, [{"sku": s, "url": api_template.replace("{sku}", s)}]))[0]
                        parsed = parse_payload_all(res["text"]) if res["status"] == 200 else {}
                        if parsed:
                            per_sku_results[s] = parsed
                        await main_page.wait_for_timeout(500)
            else:
                mode = "single-tab-modal"
                for s in remaining:
                    found, _, b_err, diag = await scrape_sku_on_page(probe_page, s, capture_urls=False)
                    if found:
                        per_sku_results[s] = found
                    if b_err:
                        blocks.append(b_err)
                    if diag and len(probe_diags) < 4:
                        probe_diags.append(diag)
                    await main_page.wait_for_timeout(300)

                missing = [s for s in all_skus if not per_sku_results.get(s)]
                if missing:
                    await main_page.wait_for_timeout(1500)
                    for s in missing:
                        found, _, _, _ = await scrape_sku_on_page(probe_page, s, capture_urls=False)
                        if found:
                            per_sku_results[s] = found
                        await main_page.wait_for_timeout(400)
        finally:
            await browser.close()

    store_dir = {}
    for sid, disp, city in SEA_TO_SKY_ORDER:
        store_dir[sid] = {"id": sid, "name": disp, "city": city, "region": assign_region(sid, city)}

    inventory = {}
    for sku, store_map in per_sku_results.items():
        for sid, (city, qty) in store_map.items():
            if sid not in store_dir:
                store_dir[sid] = {
                    "id": sid,
                    "name": pretty_store_name(sid),
                    "city": city,
                    "region": assign_region(sid, city),
                }
            elif city and not store_dir[sid]["city"]:
                store_dir[sid]["city"] = city
                store_dir[sid]["region"] = assign_region(sid, city)
            inventory.setdefault(sid, {})[sku] = qty

    region_rank = {r: i for i, r in enumerate(REGION_ORDER)}
    sorted_stores = sorted(
        store_dir.values(),
        key=lambda s: (
            region_rank.get(s["region"], 99),
            STS_RANK.get(s["id"], 9999) if s["region"] == "Sea-to-Sky, North Shore & Sunshine Coast" else 0,
            s["city"].lower(),
            s["name"].lower(),
        ),
    )

    group_rank = {g: i for i, g in enumerate(GROUP_ORDER)}
    sorted_skus = [
        meta for sku, meta in sku_meta.items()
        if any(inv.get(sku, 0) > 0 for inv in inventory.values())
    ]
    sorted_skus.sort(
        key=lambda m: (
            group_rank.get(m["group"], 99),
            group_rank.get(m["base_group"], 99),
            m["label"].lower(),
        )
    )

    discovered_cnt = len(sku_meta)
    elapsed = time.monotonic() - t_start
    print(
        f"[BCL] mode={mode} | skus={len(sorted_skus)}/{discovered_cnt} | stores={len(sorted_stores)} | "
        f"elapsed={elapsed:.1f}s | probe_urls={probe_url_log[:2]} | failed={failed_statuses[:8]}",
        flush=True,
    )
    if probe_diags:
        print(f"[BCL] probe_diag={probe_diags[:3]}", flush=True)

    min_expected = max(8, int(discovered_cnt * 0.7)) if discovered_cnt >= 12 else 1
    if len(sorted_skus) < min_expected:
        print(
            f"ERROR: Incomplete scrape ({len(sorted_skus)}/{discovered_cnt} SKUs, blocks={blocks[:3]}). "
            "Aborting deploy so the existing live table stays intact.",
            flush=True,
        )
        sys.exit(1)

    tz = pytz.timezone("America/Vancouver")
    ts = datetime.now(tz).strftime("%Y-%m-%d %I:%M %p PT")

    payload = {
        "skus": sorted_skus,
        "stores": sorted_stores,
        "regions": REGION_ORDER,
        "inventory": inventory,
    }
    data_json = json.dumps(payload).replace("</", r"<\/")
    out_html = (
        HTML_TEMPLATE
        .replace("__DATA_JSON__", data_json)
        .replace("__STARTING_REGION_JSON__", json.dumps(STARTING_REGION))
        .replace("__TIMESTAMP__", html_lib.escape(ts))
    )

    os.makedirs("public", exist_ok=True)
    with open("public/index.html", "w", encoding="utf-8") as f:
        f.write(out_html)

    print("[BCL] Built public/index.html successfully.", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
