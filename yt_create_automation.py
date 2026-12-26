import os
import re
import json
import time
import subprocess
from datetime import datetime
import uiautomator2 as u2
from google import genai
from dotenv import load_dotenv

try:
    import winsound
except ImportError:
    winsound = None

# Load environment variables from .env
load_dotenv()

# ==========================================
# LOAD CONFIGURATION FROM config.json
# ==========================================
CONFIG_FILE = "config.json"

if not os.path.exists(CONFIG_FILE):
    raise FileNotFoundError(
        f"❌ '{CONFIG_FILE}' not found! Copy 'config.example.json' to 'config.json' and fill in your details."
    )

with open(CONFIG_FILE, "r", encoding="utf-8") as cfg_file:
    CONFIG = json.load(cfg_file)

DEVICE_IP = CONFIG["device_ip"]
HTML_FILES = CONFIG["html_files"]
FEMALE_IMAGE_PATH = CONFIG.get("female_image_path", "")
MALE_IMAGE_PATH = CONFIG.get("male_image_path", "")
PHONE_GALLERY_DIR = CONFIG.get("phone_gallery_dir", "/sdcard/DCIM/Camera")
GOOGLE_ACCOUNTS = CONFIG["google_accounts"]

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
YT_CREATE_PACKAGE = "com.google.android.apps.youtube.producer"
PROGRESS_FILE = "automation_progress.json"
REPORT_FILE = "account_usage_report.txt"

# Timeouts (seconds)
GEN_TIMEOUT = CONFIG.get("gen_timeout", 300)
EXPORT_TIMEOUT = CONFIG.get("export_timeout", 600)
IMPORT_TIMEOUT = CONFIG.get("import_timeout", 600)


# ==========================================
# HELPER FUNCTIONS
# ==========================================
def notify_user(title, message, beeps=3):
    """Plays an audible alert (Windows) and prints a formatted terminal banner."""
    print(f"\n{'='*50}\n🔔 {title}\n{message}\n{'='*50}\n")
    if winsound:
        for _ in range(beeps):
            winsound.Beep(1000, 350)
            time.sleep(0.15)
    else:
        print("\a" * beeps, end="", flush=True)


def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "exported_count" not in data:
                data["exported_count"] = 0
            return data
    return {
        "completed_scenes": [],
        "current_account_index": 0,
        "account_log": [],
        "exported_count": 0,
    }


def save_progress(state):
    with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def log_account_usage(state, account_name, scene_num):
    """Logs chronological Google account usage whenever the active account changes."""
    entry = {
        "order": len(state["account_log"]) + 1,
        "account": account_name,
        "started_at_scene": scene_num,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    if not state["account_log"] or state["account_log"][-1]["account"] != account_name:
        state["account_log"].append(entry)
        save_progress(state)


def write_final_report(state):
    """Generates a chronological account & export summary report."""
    lines = [
        "=== YouTube Create Automation v6: Chronological Account Report ===",
        f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Total Scenes Completed: {len(state['completed_scenes'])}",
        f"Total Exported Video Parts: {state.get('exported_count', 0)}",
        "",
        "Accounts Used (In Exact Order):",
    ]
    for item in state["account_log"]:
        lines.append(
            f"{item['order']}. {item['account']} "
            f"(Started at Scene {item['started_at_scene']} | {item['timestamp']})"
        )
    report_text = "\n".join(lines)
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write(report_text)
    print("\n" + report_text + "\n")
    print(f"📄 Report saved to: {os.path.abspath(REPORT_FILE)}")


def sync_character_images_to_top():
    """
    ADB Auto-Top Character Sync:
    Pushes male.jpg first, waits 2s, then pushes female.jpg with touch + media scan.
    Locks Gallery Slot 1 = Female, Slot 2 = Male.
    """
    if not (FEMALE_IMAGE_PATH and MALE_IMAGE_PATH and os.path.exists(FEMALE_IMAGE_PATH) and os.path.exists(MALE_IMAGE_PATH)):
        print("ℹ️ Character sync skipped (female/male reference image paths not found).")
        return

    print("🖼️ Syncing character images to top of phone gallery (1st=Female, 2nd=Male)...")
    try:
        remote_male = f"{PHONE_GALLERY_DIR}/char_male_ref.jpg"
        remote_female = f"{PHONE_GALLERY_DIR}/char_female_ref.jpg"

        subprocess.run(["adb", "-s", DEVICE_IP, "push", MALE_IMAGE_PATH, remote_male], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["adb", "-s", DEVICE_IP, "shell", "touch", remote_male], check=False)
        subprocess.run(
            ["adb", "-s", DEVICE_IP, "shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{remote_male}"],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

        time.sleep(2.0)

        subprocess.run(["adb", "-s", DEVICE_IP, "push", FEMALE_IMAGE_PATH, remote_female], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["adb", "-s", DEVICE_IP, "shell", "touch", remote_female], check=False)
        subprocess.run(
            ["adb", "-s", DEVICE_IP, "shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{remote_female}"],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

        time.sleep(1.5)
        print("✅ Character images locked at Gallery positions 1 (Female) & 2 (Male).")
    except Exception as e:
        print(f"⚠️ Character image sync failed (continuing anyway): {e}")


def parse_html_scenes(file_paths):
    """Extracts `const scenes = [...];` JSON arrays from local HTML prompt dashboards."""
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
            print(f"⚠️ 'const scenes = [...];' not found in: {path}")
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
                    "scene_num": item.get("id", scene_counter),
                    "character": char_label,
                    "prompt": prompt_text,
                })
                scene_counter += 1

    print(f"✅ Total scenes loaded: {len(scenes)}")
    return scenes


def strip_leading_number(prompt_text):
    """Stage-1 violation recovery: strips leading numbers like 'Scene 1:', '01.', '1.'"""
    cleaned = re.sub(r"^\s*(?:scene\s*)?\d+\s*[:.\-\)]*\s*", "", prompt_text, flags=re.IGNORECASE)
    return cleaned.strip()


def rewrite_prompt_with_gemini(original_prompt):
    """Stage-2 violation recovery: rewrites flagged prompts using Gemini 2.5 Flash."""
    if not GEMINI_API_KEY:
        print("⚠️ GEMINI_API_KEY not set in .env.")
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
# UI AUTOMATION ACTIONS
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
            "'Generate video' button not found. Tap 'Generate video' on phone and press Enter.",
            beeps=1,
        )
        input("Press Enter once on 'Video generation' screen...")


