import cv2
import numpy as np
import pytesseract
import pyautogui
import mss
import time
import csv
import logging
import hashlib
import keyboard
import os
from PIL import Image
from pathlib import Path
from datetime import datetime

# =========================
# USER CONFIG
# =========================
h = "HAMMERS"
g = "GEMS"
hammer_or_gem = g # !!!!!!!!!! CHANGE THIS TO BE h OR g DEPENDING ON WHAT YOU WANT

TARGET_MONITOR = 3
START_DELAY = 5
SCROLL_AMOUNT = -501
SCROLL_DELAY = 0.35
STOP_AFTER_EMPTY = 15  # scrolls with no new items

# Close Any Open Menu
CLOSE_BUTTON_COORDS = (1372, 272)
HAMMER_BUTTON_COORDS = (546, 315)
GEM_BUTTON_COORDS = (550, 380)

SCROLLER_COMPENSATOR_LIMIT = 3

# Inventory grid (1080p @ 1x UI)
INV_X = 600
INV_Y = 310
INV_W = 1100
INV_H = 650

COLS = 5
ROWS = 3

OUTPUT_CSV = f"{hammer_or_gem}_inventory_export.csv"
LOG_FILE = f"{hammer_or_gem}_inventory_debug.log"
SORTED_OUTPUT_IMAGES_PATH = f"labelled_items/{hammer_or_gem}"
ILLEGAL_CHARACTERS = ["\n", "\\", "*", "/", ":"]
LEGAL_TEXT_COLOURS = {
    (255, 255, 255): "Default",
    (255, 255, 0): "Legendary",
    (255, 170, 0): "Elusive",
    (255, 0, 255): "Epic",
    (0, 255, 255): "Rare",
    (0, 255, 0): "Common"
}

# =========================
# GRID DEFINITIONS
# =========================

def make_grid(x1, y1, w, h, rows=3, cols=5):
    return [[ [x1 + c*w, y1 + r*h, w, h] for c in range(cols) ] for r in range(rows)]

# top grid
x1, y1, w, h = 662, 350, 822-662, 510-350
BOX_LOCATIONS = make_grid(x1, y1, w, h)
# bottom grid
x2, y2, w, h = 662, 407, 822-662, 510-350
BOTTOM_BOX_LOCATIONS = make_grid(x2, y2, w, h)

# =========================
# LOGGING
# =========================

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logging.info("===== INVENTORY SCAN STARTED =====")

# =========================
# START DELAY
# =========================

print(f"Starting in {START_DELAY} seconds. Switch to the game window now.")
for i in range(START_DELAY, 0, -1):
    print(f"{i}...")
    time.sleep(1)
print("Scanning started. Press 'P' to pause/resume.\n")

# =========================
# MONITOR SETUP
# =========================

sct = mss.mss()
monitor = sct.monitors[TARGET_MONITOR]
MON_X = monitor["left"]
MON_Y = monitor["top"]

# =========================
# FORCE INVENTORY FOCUS
# =========================

FOCUS_X = INV_X + 100
FOCUS_Y = INV_Y + 100
pyautogui.moveTo(MON_X + FOCUS_X, MON_Y + FOCUS_Y, duration=0.2)
pyautogui.click()
time.sleep(0.3)

# =========================
# UTILITY FUNCTIONS
# =========================

def read_quantity(counter_box):
    text = pytesseract.image_to_string(counter_box).strip()
    return text if text else "1"

def read_name(text_box, labelled_path=SORTED_OUTPUT_IMAGES_PATH):
    if text_box.size == 0:
        return "UNCONFIRMED"

    os.makedirs(labelled_path, exist_ok=True)

    # First, check if this image already has a labelled file (manual labels)
    for f_name in os.listdir(labelled_path):
        f_path = os.path.join(labelled_path, f_name)
        try:
            labelled_image = np.array(Image.open(f_path).convert("RGB"))
            labelled_image = cv2.cvtColor(labelled_image, cv2.COLOR_RGB2BGR)
        except Exception:
            continue

        # Compare sizes first
        if labelled_image.shape == text_box.shape and np.array_equal(labelled_image, text_box):
            # Found a match, return the name from filename
            return Path(f_name).stem
    print("Not seen this before! Saving it for clarification :)")
    # No match found, do OCR
    np_image = np.array(text_box)
    mask = np.zeros(np_image.shape[:2], dtype=bool)
    for colour in LEGAL_TEXT_COLOURS.keys():
        mask |= np.all(np_image == colour, axis=-1)
    cleaned_np = np.zeros_like(np_image)
    cleaned_np[mask] = np_image[mask]

    if cleaned_np.size == 0:
        text = "UNCONFIRMED"
    else:
        text = pytesseract.image_to_string(cleaned_np).strip()
        # Remove illegal characters for filenames
        for c in ILLEGAL_CHARACTERS:
            text = text.replace(c, "")
        if not text:
            text = "UNCONFIRMED"

    # Save the image with readable name
    safe_fname = f"{text}.png"
    save_path = os.path.join(labelled_path, safe_fname)
    # Avoid overwriting existing file
    if not os.path.exists(save_path):
        Image.fromarray(cv2.cvtColor(text_box, cv2.COLOR_BGR2RGB)).save(save_path)

    return text


