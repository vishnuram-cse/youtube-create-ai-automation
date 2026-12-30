import os
import re
import glob
import json
import time
import subprocess
import winsound
from datetime import datetime
import uiautomator2 as u2
from google import genai

# ==========================================
# CONFIGURATION (Inge unga details-a maathikonga)
# ==========================================
DEVICE_IP = "192.0.0.4:5555"

# Auto HTML Folder Loader:
# SCENES_DIR-la ethana .html files (1_to_30, 31_to_60, ..., 181_to_200) pottalum auto-sort aagi load aagum.
# SCENES_DIR illana D:\automation\ folder-la irukkura scenes_*.html files-a automatically edukkum.
SCENES_DIR = r"D:\automation\scenes"
FALLBACK_BASE_DIR = r"D:\automation"

# Manual fallback list (mela auto-scan-la ethuvum kidaikalana mattum use aagum)
MANUAL_HTML_FILES = [
    r"D:\automation\scenes_1_to_30.html",
    r"D:\automation\scenes_31_to_60.html",
]

# Multi-Character Support (Up to 6 Characters in Gallery Rows 1 & 2 | Max 3 per Scene)
# Ungaluku thevaiyana character images-a D:\automation\characters\ (alladhu D:\automation\) la podunga.
# Endha files disk-la irukko adha mattum auto-detect panni Gallery top slots (1 to 6) la lock pannum.
CHARACTER_DIR = r"D:\automation\characters"
PHONE_GALLERY_DIR = "/sdcard/DCIM/Camera"
MAX_CHARACTERS_PER_SCENE = 3

CHARACTER_PROFILES = [
    {
        "name": "Female",
        "filename": "female.jpg",
        "keywords": ["wife", "female", "woman", "mother", "amma", "mom", "girl", "lady"],
    },
    {
        "name": "Male",
        "filename": "male.jpg",
        "keywords": ["husband", "male", "man", "father", "appa", "dad", "farmer", "boy"],
    },
    {
        "name": "Grandpa",
        "filename": "grandpa.jpg",
        "keywords": ["grandpa", "grandfather", "thatha", "old man", "elderly man"],
    },
    {
        "name": "Grandma",
        "filename": "grandma.jpg",
        "keywords": ["grandma", "grandmother", "paatti", "old woman", "elderly woman"],
    },
    {
        "name": "Son",
        "filename": "son.jpg",
        "keywords": ["son", "young boy", "little boy", "child boy", "brother"],
    },
    {
        "name": "Daughter",
        "filename": "daughter.jpg",
        "keywords": ["daughter", "young girl", "little girl", "child girl", "sister"],
    },
]

# Exact 2-Row Gallery Grid Coordinates (1080x2400 screen, 3 columns, no scroll needed for 6 characters)
# Row 1: y=519 | Row 2: y=865 (row step ~346 px)
GALLERY_SLOT_COORDS = [
    (194, 519),  # Slot 1 (Row 1, Col 1)
    (540, 519),  # Slot 2 (Row 1, Col 2)
    (886, 519),  # Slot 3 (Row 1, Col 3)
    (194, 865),  # Slot 4 (Row 2, Col 1)
    (540, 865),  # Slot 5 (Row 2, Col 2)
    (886, 865),  # Slot 6 (Row 2, Col 3)
]

# Unga Google Accounts-a neenga use panna virumbura order-la podunga
GOOGLE_ACCOUNTS = [
    "vishnuramvs510@gmail.com",        # Kadhai Neram
    "mentalking10001@gmail.com",       # Mental King
    "insight.00official@gmail.com",    # INSIGHT
    "prasanthelumalai9@gmail.com",     # RC_அMMU_GAMING
    "sachin111teghra@gmail.com",       # SACHIN KUMAR
    "vishnuramvs69@gmail.com",         # VishnuRam VS
    "vishnuramsurendran510@gmail.com", # Vishnuram Surendran
    "pradeep23092006@gmail.com",       # Rasika
    "premasuresh1081@gmail.com",       # Prema suresh
    "vishnuram112007@gmail.com",       # Vishnu Ram
    "vishnuramvs121.cse@dgct.ac.in",   # vishnuramvs CSE 2024
    "v44329861@gmail.com",             # Vishnu
    "vishnuramvs007@gmail.com",        # VishnuRam VS
    "vishnuramvs122@gmail.com",        # Vishnu Ram
    "vishnuramvs111@gmail.com",        # Vishnu Ram VS
]

# Free Gemini API Key (Google AI Studio-la irundhu eduthadhu)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY_HERE")

YT_CREATE_PACKAGE = "com.google.android.apps.youtube.producer"
PROGRESS_FILE = "automation_progress.json"
REPORT_FILE = "account_usage_report.txt"

# Timeouts (seconds)
GEN_TIMEOUT = 300       # 5 minutes for AI video generation
EXPORT_TIMEOUT = 600    # 10 minutes for project export (1% -> 100%)
IMPORT_TIMEOUT = 600    # 10 minutes for importing/merging exported videos on phone


# ==========================================
# HELPER FUNCTIONS
# ==========================================
def notify_user(title, message, beeps=3):
    """Windows-la sound + terminal alert kodukkum"""
    print(f"\n{'='*55}\n🔔 {title}\n{message}\n{'='*55}\n")
    for _ in range(beeps):
        winsound.Beep(1000, 350)
        time.sleep(0.15)