def select_character_reference(d, character_str, prompt_text):
    """Selects Female (Slot 1) and/or Male (Slot 2) from Gallery Row 1 (1080x2400)."""
    source_text = (character_str + " " + prompt_text).lower()
    need_female = any(k in source_text for k in ["wife", "female", "woman", "grandmother", "paatti", "girl"])
    need_male = any(k in source_text for k in ["husband", "male", "man", "farmer", "grandfather", "thatha", "boy"])

    if not need_female and not need_male:
        return

    if d(description="Remove reference image").exists:
        print("ℹ️ Reference image already attached.")
        return

    print(f"👤 Character detected ({character_str}): Female={need_female}, Male={need_male}")
    if not tap_if_exists(d, desc="Add media", timeout=5):
        tap_if_exists(d, desc_contains="Add media", timeout=3)
    time.sleep(1.5)

    if need_female:
        print("   👉 Selecting 1st image (Female)...")
        d.click(194, 519)
        time.sleep(0.6)

    if need_male:
        print("   👉 Selecting 2nd image (Male)...")
        d.click(540, 519)
        time.sleep(0.6)

    if not (
        tap_if_exists(d, desc="Done", timeout=5)
        or tap_if_exists(d, text="Done", timeout=3)
        or tap_if_exists(d, desc_contains="Done", timeout=2)
    ):
        input("Select character(s), tap 'Done', and press Enter...")
    time.sleep(1.0)


def set_landscape_mode(d):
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
    prompt_text = prompt_text[:850].strip()
    print(f"📝 Prompt ({len(prompt_text)} chars): {prompt_text[:80]}...")

    edit_box = d(className="android.widget.EditText")
    if not edit_box.wait(timeout=8):
        raise RuntimeError("Prompt input box (EditText) not found!")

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
        print("🚀 Tapping 'Generate'...")
        gen_btn.click()
    else:
        raise RuntimeError("'Generate' button did not appear after entering prompt!")


def wait_for_generation_result(d):
    print(f"⏳ Waiting for video generation (up to {GEN_TIMEOUT // 60} mins)...")
    start_time = time.time()

    while time.time() - start_time < GEN_TIMEOUT:
        if d(description="Use video").exists or d(text="Use video").exists:
            return "SUCCESS"

        if d(descriptionContains="Generating video").exists:
            time.sleep(3)
            continue

        if (
            d(textContains="reached your generation limit").exists
            or d(descriptionContains="reached your generation limit").exists
        ):
            return "LIMIT_REACHED"

        if (
            d(textContains="Can't create videos like that").exists
            or d(descriptionContains="Can't create videos like that").exists
            or d(textContains="Try something else").exists
            or d(descriptionContains="Try something else").exists
            or d(textContains="violation").exists
        ):
            return "VIOLATION"

        if (
            d(textContains="Something went wrong").exists
            or d(descriptionContains="Something went wrong").exists
            or (d(description="Try again").exists and not d(description="Use video").exists)
        ):
            return "TRY_AGAIN"

        time.sleep(3)

    return "TIMEOUT"


