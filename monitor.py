import asyncio
import hashlib
import json
import logging
import os
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from playwright.async_api import async_playwright

BOOKING_URL = os.getenv(
    "BOOKING_URL",
    "https://ieltsregistration.britishcouncil.org/ors/find-test",
)
CITY = os.getenv("IELTS_CITY", "Oran")
CENTRE = os.getenv("IELTS_CENTRE", "Imtiyaz el Djazair")
TEST_TYPE = os.getenv("IELTS_TEST_TYPE", "Academic")
TEST_MODE = os.getenv("IELTS_TEST_MODE", "Computer")
TZ = ZoneInfo("Africa/Algiers")
STATE_FILE = Path("state.json")
DEBUG_DIR = Path("debug")

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("OranIELTSBot")

MONTHS = (
    "January|February|March|April|May|June|July|August|"
    "September|October|November|December"
)
DATE_RE = re.compile(rf"\b(\d{{1,2}}\s+(?:{MONTHS})\s+\d{{4}})\b", re.I)
TIME_RE = re.compile(r"\b([01]?\d|2[0-3]):[0-5]\d\s*(?:-|–|—|to)\s*([01]?\d|2[0-3]):[0-5]\d\b", re.I)
PRICE_RE = re.compile(r"\b\d{1,3}(?:[ ,]\d{3})+\s*(?:DZD|DA)\b", re.I)
CARD_MARKER_RE = re.compile(r"Listening\s+and\s+Reading\s+on\s+computer", re.I)
NO_DATES_RE = re.compile(
    r"(no tests? available|no test dates|no dates available|"
    r"no availability|there are no tests|no result[s]? found)",
    re.I,
)

def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()

def parse_date(value: str) -> date:
    return datetime.strptime(value, "%d %B %Y").date()

def load_state():
    if not STATE_FILE.exists():
        return {"initialized": False, "appointments": []}
    data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("state.json root must be a JSON object")
    data.setdefault("initialized", False)
    data.setdefault("appointments", [])
    return data

def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