def get_colour(text_box):
    for colour, name in LEGAL_TEXT_COLOURS.items():
        mask = np.all(text_box == colour, axis=-1)
        if np.any(mask):
            return name
    return "Unknown"

def get_sets(img, inventory, inventory_stack, bottom_set=False):
    new_tiles = 0
    new_entry = {}
    grid = BOTTOM_BOX_LOCATIONS if bottom_set else BOX_LOCATIONS

    for r in range(ROWS):
        for c in range(COLS):
            if bottom_set:
                print(r,c)
            x, y, w, h = grid[r][c]
            # Safety check
            if y+h > img.shape[0] or x+w > img.shape[1]:
                continue
            if bottom_set:
                print(1)
            box = img[y:y+h, x:x+w]
            if box.size == 0:
                continue
            if bottom_set:
                print(2)
            # safe slicing
            text_start = min(130, box.shape[0])
            counter_start_x = min(125, box.shape[1])
            counter_end_y = min(26, box.shape[0])
            text_box = box[text_start:, :]
            counter_box = box[:counter_end_y, counter_start_x:]

            if bottom_set:
                print(text_box.size, counter_box.size)
            # skip empty boxes
            if text_box.size == 0 or counter_box.size == 0:
                continue
            if bottom_set:
                print(3)

            name = read_name(text_box)
            quantity = read_quantity(counter_box)
            colour = get_colour(text_box)
            if name not in inventory:
                new_entry[name] = {"quantity": quantity, "colour": colour}
                new_tiles += 1

    if new_entry:
        inventory_stack.append(new_entry)
    return new_tiles, inventory_stack


# =========================
# MAIN LOOP
# =========================

seen = set()
inventory = {}
inventory_stack = []

empty_scrolls = 0
paused = False
scroll_count = 0
scrolling = True
while scrolling:
    if keyboard.is_pressed("p"):
        paused = not paused
        state = "PAUSED" if paused else "RESUMED"
        print(state)
        logging.info(state)
        time.sleep(0.5)
    if paused:
        time.sleep(0.1)
        continue

    scroll_count += 1
    screenshot = np.array(sct.grab(monitor))
    img = cv2.cvtColor(screenshot, cv2.COLOR_BGRA2BGR)

    new_tiles = 0
    # top set
    nt, inventory_stack = get_sets(img, inventory, inventory_stack, bottom_set=False)
    new_tiles += nt

    # bottom set
    #nt, inventory_stack = get_sets(img, inventory, inventory_stack, bottom_set=True)
    #new_tiles += nt

    # If no new tiles found, read **bottom set one last time** to flush stack
    if new_tiles == 0:
        print("No new tiles detected. Scanning bottom set one last time...")
        nt, inventory_stack = get_sets(img, inventory, inventory_stack, bottom_set=True)
        print(nt)
        print(inventory_stack)
        # Flush all stacked entries into inventory
        for stack_item in inventory_stack:
            for name, data in stack_item.items():
                print(name)
                inventory[name] = data
        inventory_stack.clear()
        scrolling = False  # stop scrolling

    # If new tiles found, flush them immediately into inventory
    elif new_tiles > 0:
        for stack_item in inventory_stack:
            for name, data in stack_item.items():
                inventory[name] = data
        inventory_stack.clear()
        empty_scrolls = 0

    seen.update(inventory.keys())
    print(f"Scroll {scroll_count}: {new_tiles} new tiles | total unique {len(seen)}")

    # Scroll
    if scroll_count % SCROLLER_COMPENSATOR_LIMIT != 0:
        pyautogui.scroll(SCROLL_AMOUNT + 1)
    else:
        pyautogui.scroll(SCROLL_AMOUNT)
    time.sleep(SCROLL_DELAY)


# =========================
# EXPORT
# =========================

with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["Item", "Quantity", "Colour"])
    for name, data in sorted(inventory.items()):
        writer.writerow([name, data["quantity"], data["colour"]])

print(f"\nDone! {len(inventory)} items exported.")
print(f"CSV: {OUTPUT_CSV}")