# ==========================================
# AUTO EXPORT & REVERSE-ORDER MERGE
# ==========================================
def export_current_project(d, label="Project"):
    print(f"\n📦 Starting Auto-Export ({label})...")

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

    if not tap_if_exists(d, desc="Export", timeout=5):
        print("   👉 Export selector not found; tapping fallback center (1029, 287)...")
        d.click(1029, 287)
    time.sleep(1.8)

    if not (
        tap_if_exists(d, desc="Save to device", timeout=5)
        or tap_if_exists(d, text="Save to device", timeout=3)
    ):
        notify_user(
            f"Manual 'Save to device' Needed ({label})",
            "Tap 'Export' -> 'Save to device' on phone and press Enter.",
            beeps=2,
        )
        input("Press Enter once export starts...")

    print(f"⏳ Waiting for export to finish (up to {EXPORT_TIMEOUT // 60} mins)...")
    start_time = time.time()
    exported = False

    while time.time() - start_time < EXPORT_TIMEOUT:
        if (
            d(description="Upload to YouTube").exists
            or d(descriptionContains="Your video has been exported").exists
            or d(description="Share").exists
        ):
            exported = True
            print("✅ Export completed (100%)!")
            break
        time.sleep(3)

    if not exported:
        notify_user(
            f"Export Timeout ({label})",
            "Export is taking longer than expected. Verify on phone and press Enter.",
            beeps=2,
        )
        input("Press Enter once export is complete...")

    time.sleep(1.5)

    print("✖️ Tapping 'Close' (X) button...")
    if not tap_if_exists(d, desc="Close", timeout=5):
        d.click(995, 202)
    time.sleep(2.5)
    return True


def merge_all_exported_videos_and_export(d, video_count):
    if video_count <= 0:
        print("⚠️ No exported videos recorded to merge.")
        return

    print(f"\n🎬 Starting Final Auto-Merge for {video_count} exported videos (Reverse Order)...")
    go_to_home_screen(d)
    time.sleep(1.5)

    if not tap_if_exists(d, desc="Create project", timeout=5):
        notify_user("Manual '+' Tap Needed", "Tap '+' ('Create project') on phone and press Enter.", beeps=2)
        input("Press Enter once gallery opens...")
    time.sleep(2.0)

    print("🎥 Tapping 'Videos' tab...")
    if not tap_if_exists(d, desc="Videos", timeout=5):
        notify_user("Manual 'Videos' Tab Needed", "Tap 'Videos' tab in gallery and press Enter.", beeps=1)
        input("Press Enter once 'Videos' tab is active...")
    time.sleep(1.8)

    print(f"📌 Selecting {video_count} videos in reverse order (from #{video_count} up to #1)...")
    for idx in range(video_count - 1, -1, -1):
        vid_el = d(description="Video", instance=idx)
        if vid_el.wait(timeout=3):
            print(f"   👉 Selecting video slot #{idx + 1}...")
            vid_el.click()
            time.sleep(0.7)
        else:
            w, h = d.window_size()
            d.swipe(int(w * 0.50), int(h * 0.75), int(w * 0.50), int(h * 0.35), duration=0.4)
            time.sleep(1.0)
            if vid_el.wait(timeout=3):
                vid_el.click()
                time.sleep(0.7)
            else:
                print(f"   ⚠️ Could not find Video instance {idx}. Skipping.")

    print("📥 Tapping 'Import' button...")
    if not (
        tap_if_exists(d, desc_contains="Import (", timeout=5)
        or tap_if_exists(d, desc_contains="Import", timeout=3)
        or tap_if_exists(d, text_contains="Import", timeout=3)
    ):
        notify_user("Manual 'Import' Tap Needed", f"Tap 'Import ({video_count})' on phone and press Enter.", beeps=2)
        input("Press Enter once importing starts...")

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
        notify_user("Import Timeout", "Importing is taking longer. Wait for Timeline and press Enter.", beeps=2)
        input("Press Enter once Timeline is ready...")

    export_current_project(d, label="FINAL MERGED VIDEO")


