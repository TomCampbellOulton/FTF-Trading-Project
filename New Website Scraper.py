from playwright.sync_api import sync_playwright

from bs4 import BeautifulSoup
import json
import os
import re

save_json = False
BASE_SITE = "https://ftf-values.base44.app/"
RARITIES = ["Commons", "Rares", "Epics", "Legendaries"]
STABILITIES = ["Rising", "Improving", "Doing Well", "Stable", "Fluctuating", "Struggling", "Receding", "Dropping"]

def parse_date(date_str):
    # Match: Month DaySuffix, Year
    match = re.match(r"([A-Za-z]+)\s+(\d+)(st|nd|rd|th)?,\s*(\d{4})", date_str)
    
    if not match:
        raise ValueError("Date format not recognized")

    month = match.group(1)
    day = match.group(2)
    year = match.group(4)

    return day, month, year

webpages = {}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)  # headless=True avoids opening a window

    for rarity in RARITIES:
        site = f"{BASE_SITE}{rarity}"
        print(f"Loading site: {site}")
        page = browser.new_page()

        # Go to the page and wait until network is idle (all JS data loaded)
        page.goto(site, wait_until="networkidle")

        # Get the full HTML content
        html_content = page.content()

        webpages[rarity] = html_content
        
        page.close()

    browser.close()

all_items = []

for rarity in RARITIES:
    last_updated = None
    rarity_items = "Name,Value,Range,Stability,Demand,Extra,\n"
    
    soup = BeautifulSoup(webpages[rarity], "html.parser")

    # Get the Date
    if last_updated is None:
        label = soup.find("div", string="Last Updated")
        if label:
            value = label.find_next_sibling("div")
            if value:
                last_updated = value.get_text(strip=True)
                print(last_updated)

    cards = soup.select("div.bg-slate-900\\/80")
    print(f"{rarity}: found {len(cards)} items")

    for card in cards:
        name = card.select_one("h3")
        rarity_text = card.select_one("div.uppercase.text-lime-400")
        value = card.select_one("span.text-base.font-bold")
        image = card.select_one("img")

        # ---------------- Stability ----------------
        stability = None
        value_row = card.select_one("div.flex.items-center.justify-between.gap-2.mb-1")
        if value_row:
            for span in value_row.select("div.inline-flex span"):
                text = span.get_text(strip=True)
                if text in STABILITIES:
                    stability = text
                    break

        # ---------------- Extra info ----------------
        extra_info = None

        # Value badge (e.g. Niche)
        value_badge = card.select_one("div.bg-cyan-500\\/20 span")
        if value_badge:
            extra_info = value_badge.get_text(strip=True)

        # Notes like "Overpaid For"
        note_div = card.select_one("div[class*='bg-green-500/20']")
        if note_div:
            extra_info = note_div.get_text(strip=True)

        final_stability = stability

        # Range
        value_range = "[N/A]"
        range_div = card.select_one("div[class*='text-slate-400']")
        if range_div:
            range_text = range_div.text.strip()  # Example: 'Range: 480-520'
            match = re.search(r"Range:\s*(\d+)-(\d+)", range_text)
            if match:
                min_range = int(match.group(1))
                max_range = int(match.group(2))
                value_range = f"[{min_range} - {max_range}]"

        # Demand = filled stars
        # Full stars (direct svg, not inside relative container)
        full_stars = 0
        half_star = 0
        for svg in card.select("svg.fill-amber-400"):
            # If this svg is inside a half-star container
            if svg.find_parent("div", class_="absolute"):
                half_star = 1
            else:
                full_stars += 1

        demand = full_stars + (0.5 if half_star else 0)

        # Json Format
        item = {
            "name": name.text.strip() if name else None,
            "rarity": rarity_text.text.strip() if rarity_text else rarity[:-1],
            "value": int(value.text.strip()) if value else None,
            "demand": demand,
            "stability": stability,
            "range": value_range,
            "extra": extra_info,
            "image": image["src"] if image else None
        }

        all_items.append(item)

        # CSV Format
        rarity_items += f"{item['name']},{item['value']},{item['range']},{item['stability']},{item['demand']},{item['extra']},\n"
        

    # Save the data to a csv
    # Desired Date Format YYYY-M*-D*
    # Current Date Format M* D*, YYYY
    day, month, year = parse_date(last_updated)
    date = f"{year}-{month}-{day}"
    
    f_name = f"{date}-{rarity}.csv"

    # Make folder
    folder_path = "Values"
    os.makedirs(folder_path, exist_ok=True)

    f_path = f"{folder_path}/{f_name}"
    with open(f_path, "w") as f:
        print("Saved the data in a csv :)")
        f.write(rarity_items)

# Save extracted data
if save_json:
    with open("ftf_values.json", "w", encoding="utf-8") as f:
        json.dump(all_items, f, indent=2)

print(f"\nExtracted {len(all_items)} total items")