def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            data.setdefault("completed_scenes", [])
            data.setdefault("current_account_index", 0)
            data.setdefault("account_log", [])
            data.setdefault("exported_count", 0)
            data.setdefault("day_sessions", 1)
            return data
    return {
        "completed_scenes": [],
        "current_account_index": 0,
        "account_log": [],
        "exported_count": 0,
        "day_sessions": 1,
    }


def save_progress(state):
    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def log_account_usage(state, account_name, scene_num):
    """Endha account endha order-la use aachunu log pannum"""
    entry = {
        "order": len(state["account_log"]) + 1,
        "account": account_name,
        "started_at_scene": scene_num,
        "day_session": state.get("day_sessions", 1),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if not state["account_log"] or state["account_log"][-1]["account"] != account_name:
        state["account_log"].append(entry)
        save_progress(state)


def write_final_report(state):
    """Kadaisiya Chronological Google ID Report uruvaakkum"""
    lines = [
        "=== YouTube Create Automation v7: Chronological Google Account Report ===",
        f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Total Scenes Completed: {len(state['completed_scenes'])}",
        f"Total Exported Video Parts (On Phone): {state.get('exported_count', 0)}",
        f"Total Day Sessions: {state.get('day_sessions', 1)}",
        "",
        "Accounts Used (In Exact Order):",
    ]
    for item in state["account_log"]:
        day_tag = f"Day {item.get('day_session', 1)} | " if item.get("day_session") else ""
        lines.append(
            f"{item['order']}. {item['account']} "
            f"({day_tag}Started at Scene {item['started_at_scene']} | {item['timestamp']})"
        )
    report_text = "\n".join(lines)
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write(report_text)
    print("\n" + report_text + "\n")
    print(f"📄 Report saved to: {os.path.abspath(REPORT_FILE)}")


# ==========================================
# v7 NEW: AUTO HTML FOLDER LOADER (100-200+ SCENES)
# ==========================================
def natural_sort_key(filepath):
    """scenes_1_to_30.html -> scenes_31_to_60.html -> scenes_101_to_130.html nu correct numeric order-la sort pannum"""
    basename = os.path.basename(filepath)
    parts = re.split(r"(\d+)", basename)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def discover_html_files():
    """
    1. First D:\\automation\\scenes\\*.html scan pannum.
    2. Anga illana D:\\automation\\scenes*.html scan pannum.
    3. Adhuvum illana MANUAL_HTML_FILES use pannum.
    """
    found_files = []

    if os.path.isdir(SCENES_DIR):
        found_files = glob.glob(os.path.join(SCENES_DIR, "*.html"))

    if not found_files and os.path.isdir(FALLBACK_BASE_DIR):
        found_files = glob.glob(os.path.join(FALLBACK_BASE_DIR, "scenes*.html"))

    if not found_files:
        found_files = [p for p in MANUAL_HTML_FILES if os.path.exists(p)]

    found_files = sorted(set(found_files), key=natural_sort_key)

    print(f"📂 HTML Files Discovered ({len(found_files)}):")
    for idx, fpath in enumerate(found_files, 1):
        print(f"   {idx}. {fpath}")
    return found_files


def parse_html_scenes(file_paths):
    """
    HTML files-la irukkura <script>-la ulla `const scenes = [...];` JSON-la irundhu
    ella scenes-aiyum (100, 200+ scenes) exact order-la load pannum.
    """
    scenes = []
    scene_counter = 1

    for path in file_paths:
        if not os.path.exists(path):
            print(f"⚠️ File not found: {path}")
            continue

        with open(path, "r", encoding="utf-8") as f:
            content = f.read()

        match = re.search(r"const\s+scenes\s*=\s*(\[.*?\])\s*;", content, re.DOTALL)
        if not match:
            print(f"⚠️ 'const scenes = [...];' kidaikala: {path}")
            continue

        try:
            raw_list = json.loads(match.group(1))
        except json.JSONDecodeError as e:
            print(f"❌ JSON parse error in {path}: {e}")
            continue

        for item in raw_list:
            prompt_text = item.get("prompt", "").strip()
            char_label = item.get("characters", "").strip()
            if prompt_text:
                scenes.append({
                    "scene_num": scene_counter,
                    "raw_id": item.get("id", scene_counter),
                    "character": char_label,
                    "prompt": prompt_text,
                })
                scene_counter += 1

    print(f"✅ Total scenes loaded: {len(scenes)}")
    return scenes


# ==========================================
# v7 NEW: MULTI-CHARACTER REGISTRY & 2-ROW ADB SYNC (UP TO 6 CHARS)
# ==========================================
def resolve_character_image_path(filename):
    """CHARACTER_DIR alladhu FALLBACK_BASE_DIR-la .jpg / .png / .jpeg check pannum"""
    stem, ext = os.path.splitext(filename)
    candidate_exts = [ext, ".jpg", ".jpeg", ".png", ".webp"]
    search_dirs = [CHARACTER_DIR, FALLBACK_BASE_DIR]

    for folder in search_dirs:
        if not os.path.isdir(folder):
            continue
        for c_ext in candidate_exts:
            full_path = os.path.join(folder, f"{stem}{c_ext}")
            if os.path.exists(full_path):
                return full_path
    return None


def get_active_characters():
    """Disk-la irukkura character images-a mattum active list-a (max 6 slots) build pannum"""
    active = []
    for profile in CHARACTER_PROFILES:
        img_path = resolve_character_image_path(profile["filename"])
        if img_path and len(active) < len(GALLERY_SLOT_COORDS):
            slot_index = len(active)
            active.append({
                "name": profile["name"],
                "path": img_path,
                "keywords": [k.lower() for k in profile["keywords"]] + [profile["name"].lower()],
                "slot_index": slot_index,
                "coords": GALLERY_SLOT_COORDS[slot_index],
            })

    if active:
        print(f"👥 Active Character Slots ({len(active)} / 6):")
        for ch in active:
            print(f"   Slot {ch['slot_index'] + 1} {ch['coords']} -> {ch['name']} ({os.path.basename(ch['path'])})")
    else:
        print("ℹ️ No local character images found for ADB sync (fallback to manual gallery positions).")
    return active


def sync_character_images_to_top(active_chars):
    """
    ADB Auto-Top Character Sync (Up to 6 Characters):
    Reverse order-la (last slot first -> Slot 1 last) push + touch + media scan pannum.
    Idhanaala Phone Gallery-la:
      Row 1 = Slot 1, Slot 2, Slot 3
      Row 2 = Slot 4, Slot 5, Slot 6
    nu exact-a top-la lock aagum!
    """
    if not active_chars:
        return

    print(f"🖼️ Syncing {len(active_chars)} character image(s) to top of phone gallery...")
    try:
        # Push in REVERSE order so Slot 0 becomes the newest (top-left) image
        for ch in reversed(active_chars):
            ext = os.path.splitext(ch["path"])[1].lower() or ".jpg"
            safe_name = re.sub(r"[^a-z0-9_]", "", ch["name"].lower())
            remote_path = f"{PHONE_GALLERY_DIR}/char_slot{ch['slot_index'] + 1}_{safe_name}{ext}"

            subprocess.run(
                ["adb", "-s", DEVICE_IP, "push", ch["path"], remote_path],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            subprocess.run(["adb", "-s", DEVICE_IP, "shell", "touch", remote_path], check=False)
            subprocess.run(
                [
                    "adb", "-s", DEVICE_IP, "shell", "am", "broadcast",
                    "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                    "-d", f"file://{remote_path}"
                ],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            time.sleep(1.5)

        time.sleep(1.0)
        print("✅ All active character images locked at top of Gallery (Rows 1–2).")
    except Exception as e:
        print(f"⚠️ Character image sync failed (continuing anyway): {e}")


def strip_leading_number(prompt_text):
    """Prompt aarambathula irukkura 'Scene 1:', '01.', '1.' maari numbers-a remove pannum"""
    cleaned = re.sub(r"^\s*(?:scene\s*)?\d+\s*[:.\-\)]*\s*", "", prompt_text, flags=re.IGNORECASE)
    return cleaned.strip()


def rewrite_prompt_with_gemini(original_prompt):
    """
    Gemini API moolama meaning/story maarama words-a mattum policy-safe-a rewrite pannum.
    """
    if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY_HERE":
        print("⚠️ Gemini API Key set pannala.")
        return None

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        instruction = (
            "Rewrite the following AI video generation prompt using softer, policy-safe wording "
            "so it passes YouTube Create's content filter. "
            "CRITICAL RULES:\n"
            "1. Do NOT change the meaning, characters, setting, or actions.\n"
            "2. Keep it under 850 characters.\n"
            "3. Do NOT include any scene numbers or introductory text.\n"
            "4. Return ONLY the rewritten prompt text.\n\n"
            f"Original prompt:\n{original_prompt}"
        )
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=instruction,
        )
        rewritten = response.text.strip()
        if rewritten:
            print("✨ Gemini API rewrite successful.")
            return rewritten
    except Exception as e:
        print(f"⚠️ Gemini API rewrite failed: {e}")

    return None


# ==========================================
# UI AUTOMATION ACTIONS (EXACT SELECTORS FROM DUMPS)
# ==========================================
def tap_if_exists(d, text=None, text_contains=None, desc=None, desc_contains=None, timeout=5):
    if text:
        el = d(text=text)
    elif text_contains:
        el = d(textContains=text_contains)
    elif desc:
        el = d(description=desc)
    elif desc_contains:
        el = d(descriptionContains=desc_contains)
    else:
        return False

    if el.wait(timeout=timeout):
        el.click()
        return True
    return False


def ensure_on_video_generation_screen(d):
    """
    Home / Projects screen-la irundha:
      1. 'Create project' ('+' icon) click pannum
      2. 'Generate video' click panni Video generation screen-ku pogum
    """
    if d(description="Add media").exists or d(description="Video generation").exists:
        print("✅ Already on 'Video generation' screen.")
        return

    print("➕ Opening 'Create project' ('+' icon) -> 'Generate video'...")
    if d(description="Create project").wait(timeout=4):
        d(description="Create project").click()
        time.sleep(1.5)

    if d(description="Generate video").wait(timeout=5):
        d(description="Generate video").click()
        time.sleep(1.5)
    elif d(descriptionContains="Generate\nvideo").wait(timeout=3):
        d(descriptionContains="Generate\nvideo").click()
        time.sleep(1.5)
    elif d(textContains="Generate video").wait(timeout=3):
        d(textContains="Generate video").click()
        time.sleep(1.5)
    else:
        notify_user(
            "Manual Step Needed",
            "'Generate video' button kidaikala. Phone-la 'Generate video' thottutu Enter thattunga.",
            beeps=1,
        )
        input("Press Enter once on 'Video generation' screen...")


def match_characters_for_scene(character_str, prompt_text, active_chars):
    """
    HTML 'characters' field-a first priority-a check pannum;
    then 'prompt_text' check panni max 3 characters (YouTube Create limit) return pannum.
    """
    matched = []
    char_lower = character_str.lower()
    prompt_lower = prompt_text.lower()

    # Pass 1: Match from explicit 'characters' label first
    for ch in active_chars:
        if any(re.search(rf"\b{re.escape(kw)}\b", char_lower) for kw in ch["keywords"]):
            matched.append(ch)

    # Pass 2: If no explicit label matches, check prompt_text
    if not matched:
        for ch in active_chars:
            if any(re.search(rf"\b{re.escape(kw)}\b", prompt_lower) for kw in ch["keywords"]):
                matched.append(ch)

    # Enforce YouTube Create's strict 3-character reference limit
    if len(matched) > MAX_CHARACTERS_PER_SCENE:
        print(f"⚠️ {len(matched)} characters matched; capping to max {MAX_CHARACTERS_PER_SCENE} (YouTube Create limit).")
        matched = matched[:MAX_CHARACTERS_PER_SCENE]

    return matched


def select_character_reference(d, character_str, prompt_text, active_chars):
    """
    Up to 6 character slots-la irundhu scene-ku thevaiyana max 3 characters-a auto-select pannum.
    Active local images illana, v6 style 2-character fallback (Female=Slot 1, Male=Slot 2) work aagum.
    """
    if d(description="Remove reference image").exists:
        print("ℹ️ Reference image already attached.")
        return

    if active_chars:
        to_select = match_characters_for_scene(character_str, prompt_text, active_chars)
        if not to_select:
            return
    else:
        # Fallback if no local images were synced via ADB
        source_text = (character_str + " " + prompt_text).lower()
        to_select = []
        if any(k in source_text for k in ["wife", "female", "woman", "grandmother", "paatti", "girl"]):
            to_select.append({"name": "Female", "slot_index": 0, "coords": GALLERY_SLOT_COORDS[0]})
        if any(k in source_text for k in ["husband", "male", "man", "farmer", "grandfather", "thatha", "boy"]):
            to_select.append({"name": "Male", "slot_index": 1, "coords": GALLERY_SLOT_COORDS[1]})
        if not to_select:
            return

    names_str = ", ".join(f"{c['name']} (Slot {c['slot_index'] + 1})" for c in to_select)
    print(f"👤 Character detect ({character_str}): Selecting [{names_str}]")

    if not tap_if_exists(d, desc="Add media", timeout=5):
        tap_if_exists(d, desc_contains="Add media", timeout=3)
    time.sleep(1.5)

    for ch in to_select:
        x, y = ch["coords"]
        print(f"   👉 Tapping {ch['name']} at Slot {ch['slot_index'] + 1} ({x}, {y})...")
        d.click(x, y)
        time.sleep(0.6)

    if not (
        tap_if_exists(d, desc="Done", timeout=5)
        or tap_if_exists(d, text="Done", timeout=3)
        or tap_if_exists(d, desc_contains="Done", timeout=2)
    ):
        input("Characters select pannitu 'Done' koduthu Enter thattunga...")
    time.sleep(1.0)


def set_landscape_mode(d):
    """9:16-la irundha mattum click panni 16:9 (Landscape) aaga maathum."""
    if d(description="Aspect ratio: 16:9").exists:
        print("✅ Already in Landscape (16:9).")
        return

    if d(description="Aspect ratio: 9:16").wait(timeout=4):
        print("🔄 Switching Aspect ratio: 9:16 -> 16:9...")
        d(description="Aspect ratio: 9:16").click()
        time.sleep(0.8)
        if d(description="Aspect ratio: 16:9").exists:
            print("✅ Switched to Landscape (16:9)!")
    else:
        print("⚠️ Aspect ratio button not found (skipped).")


def enter_prompt_and_generate(d, prompt_text):
    """EditText-la prompt pottu, appear aagura 'Generate' (Arrow) button-a click pannum."""
    prompt_text = prompt_text[:850].strip()
    print(f"📝 Prompt ({len(prompt_text)} chars): {prompt_text[:80]}...")

    edit_box = d(className="android.widget.EditText")
    if not edit_box.wait(timeout=8):
        raise RuntimeError("Prompt input box (EditText) kandupidikka mudiyala!")

    edit_box.click()
    time.sleep(0.5)

    edit_box.set_text(prompt_text)
    time.sleep(1.0)

    gen_btn = d(description="Generate")
    if not gen_btn.wait(timeout=3):
        d.set_input_ime(True)
        d.send_keys(prompt_text)
        time.sleep(1.0)

    if gen_btn.wait(timeout=6):
        print("🚀 Tapping 'Generate' (Arrow button)...")
        gen_btn.click()
    else:
        raise RuntimeError("Prompt potta piragum 'Generate' (Arrow) button varala!")


def wait_for_generation_result(d):
    """5 nimisham (GEN_TIMEOUT = 300s) varaikkum wait panni result check pannum."""
    print(f"⏳ Waiting for video generation (up to {GEN_TIMEOUT // 60} mins)...")
    start_time = time.time()

    while time.time() - start_time < GEN_TIMEOUT:
        # 1. SUCCESS check FIRST
        if d(description="Use video").exists or d(text="Use video").exists:
            return "SUCCESS"

        # 2. Still generating? Keep waiting
        if d(descriptionContains="Generating video").exists:
            time.sleep(3)
            continue

        # 3. Limit Reached check
        if (
            d(textContains="reached your generation limit").exists
            or d(descriptionContains="reached your generation limit").exists
        ):
            return "LIMIT_REACHED"

        # 4. Prompt Violation check
        if (
            d(textContains="Can't create videos like that").exists
            or d(descriptionContains="Can't create videos like that").exists
            or d(textContains="Try something else").exists
            or d(descriptionContains="Try something else").exists
            or d(textContains="violation").exists
        ):
            return "VIOLATION"

        # 5. Temporary Error check
        if (
            d(textContains="Something went wrong").exists
            or d(descriptionContains="Something went wrong").exists
            or (d(description="Try again").exists and not d(description="Use video").exists)
        ):
            return "TRY_AGAIN"

        time.sleep(3)

    return "TIMEOUT"


# ==========================================
# PHONE-ONLY AUTO EXPORT & REVERSE-ORDER MERGE
# ==========================================
def export_current_project(d, label="Project"):
    """
    Phone-la mattum export pannum (No laptop pull/FFmpeg):
      - Timeline Export button: description="Export" [978,236][1080,338]
      - Export sheet Save button: description="Save to device" [49,2035][1031,2145]
      - Wait 1% -> 100% until "Upload to YouTube" / "Your video has been exported"
      - Close ('X') button: description="Close" [944,151][1046,253]
    """
    print(f"\n📦 Starting Phone Auto-Export ({label})...")

    # Video generation screen-la irundha Timeline-ku Back varum
    for _ in range(4):
        if d(description="Export").exists or d(description="Add content").exists:
            break
        if d(description="Go back").exists:
            d(description="Go back").click()
            time.sleep(1.5)
        elif d(description="Close").exists:
            d(description="Close").click()
            time.sleep(1.5)
        else:
            d.press("back")
            time.sleep(1.5)

    # 1. Tap Export button
    if not tap_if_exists(d, desc="Export", timeout=5):
        print("   👉 Export selector not found; tapping exact bounds center (1029, 287)...")
        d.click(1029, 287)
    time.sleep(1.8)

    # 2. Tap 'Save to device'
    if not (
        tap_if_exists(d, desc="Save to device", timeout=5)
        or tap_if_exists(d, text="Save to device", timeout=3)
    ):
        notify_user(
            f"Manual 'Save to device' Needed ({label})",
            "Phone-la 'Export' → 'Save to device' thottutu Enter thattunga.",
            beeps=2,
        )
        input("Press Enter once export (1% -> 100%) starts...")

    # 3. Wait for export 1% -> 100% completion
    print(f"⏳ Waiting for phone export to finish (up to {EXPORT_TIMEOUT // 60} mins)...")
    start_time = time.time()
    exported = False

    while time.time() - start_time < EXPORT_TIMEOUT:
        if (
            d(description="Upload to YouTube").exists
            or d(descriptionContains="Your video has been exported").exists
            or d(description="Share").exists
        ):
            exported = True
            print("✅ Phone Export completed (100%)!")
            break
        time.sleep(3)

    if not exported:
        notify_user(
            f"Export Timeout ({label})",
            "Export mudiya romba neram aagudhu. Phone check pannitu mudinjirundha Enter thattunga.",
            beeps=2,
        )
        input("Press Enter once export is complete...")

    time.sleep(1.5)

    # 4. Tap top-right 'X' (Close)
    print("✖️ Tapping 'Close' (X) button...")
    if not tap_if_exists(d, desc="Close", timeout=5):
        d.click(995, 202)
    time.sleep(2.5)
    return True


def merge_all_exported_videos_and_export(d, video_count):
    """
    Phone-la ella exported video parts-aiyum Reverse Order-la (oldest -> newest) Import panni
    ore video-va Export -> Save to device pannum.
    """
    if video_count <= 0:
        print("⚠️ No exported videos recorded to merge.")
        return

    print(f"\n🎬 Starting Final Phone Auto-Merge for {video_count} exported videos (Reverse Order)...")
    go_to_home_screen(d)
    time.sleep(1.5)

    # 1. Tap bottom '+' ('Create project')
    if not tap_if_exists(d, desc="Create project", timeout=5):
        notify_user(
            "Manual '+' Tap Needed",
            "Keezha ulla '+' ('Create project') icon-a thottutu Enter thattunga.",
            beeps=2,
        )
        input("Press Enter once gallery opens...")
    time.sleep(2.0)

    # 2. Tap 'Videos' filter tab
    print("🎥 Tapping 'Videos' tab...")
    if not tap_if_exists(d, desc="Videos", timeout=5):
        notify_user(
            "Manual 'Videos' Tab Needed",
            "Gallery-la 'Videos' tab-a thottutu Enter thattunga.",
            beeps=1,
        )
        input("Press Enter once 'Videos' tab is active...")
    time.sleep(1.8)

    # 3. Select videos in REVERSE order (from video_count-1 down to 0)
    # Blank clip has description="Blank clip", so description="Video" skips Blank clip automatically.
    print(f"📌 Selecting {video_count} videos in reverse order (from #{video_count} up to #1)...")
    if video_count <= 11:
        for idx in range(video_count - 1, -1, -1):
            vid_el = d(description="Video", instance=idx)
            if vid_el.wait(timeout=3):
                print(f"   👉 Selecting video slot #{idx + 1}...")
                vid_el.click()
                time.sleep(0.7)
            else:
                print(f"   ⚠️ Could not find Video instance {idx}. Skipping.")
    else:
        # For >11 exported parts (100-200 scene multi-day runs):
        # Scroll down enough to reveal lower rows, or prompt user if too many rows to guarantee exact order
        print(f"ℹ️ {video_count} parts detected (>11). Scrolling to select in reverse order...")
        w, h = d.window_size()
        extra_rows = ((video_count - 11) // 3) + 1
        for _ in range(extra_rows):
            d.swipe(int(w * 0.50), int(h * 0.72), int(w * 0.50), int(h * 0.35), duration=0.4)
            time.sleep(0.8)

        remaining = video_count
        scroll_ups = 0
        while remaining > 0 and scroll_ups <= extra_rows + 2:
            visible_count = d(description="Video").count
            if visible_count == 0:
                d.swipe(int(w * 0.50), int(h * 0.35), int(w * 0.50), int(h * 0.75), duration=0.4)
                time.sleep(0.9)
                scroll_ups += 1
                continue
            pick_idx = min(remaining, visible_count) - 1
            vid_el = d(description="Video", instance=pick_idx)
            if vid_el.exists:
                vid_el.click()
                remaining -= 1
                time.sleep(0.6)
            else:
                d.swipe(int(w * 0.50), int(h * 0.35), int(w * 0.50), int(h * 0.75), duration=0.4)
                time.sleep(0.9)
                scroll_ups += 1

    # 4. Tap 'Import (N)' button
    print("📥 Tapping 'Import' button...")
    if not (
        tap_if_exists(d, desc_contains="Import (", timeout=5)
        or tap_if_exists(d, desc_contains="Import", timeout=3)
        or tap_if_exists(d, text_contains="Import", timeout=3)
    ):
        notify_user(
            "Manual 'Import' Tap Needed",
            f"Keezha irukkura 'Import ({video_count})' button-a thottutu Enter thattunga.",
            beeps=2,
        )
        input("Press Enter once importing starts...")

    # 5. Wait for importing to complete (5 to 10 mins)
    print(f"⏳ Waiting for Importing to finish (up to {IMPORT_TIMEOUT // 60} mins)...")
    start_time = time.time()
    imported = False

    while time.time() - start_time < IMPORT_TIMEOUT:
        if d(description="Export").exists or d(description="Add content").exists:
            imported = True
            print("✅ Import completed! Timeline is ready.")
            break
        time.sleep(4)

    if not imported:
        notify_user(
            "Import Timeout",
            "Importing mudiya neram aagudhu. Timeline ('Export' button) vandha odane Enter thattunga.",
            beeps=2,
        )
        input("Press Enter once Timeline is ready...")

    # 6. Final Export -> Save to device (Phone-only)
    export_current_project(d, label="FINAL MERGED VIDEO")


def go_to_home_screen(d):
    """Endha screen-la irundhaalum 'Account menu' theriyura Home / Projects screen-ku varum"""
    for _ in range(6):
        if d(description="Account menu").exists:
            return True
        if d(description="Home").exists:
            d(description="Home").click()
            time.sleep(1.5)
            continue
        if d(description="Go home").exists:
            d(description="Go home").click()
            time.sleep(1.5)
            continue
        if d(description="Close").exists:
            d(description="Close").click()
            time.sleep(1.2)
            continue
        if d(description="Go back").exists:
            d(description="Go back").click()
            time.sleep(1.2)
            continue
        if d(text="Back").exists or d(description="Back").exists:
            tap_if_exists(d, text="Back", timeout=2) or tap_if_exists(d, desc="Back", timeout=2)
            time.sleep(1.2)
            continue
        d.press("back")
        time.sleep(1.2)
    return d(description="Account menu").exists


# ==========================================
# v7 NEW: MULTI-DAY AUTO-RESUME ACCOUNT SWITCHER
# ==========================================
def switch_google_account(d, state):
    """
    Limit Reached vandha (Export mudinja piragu) auto-va adutha Google ID-ku maathum.
    Ellaa 15 accounts-um mudinjiduchuna:
      - Enter / 'stop' kodutha current_account_index = 0 aagi save aagum -> Nalaiku Account 1-la irundhu auto-resume!
      - Pudhu Gmail ID type panna ippo-ve continue pannum.
    """
    state["current_account_index"] += 1
    if state["current_account_index"] >= len(GOOGLE_ACCOUNTS):
        notify_user(
            "All 15 Accounts Exhausted for Today! (Multi-Day Auto-Resume)",
            "Ellaa Google Accounts-um daily limit mudinjiduchu.\n"
            "• Press ENTER (alladhu 'stop') -> Safe-a stop aagi, nalaiku Account 1-la irundhu auto-resume aagum.\n"
            "• Illa vera pudhu Gmail ID type panni Enter kodutha ippo-ve continue aagum.",
            beeps=4,
        )
        choice = input("Press ENTER to pause for tomorrow (or type a new Gmail ID): ").strip()
        if not choice or choice.lower() in ("stop", "exit", "pause", "q"):
            state["current_account_index"] = 0
            state["day_sessions"] = state.get("day_sessions", 1) + 1
            save_progress(state)
            return "STOP_FOR_DAY"
        else:
            GOOGLE_ACCOUNTS.append(choice)

    next_account = GOOGLE_ACCOUNTS[state["current_account_index"]]
    print(f"🔄 Auto-switching Google Account to: {next_account}")

    if not go_to_home_screen(d):
        notify_user(
            "Manual Account Switch",
            f"Home screen varala. '{next_account}' account-ku maathitu Enter thattunga.",
            beeps=2,
        )
        input("Press Enter once switched...")
        return next_account

    if tap_if_exists(d, desc="Account menu", timeout=5):
        time.sleep(1.5)
    else:
        input(f"'Account menu' thottu '{next_account}' maathitu Enter thattunga...")
        return next_account

    profile_row = d(className="android.widget.ImageView", descriptionContains="@")
    if profile_row.wait(timeout=5):
        profile_row.click()
        time.sleep(1.5)
    else:
        w, h = d.window_size()
        d.click(int(w * 0.85), int(h * 0.10))
        time.sleep(1.5)

    w, h = d.window_size()
    found = False
    for _ in range(6):
        acc_el = d(text=next_account)
        if acc_el.exists:
            left, top, right, bottom = acc_el.bounds()
            click_x = (left + right) // 2
            click_y = min(bottom + 55, h - 180)
            print(f"✅ Found '{next_account}'! Tapping account row...")
            d.click(click_x, click_y)
            time.sleep(3.5)
            found = True
            break
        else:
            d.swipe(int(w * 0.50), int(h * 0.78), int(w * 0.50), int(h * 0.30), duration=0.35)
            time.sleep(1.0)

    if not found:
        notify_user(
            "Manual Account Switch Needed",
            f"Accounts list-la '{next_account}' kidaikala. Phone-la adha select pannitu Enter thattunga.",
            beeps=2,
        )
        input("Press Enter once switched to the new account...")

    return next_account


def proceed_to_next_scene_on_timeline(d):
    """Use video -> Timeline right scroll -> '+' icon -> Generate video"""
    print("✅ Video generated! Clicking 'Use video'...")
    if not (
        tap_if_exists(d, desc="Use video", timeout=10)
        or tap_if_exists(d, text="Use video", timeout=4)
    ):
        input("Phone-la 'Use video' thottutu Enter thattunga...")

    time.sleep(3.5)

    w, h = d.window_size()
    timeline_y = int(h * 0.72)
    for _ in range(3):
        d.swipe(int(w * 0.85), timeline_y, int(w * 0.15), timeline_y, duration=0.25)
        time.sleep(0.4)

    if not tap_if_exists(d, desc="Add content", timeout=5):
        notify_user(
            "Timeline '+' Tap Needed",
            "Timeline-la '+' ('Add content') icon click aagala. '+' → 'Generate video' thottutu Enter kodunga.",
            beeps=1,
        )
        input("Press Enter when back on Video generation screen...")
        return

    time.sleep(1.5)
    if not (
        tap_if_exists(d, desc="Generate video", timeout=5)
        or tap_if_exists(d, text="Generate video", timeout=3)
    ):
        input("Tap 'Generate video' manually on phone, then press Enter...")


# ==========================================
# MAIN AUTOMATION LOOP
# ==========================================
def main():
    print(f"🔌 Connecting to device: {DEVICE_IP} ...")
    d = u2.connect(DEVICE_IP)
    print(f"📱 Connected: {d.info.get('productName', 'Android Device')}")

    # 1. Discover & sync up to 6 active character images to Gallery Rows 1 & 2
    active_chars = get_active_characters()
    sync_character_images_to_top(active_chars)

    # 2. Auto-discover & load all HTML scene files (60, 100, 200+ scenes)
    html_files = discover_html_files()
    scenes = parse_html_scenes(html_files)
    if not scenes:
        print("❌ No scenes found. Check SCENES_DIR or HTML file paths.")
        return

    state = load_progress()
    if state["current_account_index"] >= len(GOOGLE_ACCOUNTS):
        state["current_account_index"] = 0
        save_progress(state)

    current_acc = GOOGLE_ACCOUNTS[state["current_account_index"]]
    done_count = len(state["completed_scenes"])
    print(f"\n📊 Resume Status: {done_count}/{len(scenes)} scenes done | Exported parts: {state['exported_count']} | Starting Account: {current_acc}")

    print("\n📌 Phone-la YouTube Create Home screen-la (alladhu Video generation screen-la) vachutu Enter thattunga.")
    input("Ready? Press Enter to start v7 automation...")

    for scene in scenes:
        s_num = scene["scene_num"]
        if s_num in state["completed_scenes"]:
            print(f"⏭️ Scene {s_num} already completed. Skipping.")
            continue

        log_account_usage(state, current_acc, s_num)
        current_prompt = scene["prompt"]
        violation_stage = 0

        print(f"\n🎬 --- Processing Scene {s_num} / {len(scenes)} ({scene['character']} | {current_acc}) ---")

        while True:
            ensure_on_video_generation_screen(d)
            set_landscape_mode(d)
            select_character_reference(d, scene["character"], current_prompt, active_chars)
            enter_prompt_and_generate(d, current_prompt)
            result = wait_for_generation_result(d)

            if result == "SUCCESS":
                state["completed_scenes"].append(s_num)
                save_progress(state)

                if s_num < len(scenes):
                    proceed_to_next_scene_on_timeline(d)
                else:
                    tap_if_exists(d, desc="Use video", timeout=10)
                    time.sleep(3.5)
                break

            elif result == "TRY_AGAIN":
                print("🔁 Temporary error ('Something went wrong'). Tapping 'Try again'...")
                tap_if_exists(d, desc="Try again", timeout=5) or tap_if_exists(d, text="Try again", timeout=3)
                result_retry = wait_for_generation_result(d)
                if result_retry == "SUCCESS":
                    state["completed_scenes"].append(s_num)
                    save_progress(state)
                    if s_num < len(scenes):
                        proceed_to_next_scene_on_timeline(d)
                    else:
                        tap_if_exists(d, desc="Use video", timeout=10)
                        time.sleep(3.5)
                    break
                else:
                    tap_if_exists(d, desc="Go back", timeout=4) or tap_if_exists(d, text="Back", timeout=3)
                    time.sleep(1)

            elif result == "LIMIT_REACHED":
                print("⛔ Generation limit reached! Exporting current project on phone before switching account...")
                export_current_project(d, label=f"Account {current_acc}")
                state["exported_count"] = state.get("exported_count", 0) + 1
                save_progress(state)

                # Exported video gallery top-ku vandhirukkum -> character images-a thirumba top-ku lock pannum
                sync_character_images_to_top(active_chars)

                new_acc = switch_google_account(d, state)
                if new_acc == "STOP_FOR_DAY":
                    print("\n🌙 Saved progress for tomorrow! Next run will auto-resume from Account 1 at Scene", s_num)
                    write_final_report(state)
                    return

                current_acc = new_acc
                log_account_usage(state, current_acc, s_num)

            elif result == "VIOLATION":
                print("⚠️ Prompt violation detected! Tapping 'Back'...")
                tap_if_exists(d, desc="Go back", timeout=5) or tap_if_exists(d, text="Back", timeout=3)
                time.sleep(1.5)

                if violation_stage == 0:
                    violation_stage = 1
                    cleaned = strip_leading_number(current_prompt)
                    if cleaned != current_prompt:
                        print("🧹 Step A: Removed leading scene number. Retrying...")
                        current_prompt = cleaned
                        continue

                if violation_stage <= 1:
                    violation_stage = 2
                    print("🤖 Step B: Rewriting prompt via Gemini API (keeping same meaning)...")
                    rewritten = rewrite_prompt_with_gemini(scene["prompt"])
                    if rewritten:
                        current_prompt = rewritten
                        continue

                violation_stage = 3
                notify_user(
                    f"Manual Prompt Rewrite Needed (Scene {s_num})",
                    f"Original Prompt:\n{scene['prompt']}",
                    beeps=3,
                )
                manual_prompt = input("Pudhu prompt-a inga paste panni Enter kodunga: ").strip()
                if manual_prompt:
                    current_prompt = manual_prompt

            elif result == "TIMEOUT":
                notify_user(
                    f"Timeout on Scene {s_num}",
                    f"{GEN_TIMEOUT // 60} nimisham aagiyum result varala. Phone check pannitu Enter kodunga.",
                    beeps=2,
                )
                input("Press Enter to retry this scene...")

    # Kadaisi account-la ulla project-a Phone-la Export seithal
    print("\n📦 Exporting final account project on phone...")
    export_current_project(d, label=f"Final Account {current_acc}")
    state["exported_count"] = state.get("exported_count", 0) + 1
    save_progress(state)

    # Ellaa Exported videos-aiyum Phone-laye Reverse order-la Import -> Merge -> Final Export seithal
    merge_all_exported_videos_and_export(d, state["exported_count"])

    notify_user(
        "🎉 ALL SCENES COMPLETED & MERGED ON PHONE!",
        "Ellaa scenes-um generate aagi, phone-laye Export & Final Merge aagiduchu!",
        beeps=5,
    )
    write_final_report(state)


if __name__ == "__main__":
    main()