def go_to_home_screen(d):
    for _ in range(6):
        if d(description="Account menu").exists:
            return True
        for desc in ("Home", "Go home", "Close", "Go back"):
            if d(description=desc).exists:
                d(description=desc).click()
                time.sleep(1.3)
                break
        else:
            if d(text="Back").exists or d(description="Back").exists:
                tap_if_exists(d, text="Back", timeout=2) or tap_if_exists(d, desc="Back", timeout=2)
                time.sleep(1.2)
            else:
                d.press("back")
                time.sleep(1.2)
    return d(description="Account menu").exists


def switch_google_account(d, state):
    state["current_account_index"] += 1
    if state["current_account_index"] >= len(GOOGLE_ACCOUNTS):
        notify_user(
            "All Accounts Exhausted!",
            "All configured Google accounts reached their limit. Switch manually and enter the new account name.",
            beeps=4,
        )
        new_acc = input("Enter new account email/name (or leave blank to stop): ").strip()
        if new_acc:
            GOOGLE_ACCOUNTS.append(new_acc)
        else:
            return None

    next_account = GOOGLE_ACCOUNTS[state["current_account_index"]]
    print(f"🔄 Auto-switching Google Account to: {next_account}")

    if not go_to_home_screen(d):
        notify_user("Manual Account Switch", f"Switch to '{next_account}' manually and press Enter.", beeps=2)
        input("Press Enter once switched...")
        return next_account

    if tap_if_exists(d, desc="Account menu", timeout=5):
        time.sleep(1.5)
    else:
        input(f"Open 'Account menu', switch to '{next_account}', and press Enter...")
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
        notify_user("Manual Account Switch Needed", f"Select '{next_account}' on phone and press Enter.", beeps=2)
        input("Press Enter once switched...")

    return next_account


def proceed_to_next_scene_on_timeline(d):
    print("✅ Video generated! Clicking 'Use video'...")
    if not (
        tap_if_exists(d, desc="Use video", timeout=10)
        or tap_if_exists(d, text="Use video", timeout=4)
    ):
        input("Tap 'Use video' on phone and press Enter...")

    time.sleep(3.5)

    w, h = d.window_size()
    timeline_y = int(h * 0.72)
    for _ in range(3):
        d.swipe(int(w * 0.85), timeline_y, int(w * 0.15), timeline_y, duration=0.25)
        time.sleep(0.4)

    if not tap_if_exists(d, desc="Add content", timeout=5):
        notify_user("Timeline '+' Tap Needed", "Tap '+' ('Add content') -> 'Generate video' and press Enter.", beeps=1)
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

    sync_character_images_to_top()

    scenes = parse_html_scenes(HTML_FILES)
    if not scenes:
        print("❌ No scenes found. Check 'html_files' in config.json.")
        return

    state = load_progress()
    current_acc = GOOGLE_ACCOUNTS[state["current_account_index"]]

    print("\n📌 Open YouTube Create (Home or Video Generation screen) on your phone.")
    input("Ready? Press Enter to start automation...")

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
            select_character_reference(d, scene["character"], current_prompt)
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
                print("🔁 Temporary error. Tapping 'Try again'...")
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
                print("⛔ Generation limit reached! Exporting current project before switching account...")
                export_current_project(d, label=f"Account {current_acc}")
                state["exported_count"] = state.get("exported_count", 0) + 1
                save_progress(state)

                sync_character_images_to_top()

                new_acc = switch_google_account(d, state)
                if not new_acc:
                    print("🛑 Automation paused by user.")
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
                        print("🧹 Stage 1: Removed leading scene number. Retrying...")
                        current_prompt = cleaned
                        continue

                if violation_stage <= 1:
                    violation_stage = 2
                    print("🤖 Stage 2: Rewriting prompt via Gemini API...")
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
                manual_prompt = input("Paste rewritten prompt and press Enter: ").strip()
                if manual_prompt:
                    current_prompt = manual_prompt

            elif result == "TIMEOUT":
                notify_user(
                    f"Timeout on Scene {s_num}",
                    f"No result after {GEN_TIMEOUT // 60} mins. Inspect phone and press Enter to retry.",
                    beeps=2,
                )
                input("Press Enter to retry this scene...")

    print("\n📦 Exporting final account project...")
    export_current_project(d, label=f"Final Account {current_acc}")
    state["exported_count"] = state.get("exported_count", 0) + 1
    save_progress(state)

    merge_all_exported_videos_and_export(d, state["exported_count"])

    notify_user(
        "🎉 ALL SCENES COMPLETED & MERGED!",
        "All scenes generated, exported per account, and merged into one final video!",
        beeps=5,
    )
    write_final_report(state)


if __name__ == "__main__":
    main()
