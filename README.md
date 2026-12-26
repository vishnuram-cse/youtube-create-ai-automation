<div align="center">

<!-- Replace with your custom banner image in assets/banner.png -->
<img src="assets/banner.png" alt="YouTube Create AI Video Automation Banner" width="100%" />

# 🎬 YouTube Create AI Video Automation (v6)

**An unattended, crash-resumable Android UI automation pipeline that turns HTML scene scripts into full-length, merged AI videos using YouTube Create, Wi-Fi ADB, and Gemini 2.5 Flash.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Android ADB](https://img.shields.io/badge/Android-Wi--Fi%20ADB-3DDC84?style=for-the-badge&logo=android&logoColor=white)](https://developer.android.com/tools/adb)
[![uiautomator2](https://img.shields.io/badge/UI%20Automation-uiautomator2-orange?style=for-the-badge)](https://github.com/openatx/uiautomator2)
[![Gemini API](https://img.shields.io/badge/AI%20Rewriter-Gemini%202.5%20Flash-8E75B2?style=for-the-badge&logo=google-gemini&logoColor=white)](https://aistudio.google.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

[Features](#-key-features) • [Architecture](#-system-architecture) • [Quick Start](#-quick-start) • [Configuration](#%EF%B8%8F-configuration) • [Troubleshooting](#-troubleshooting) • [Roadmap](#-roadmap-v7)

</div>

---

<!--## 🎥 Demo

<!-- Record a 15-20s screen recording of the phone + terminal running side-by-side and convert to GIF -->
<div align="center">
  <img src="assets/demo.gif" alt="Live Automation Demo" width="85%" />
  <p><i>Unattended 60-scene AI video generation, auto-export, account rotation, and final merge over Wi-Fi ADB.</i></p>
</div>-->

---

## 🚀 Key Features

- **🔓 Zero-Touch End-to-End Pipeline:** Parses 60+ consecutive scene prompts from offline HTML dashboards and drives the **YouTube Create** Android app completely unattended over Wi-Fi ADB.
- **🖼️ ADB Auto-Top Character Sync:** Automatically pushes and timestamps character reference sheets (`female.jpg`, `male.jpg`) to `/sdcard/DCIM/Camera` with media scanner broadcasts—locking them permanently at Gallery Slots 1 & 2 even after new videos are exported.
- **🤖 3-Stage Content Filter Recovery:**
  1. **Stage 1:** Automatically strips leading scene numbers (e.g., `Scene 1:`, `01.`) and retries.
  2. **Stage 2:** Rewrites flagged prompts using **Gemini 2.5 Flash** into policy-safe wording without altering characters, setting, or plot.
  3. **Stage 3:** Audio alert + manual paste fallback if automated rewrites fail.
- **📦 Auto-Export & Multi-Account Rotation:** When a Google account hits its daily generation limit, the script automatically exports the current timeline (`Export → Save to device → Wait 1–100% → Close`), re-syncs character references, switches to the next Google account, and resumes on the exact same scene.
- **🎞️ Reverse-Order Final Video Merger:** After all scenes complete, navigates to `Create project (+) → Videos`, skips `Blank clip`, selects all exported parts in reverse gallery order (Account 1 → Last Account) with zero index-shift, imports them, and exports **one single merged movie**.
- **💾 Crash-Resumable State Machine:** Saves progress (`completed_scenes`, `current_account_index`, `exported_count`, `account_log`) after every scene to `automation_progress.json` and generates a chronological `account_usage_report.txt`.

---

## 🏗️ System Architecture

```text
[Local Assets & HTML Scripts]         [Python Automation Engine]             [Android Device (Wi-Fi ADB)]
 scenes_1_to_30.html       ──┐         yt_create_automation.py               YouTube Create App
 scenes_31_to_60.html      ──┼──►      ├─ Regex/JSON Scene Parser     ──►    ├─ Create Project / Generate Video
 female.jpg & male.jpg     ──┘         ├─ ADB Auto-Top Char Sync      ──►    ├─ /sdcard/DCIM/Camera + Media Scan
                                       ├─ uiautomator2 Controller     ◄──►   ├─ 16:9 Mode & Gallery Char Picker
                                       ├─ State Machine (5m Poll)            ├─ Prompt Input & Render Polling
                                       ├─ Gemini 2.5 Flash Rewriter          ├─ Timeline Swipe & '+' Add Content
                                       ├─ Auto-Export Engine (10m)    ◄──►   ├─ Export → Save to Device → Close X
                                       ├─ Multi-Account Rotator       ◄──►   ├─ Projects/Home → Account Switcher
                                       └─ Reverse-Order Final Merger  ◄──►   └─ '+' → Videos → Reverse Select → Merge
                                                  │
                                                  ▼
                                       [Local Persistence & Telemetry]
                                       ├─ automation_progress.json
                                       └─ account_usage_report.txt
```

---

## 📋 Prerequisites

1. **Python 3.10+** installed on Windows, macOS, or Linux.
2. **Android SDK Platform Tools (`adb`)** installed and added to your system `PATH`.
3. **Android Smartphone** (tested on `1080×2400` resolution) with:
   - **YouTube Create** (`com.google.android.apps.youtube.producer`) installed.
   - **Developer Options & USB Debugging** enabled.
   - Connected to the **same Wi-Fi network** as your PC.
4. **Free Gemini API Key** from [Google AI Studio](https://aistudio.google.com/) (for Stage-2 prompt rewriting).

---

## ⚡ Quick Start

### 1. Clone the Repository
```bash
git clone https://github.com/vishnuram-cse/youtube-create-ai-automation.git
cd youtube-create-ai-automation
```

### 2. Create Virtual Environment & Install Dependencies
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

### 3. Connect Your Phone via Wi-Fi ADB
1. Connect your Android phone to your PC using a USB cable.
2. Run:
   ```bash
   adb tcpip 5555
   ```
3. Unplug the USB cable, find your phone's local Wi-Fi IP address (Settings → About Phone → IP Address), and connect:
   ```bash
   adb connect 192.168.1.100:5555
   ```

### 4. Configure Your Environment
Copy the example config files and add your own details:
```bash
cp config.example.json config.json
cp .env.example .env
```
- Edit `.env` and paste your `GEMINI_API_KEY`.
- Edit `config.json` with your phone's `device_ip`, local paths to your HTML scene files & character images, and your Google account list.

### 5. Run the Automation
Open **YouTube Create** on your phone (Home screen or Video Generation screen) and run:
```bash
python yt_create_automation.py
```

---

## ⚙️ Configuration

### HTML Scene File Format
Your HTML files must contain a JavaScript array named `const scenes = [...];` inside a `<script>` tag (see [`examples/scenes_1_to_30.html`](examples/scenes_1_to_30.html)):

```html
<script>
const scenes = [
  {
    "id": 1,
    "characters": "Grandmother, Grandfather",
    "prompt": "Warm 1990s hand-drawn animation style, an elderly couple drinking morning tea on a village veranda..."
  }
];
</script>
```

### Screen Resolution & Coordinate Note
Character gallery selection uses verified row-1 coordinates `(194, 519)` and `(540, 519)` for `1080×2400` screens. If your device has a different resolution, use the **Live UI Inspector** below to verify bounds.

---

## 🔍 Live UI Inspector (Debugging Tool)

To inspect clickable UI nodes, `content-desc`, and `bounds` on any screen of your phone:
```bash
python -c "import uiautomator2 as u2, xml.etree.ElementTree as ET; d=u2.connect('YOUR_DEVICE_IP:5555'); r=ET.fromstring(d.dump_hierarchy()); [print(e.attrib.get('class'), e.attrib.get('text'), e.attrib.get('content-desc'), e.attrib.get('bounds')) for e in r.iter() if e.attrib.get('clickable')=='true' or e.attrib.get('text') or e.attrib.get('content-desc')]"
```

---

## 🛠️ Troubleshooting

| Issue | Solution |
|---|---|
| `adb: device offline` | Run `adb kill-server && adb connect <YOUR_IP>:5555`. |
| Keyboard won't type on phone after stopping script | Run `adb shell ime reset` to restore your default Android keyboard. |
| Starting a brand-new story | Delete `automation_progress.json` so scene & export counters reset to `0`. |
| Exported videos shift character slots | Handled automatically by `sync_character_images_to_top()` after every export. |

---

## 🗺️ Roadmap (v7)

- [ ] **Multi-Character Registry (6+ Characters):** 2-Row Gallery Lock with a strict max-3 reference image guardrail per scene.
- [ ] **100–200+ Scene Auto-Scanner:** Auto-discover `scenes_*.html` files in numeric order without manual config edits.
- [ ] **PC-Side FFmpeg Lossless Merge:** Auto-pull exported MP4 parts via `adb pull` and concatenate losslessly on PC in seconds.
- [ ] **Dynamic Resolution Scaling:** Percentage-based coordinate mapping for all Android aspect ratios.

---

## 📜 Disclaimer

This project is intended for educational and personal workflow automation purposes. Users are responsible for complying with YouTube's Terms of Service and content policies.

---

## ⭐ Support

Built by [@vishnuram-cse](https://github.com/vishnuram-cse). If this project saved you hours of manual tapping, consider giving it a **Star ⭐** on GitHub!