def appointment_id(item):
    raw = "|".join([
        item.get("date", ""),
        item.get("lrw_time", ""),
        item.get("speaking_date", ""),
        item.get("speaking_time", ""),
        item.get("price", ""),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

def parse_appointment_cards(body_text: str):
    text = normalize(body_text)
    if not re.search(re.escape(CENTRE), text, re.I):
        raise RuntimeError(
            f"لم يتم العثور على مركز {CENTRE!r}. قد لا يكون اختيار Oran قد تم."
        )

    markers = list(CARD_MARKER_RE.finditer(text))
    if not markers:
        if NO_DATES_RE.search(text):
            return []
        raise RuntimeError(
            "لم أجد بطاقات Listening and Reading on computer. "
            "قد تكون واجهة الحجز تغيّرت أو لم يتم اختيار IELTS Academic / Computer."
        )

    results = []
    for index, match in enumerate(markers):
        start = match.start()
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        segment = text[start:end]

        dates = [parse_date(x) for x in DATE_RE.findall(segment)]
        times = [
            m.group(0).replace("–", "-").replace("—", "-").replace("to", "-").strip()
            for m in TIME_RE.finditer(segment)
        ]
        price_match = PRICE_RE.search(segment)

        if not dates or not times:
            log.warning("A possible appointment card could not be parsed: %s", segment[:500])
            continue

        item = {
            "centre": CENTRE,
            "city": CITY,
            "test_type": TEST_TYPE,
            "mode": TEST_MODE,
            "date": dates[0].isoformat(),
            "lrw_time": times[0],
            "speaking_date": dates[1].isoformat() if len(dates) > 1 else dates[0].isoformat(),
            "speaking_time": times[1] if len(times) > 1 else "Not shown",
            "price": price_match.group(0) if price_match else "Not shown",
        }
        item["id"] = appointment_id(item)
        results.append(item)

    unique = {x["id"]: x for x in results}
    today = datetime.now(TZ).date()
    return [
        x for x in unique.values()
        if date.fromisoformat(x["date"]) >= today
    ]

async def click_if_visible(page, patterns, roles=("radio", "button", "option")):
    for pattern in patterns:
        for role in roles:
            locator = page.get_by_role(role, name=re.compile(pattern, re.I))
            try:
                if not await locator.count():
                    continue
                candidate = locator.first
                if not await candidate.is_visible():
                    continue
                selected = False
                if role == "radio":
                    try:
                        selected = await candidate.is_checked()
                    except Exception:
                        pass
                for attr in ("aria-checked", "aria-selected", "aria-pressed"):
                    try:
                        if (await candidate.get_attribute(attr) or "").lower() == "true":
                            selected = True
                    except Exception:
                        pass
                if selected:
                    return True
                await candidate.click(timeout=2500)
                await page.wait_for_timeout(1200)
                return True
            except Exception:
                pass
    return False

async def prepare_search(page):
    await page.goto(BOOKING_URL, wait_until="domcontentloaded", timeout=60000)
    await page.locator("body").wait_for(state="visible", timeout=30000)
    await page.wait_for_timeout(5000)

    await click_if_visible(page, [r"IELTS\s+Academic", r"Academic"])
    await click_if_visible(
        page,
        [r"IELTS on computer", r"On computer", r"Computer"],
        roles=("radio", "option"),
    )

    city_input = page.locator('input[placeholder*="Search city" i]').first
    if await city_input.count() and await city_input.is_visible():
        await city_input.fill(CITY)
        await page.wait_for_timeout(1000)
        city_option = page.get_by_text(re.compile(rf"^{re.escape(CITY)}$", re.I)).last
        if await city_option.count() and await city_option.is_visible():
            await city_option.click(timeout=5000)
        else:
            raise RuntimeError("ظهرت خانة المدينة، لكن خيار Oran لم يظهر في القائمة.")
        await page.wait_for_timeout(5000)

    body = normalize(await page.locator("body").inner_text())
    if CENTRE.lower() not in body.lower():
        raise RuntimeError(
            f"لم يظهر مركز {CENTRE} بعد اختيار المدينة. راجع debug/page.png."
        )

async def capture_debug(page, error_text):
    DEBUG_DIR.mkdir(exist_ok=True)
    try:
        await page.screenshot(path=str(DEBUG_DIR / "page.png"), full_page=True)
    except Exception:
        pass
    try:
        body = await page.locator("body").inner_text()
        (DEBUG_DIR / "page.txt").write_text(body, encoding="utf-8")
    except Exception:
        pass
    (DEBUG_DIR / "error.txt").write_text(str(error_text), encoding="utf-8")

async def scrape():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(
            viewport={"width": 1440, "height": 1100},
            locale="en-GB",
            timezone_id="Africa/Algiers",
        )
        try:
            await prepare_search(page)
            body = await page.locator("body").inner_text()
            return parse_appointment_cards(body)
        except Exception as exc:
            await capture_debug(page, exc)
            raise
        finally:
            await browser.close()

def telegram_call(method, payload):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN GitHub secret.")
    response = requests.post(
        f"https://api.telegram.org/bot{token}/{method}",
        json=payload,
        timeout=25,
    )
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API error: {result}")
    return result.get("result")

def send_message(message):
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not chat_id:
        raise RuntimeError("Missing TELEGRAM_CHAT_ID GitHub secret.")
    telegram_call("sendMessage", {
        "chat_id": chat_id,
        "text": message,
        "disable_web_page_preview": True,
    })

def format_appointment(item):
    return (
        f"📅 {item['date']}\n"
        f"📍 {item['centre']} – {item['city']}\n"
        f"🎓 IELTS {item['test_type']} ({item['mode']})\n"
        f"Listening / Reading / Writing: {item['lrw_time']}\n"
        f"Speaking ({item['speaking_date']}): {item['speaking_time']}\n"
        f"💳 {item['price']}\n"
        f"الحجز الرسمي: {BOOKING_URL}"
    )

def main():
    state = load_state()
    appointments = asyncio.run(scrape())
    current = {x["id"]: x for x in appointments}
    old = {x["id"]: x for x in state.get("appointments", [])}
    first_run = not state.get("initialized", False)

    if first_run:
        if appointments:
            lines = [
                "✅ بدأ OranIELTSBot مراقبة مواعيد British Council في وهران.",
                "هذه المواعيد كانت ظاهرة عند أول فحص؛ ليست إشعاراً بموعد جديد.",
                "",
            ]
            lines.extend(format_appointment(x) for x in appointments[:10])
            send_message("\n\n".join(lines))
        else:
            send_message(
                "✅ بدأ OranIELTSBot مراقبة British Council – Oran – IELTS Academic.\n"
                "لم تظهر بطاقات مواعيد مستقبلية في أول فحص.\n"
                f"رابط الحجز: {BOOKING_URL}"
            )
    else:
        new_items = [x for key, x in current.items() if key not in old]
        for item in new_items:
            send_message("🚨 موعد IELTS جديد في وهران!\n\n" + format_appointment(item))

    state["initialized"] = True
    state["appointments"] = list(current.values())
    state["last_successful_check"] = datetime.now(TZ).isoformat(timespec="seconds")
    save_state(state)
    log.info("Successful check. Future Oran IELTS Academic cards: %d", len(appointments))

if __name__ == "__main__":
    main()
