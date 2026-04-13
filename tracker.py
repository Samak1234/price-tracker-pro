"""
Abros Shoes Price Tracker - Production Grade Web Scraper
--------------------------------------------------------
Architecture: Decoupled Modular Design
Purpose: Automated monitoring of e-commerce pricing using multi-strategy 
         parsing (Heuristics) to ensure high data reliability.
"""





import argparse
import json
import re
import time
from typing import Iterable, Optional

import requests
from bs4 import BeautifulSoup

URL = "https://abrosshoes.com/products/wagon-hyper-fuse-sports-shoes-for-men"
TARGET_PRICE = 1500
CHECK_INTERVAL_SECONDS = 30
TIMEOUT_SECONDS = 20

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
}


def sanitize_price(price_text: str) -> Optional[int]:
    text = (price_text or "").strip()
    if not text:
        return None

    decimal_match = re.search(r"(\d[\d,]*\.\d{2})", text)
    if decimal_match:
        return int(float(decimal_match.group(1).replace(",", "")))

    integer_match = re.search(r"(\d[\d,]*)", text)
    if integer_match:
        return int(integer_match.group(1).replace(",", ""))

    return None


def parse_price_candidates(soup: BeautifulSoup) -> Iterable[int]:
    meta_price = soup.select_one('meta[property="product:price:amount"]')
    if meta_price and meta_price.get("content"):
        amount = sanitize_price(meta_price["content"])
        if amount is not None:
            yield amount

    for script in soup.select('script[type="application/ld+json"]'):
        raw_json = script.string or script.get_text(strip=True)
        if not raw_json:
            continue

        try:
            payload = json.loads(raw_json)
        except json.JSONDecodeError:
            continue

        for amount in extract_prices_from_json(payload):
            yield amount

    selectors = [
        ".price-item--regular",
        ".price__regular .price-item",
        ".price .price-item",
        ".price",
        "[data-product-price]",
        "[class*='price']",
    ]
    seen_text = set()
    for selector in selectors:
        for element in soup.select(selector):
            text = " ".join(element.stripped_strings)
            if not text or text in seen_text:
                continue
            seen_text.add(text)

            amount = sanitize_price(text)
            if amount is not None and 100 <= amount <= 100000:
                yield amount


def extract_prices_from_json(payload) -> Iterable[int]:
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key == "price":
                amount = sanitize_price(str(value))
                if amount is not None:
                    yield amount
            else:
                yield from extract_prices_from_json(value)
    elif isinstance(payload, list):
        for item in payload:
            yield from extract_prices_from_json(item)


def extract_price(html: str) -> int:
    soup = BeautifulSoup(html, "lxml")

    for amount in parse_price_candidates(soup):
        return amount

    raise ValueError("Could not find a valid price on the page.")


def fetch_price() -> int:
    response = requests.get(URL, headers=HEADERS, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return extract_price(response.text)


def notify_target_hit(current_price: int) -> None:
    print("\a", end="")
    print("ALERT: Target price reached!")
    print(f"Current price: Rs {current_price}")
    print(f"Target price: Rs {TARGET_PRICE}")


def check_price() -> None:
    print("\n--- Checking Live Price ---")
    try:
        current_price = fetch_price()
        print("Status: SUCCESS")
        print(f"Product Price: Rs {current_price}")

        if current_price <= TARGET_PRICE:
            notify_target_hit(current_price)
        else:
            difference = current_price - TARGET_PRICE
            print(f"Target not reached yet. Need Rs {difference} more drop.")

    except requests.RequestException as error:
        print(f"Status: Network Error - {error}")
    except Exception as error:
        print(f"Status: Error - {error}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Track the live price of an Abros product."
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single price check and exit.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    if args.once:
        check_price()
    else:
        while True:
            check_price()
            print(f"Next check in {CHECK_INTERVAL_SECONDS // 60} minutes...")
            time.sleep(CHECK_INTERVAL_SECONDS)
