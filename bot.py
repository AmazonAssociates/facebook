from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple
from playwright.sync_api import sync_playwright
import requests

# ==============================================================================
# Configuration & Credentials
# ==============================================================================
TMDB_API_KEY = os.getenv("TMDB_API_KEY")
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "1392307687299232")
FB_PAGE_ACCESS_TOKEN = os.getenv("FB_PAGE_ACCESS_TOKEN")

BUFFER_API_KEY = os.getenv("BUFFER_API_KEY")
RAW_BUFFER_CHANNEL_IDS = os.getenv("BUFFER_CHANNEL_IDS", "")
_parsed_channels = [
    c.strip().strip('"').strip("'")
    for c in RAW_BUFFER_CHANNEL_IDS.replace("\n", ",").split(",")
    if c.strip()
]
BUFFER_FB_CHANNEL_ID = os.getenv("BUFFER_FB_CHANNEL_ID") or (
    _parsed_channels[0] if _parsed_channels else ""
)

GRAPH_API_VERSION = "v22.0"
BUFFER_GRAPHQL_URL = "https://api.buffer.com"

HISTORY_FILE = "posted_movies.json"
HOUSE_HISTORY_FILE = "posted_houses.json"

# Repo-matched defaults
INDEX_HTML_FILE = os.getenv("INDEX_HTML_FILE", "house-builder-3d.html")
BG_MUSIC_FILE = os.getenv("BG_MUSIC_FILE", "mini_moss-fly-away-196568.mp3")
BG_MUSIC_VOLUME = float(os.getenv("BG_MUSIC_VOLUME", "0.45"))
APP_SOUND_VOLUME = float(os.getenv("APP_SOUND_VOLUME", "1.0"))

VIDEO_OUTPUT_DIR = Path(os.getenv("VIDEO_OUTPUT_DIR", "generated_house_videos"))

DAILY_HOUSE_VIDEO_COUNT = max(10, int(os.getenv("DAILY_HOUSE_VIDEO_COUNT", "10")))
HEADLESS_BROWSER = os.getenv("HEADLESS_BROWSER", "false").lower() == "true"

# Safety guard only if the browser freezes with zero progress change for this many seconds (0 = completely disabled)
STALL_GUARD_SECONDS = int(os.getenv("STALL_GUARD_SECONDS", "0"))

# Timing controls for build rotation, room tour, and final exterior showcase
ENV_SHIFT_INTERVAL_SECONDS = float(
    os.getenv("ENV_SHIFT_INTERVAL_SECONDS", "6.0")
)
ROOM_TOUR_SECONDS_PER_ROOM = float(
    os.getenv("ROOM_TOUR_SECONDS_PER_ROOM", "4.5")
)
EXTERIOR_VIEW_SECONDS_PER_ANGLE = float(
    os.getenv("EXTERIOR_VIEW_SECONDS_PER_ANGLE", "3.0")
)

DIRECT_FB_COUNT = int(os.getenv("DIRECT_FB_COUNT", "0"))
BUFFER_FB_COUNT = int(os.getenv("BUFFER_FB_COUNT", "0"))
TOTAL_NEEDED = DIRECT_FB_COUNT + BUFFER_FB_COUNT

BUFFER_START_DELAY_HOURS = 1
BUFFER_INTERVAL_HOURS = 1

REQUEST_TIMEOUT = 60
VIDEO_UPLOAD_TIMEOUT = 1800
POST_DELAY_SECONDS = int(os.getenv("POST_DELAY_SECONDS", "15"))

# Official App Links & Platforms
FILM_BOX_LINK = "https://drive.google.com/file/d/1eNO6ClWqPI0ePXBOdURvJ8j4WHaPb9TN/view?usp=sharing"
SHELF_SORT_LINK = "https://drive.google.com/file/d/1nM02IkAQLLxzpiWlxg-qqOFhQrFsbIrq/view?usp=sharing"
MEGA_MART_SORT_LINK = "https://drive.google.com/file/d/1kGV2DVJi9TqSXQ6TaficLgYUXZGTUh1i/view?usp=drive_link"
WORLD_SCRIPTURES_LINK = "https://drive.google.com/file/d/1inBpnvbO881w94TNaZvKNwCCuVQseMu_/view?usp=drive_link"
WOODSLIDE_LINK = "https://drive.google.com/file/d/1hAD42WUxKGa-JFKp7xVw95GiL3m5oNDw/view?usp=sharing"
WATCH_EARN_LINK = "https://drive.google.com/file/d/1n1WEie2E5qVi9KOdcI-KBUq44JuS2IIs/view?usp=sharing"

WHATSAPP_LINK = (
    "https://chat.whatsapp.com/L02vNHjowvW83MLbJVqIwC?s=cl&p=a&mlu=4&ilr=4"
)
WHATSAPP_CHANNEL_LINK = (
    "https://whatsapp.com/channel/0029Vb9dDgtBPzjYQWsyKg0u"
)
FB_PAGE_LINK = "https://www.facebook.com/profile.php?id=61595278122419"
FB_GROUP_LINK = "https://www.facebook.com/share/g/19zsQAbGu7/"
INSTAGRAM_LINK = "https://www.instagram.com/filmboxseries?exln=cTF0dnRlZXV0MXhm"
BLOGGER_LINK = "https://filmboxproductions.blogspot.com"
PAYPAL_LINK = (
    "https://www.paypal.com/donate?business=lomalianorman@gmail.com&currency_code=USD"
)

GENRES: Dict[str, int] = {
    "Action": 28,
    "Comedy": 35,
    "Horror": 27,
    "Romance": 10749,
    "Sci-Fi": 878,
    "Adventure": 12,
    "Thriller": 53,
    "Animation": 16,
    "Fantasy": 14,
    "Crime": 80,
}

FALLBACK_TYPES = ["modern", "villa", "bungalow", "cottage", "mansion", "duplex"]
FALLBACK_ROOFS = ["gable", "hip", "flat", "mansard", "pitched"]
FALLBACK_WEATHER = ["clear", "sunny", "partly cloudy", "sunset", "overcast"]
FALLBACK_TOD = ["morning", "noon", "golden hour", "sunset", "dusk", "night"]

COLOR_THEMES = [
    {"name": "Warm Terracotta & Charcoal", "wall": "#E8D5C4", "roof": "#3B3F46"},
    {"name": "Nordic Ivory & Slate Blue", "wall": "#F4F1EA", "roof": "#2C4257"},
    {"name": "Emerald Villa & Sand Gold", "wall": "#EFE6D5", "roof": "#1E5631"},
    {"name": "Sunset Coral & Deep Espresso", "wall": "#F3C6B6", "roof": "#3E2723"},
    {"name": "Royal Navy & Crisp White", "wall": "#F8FAFC", "roof": "#1B365D"},
    {"name": "Sage Garden & Walnut", "wall": "#DCE5DC", "roof": "#5C4033"},
    {"name": "Golden Ochre & Midnight Roof", "wall": "#E9B44C", "roof": "#1A202C"},
    {"name": "Coastal Teal & Warm Cream", "wall": "#FAF3E0", "roof": "#1D6F72"},
    {"name": "Plum Velvet & Pearl Grey", "wall": "#E5E7EB", "roof": "#4A2545"},
    {"name": "Crimson Brick & Graphite", "wall": "#B84A39", "roof": "#27272A"},
    {"name": "Mint Breeze & Dark Bronze", "wall": "#D8F3DC", "roof": "#2D241E"},
    {"name": "Amber Clay & Forest Slate", "wall": "#DF9A57", "roof": "#233D34"},
]


# ==============================================================================
# History Helpers
# ==============================================================================
def load_history(path: str = HISTORY_FILE) -> Set[int]:
  if not os.path.exists(path):
    return set()
  try:
    with open(path, "r", encoding="utf-8") as f:
      return set(json.load(f))
  except (json.JSONDecodeError, OSError) as exc:
    print(f"[WARN] Could not read {path}, starting fresh: {exc}")
    return set()


def save_history(posted_ids: Set[int], path: str = HISTORY_FILE) -> None:
  with open(path, "w", encoding="utf-8") as f:
    json.dump(sorted(posted_ids), f, indent=2)


def load_house_history() -> Set[str]:
  if not os.path.exists(HOUSE_HISTORY_FILE):
    return set()
  try:
    with open(HOUSE_HISTORY_FILE, "r", encoding="utf-8") as f:
      data = json.load(f)
      return set(data) if isinstance(data, list) else set()
  except (json.JSONDecodeError, OSError):
    return set()


def save_house_history(signatures: Set[str]) -> None:
  with open(HOUSE_HISTORY_FILE, "w", encoding="utf-8") as f:
    json.dump(sorted(signatures)[-1000:], f, indent=2)


# ==============================================================================
# Local Server for HTML Construction Stage & Audio Assets
# ==============================================================================
@contextmanager
def serve_directory(directory: Path):
  handler = partial(SimpleHTTPRequestHandler, directory=str(directory))

  class QuietHandler(handler):
    def log_message(self, format: str, *args: Any) -> None:
      pass

  server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
  port = server.server_address[1]
  thread = threading.Thread(target=server.serve_forever, daemon=True)
  thread.start()
  try:
    yield f"http://127.0.0.1:{port}"
  finally:
    server.shutdown()
    server.server_close()


def _browser_args() -> List[str]:
  args = [
      "--enable-webgl",
      "--ignore-gpu-blocklist",
      "--autoplay-policy=no-user-gesture-required",
      "--use-gl=angle",
      "--use-angle=swiftshader" if HEADLESS_BROWSER else "--use-angle=default",
  ]
  if HEADLESS_BROWSER and sys.platform.startswith("linux"):
    args.append("--use-pulseaudio")
  return args


def _has_audio_stream(media_path: Path) -> bool:
  if not media_path.exists() or media_path.stat().st_size == 0:
    return False
  try:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return bool(proc.stdout.strip())
  except Exception:
    return False


def _mux_video_and_audio(
    raw_video_path: Path,
    music_path: Optional[Path],
    output_mp4: Path,
) -> bool:
  """Encodes raw video to H.264 MP4 and mixes background song + any app audio."""
  has_app_audio = _has_audio_stream(raw_video_path)
  has_bg_music = bool(music_path and music_path.exists() and music_path.stat().st_size > 0)

  cmd: List[str] = [
      "ffmpeg",
      "-y",
      "-i",
      str(raw_video_path),
  ]

  if has_bg_music:
    cmd.extend(["-stream_loop", "-1", "-i", str(music_path)])

  cmd.extend([
      "-c:v",
      "libx264",
      "-preset",
      "fast",
      "-crf",
      "23",
      "-pix_fmt",
      "yuv420p",
  ])

  if has_bg_music and has_app_audio:
    # Mix both app sounds and background song together, matching video length
    filter_complex = (
        f"[0:a]volume={APP_SOUND_VOLUME}[app];"
        f"[1:a]volume={BG_MUSIC_VOLUME}[bg];"
        f"[app][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
    )
    cmd.extend([
        "-filter_complex",
        filter_complex,
        "-map",
        "0:v:0",
        "-map",
        "[aout]",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
    ])
  elif has_bg_music:
    # Loop background song smoothly for the full video duration
    cmd.extend([
        "-filter:a",
        f"volume={BG_MUSIC_VOLUME}",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
    ])
  elif has_app_audio:
    cmd.extend([
        "-filter:a",
        f"volume={APP_SOUND_VOLUME}",
        "-map",
        "0:v:0",
        "-map",
        "0:a:0",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
    ])

  cmd.extend(["-movflags", "+faststart", str(output_mp4)])

  subprocess.run(
      cmd,
      check=True,
      stdout=subprocess.DEVNULL,
      stderr=subprocess.DEVNULL,
  )
  return output_mp4.exists() and output_mp4.stat().st_size > 0


# ==============================================================================
# Inspect Options, Cameras, Rooms, Weather & Time Controls From HTML
# ==============================================================================
def inspect_index_options(base_url: str, html_filename: str) -> Dict[str, Any]:
  extracted: Dict[str, Any] = {
      "types": FALLBACK_TYPES,
      "roofs": FALLBACK_ROOFS,
      "weather": FALLBACK_WEATHER,
      "tod": FALLBACK_TOD,
      "tod_range_id": None,
      "camera_selects": [],
      "room_selects": [],
      "view_buttons": [],
      "room_buttons": [],
  }

  try:
    with sync_playwright() as p:
      browser = p.chromium.launch(
          headless=HEADLESS_BROWSER, args=_browser_args()
      )
      page = browser.new_page(viewport={"width": 1280, "height": 720})
      page.goto(
          f"{base_url}/{html_filename}",
          wait_until="domcontentloaded",
          timeout=0,
      )
      page.wait_for_timeout(1000)

      def read_select(selector: str) -> List[Dict[str, str]]:
        loc = page.locator(selector)
        if loc.count() == 0:
          return []
        return loc.first.locator("option").evaluate_all(
            """(opts) => opts.map((o) => ({
                value: (o.value || '').trim(),
                label: (o.textContent || o.value || '').trim()
            })).filter((item) => item.value !== '' || item.label !== '')"""
        )

      for key, sel in [
          ("types", "#type"),
          ("roofs", "#roof"),
          ("weather", "#wx"),
          ("tod", "#tod"),
      ]:
        opts = read_select(sel)
        if opts:
          extracted[key] = opts

      tod_range_info = page.locator("input[type='range']").evaluate_all(
          """(els) => els.map((el) => ({
              id: el.id || '',
              name: el.name || '',
              aria: el.getAttribute('aria-label') || '',
              min: parseFloat(el.min || '0'),
              max: parseFloat(el.max || '24'),
              step: parseFloat(el.step || '1')
          })).filter((r) => `${r.id} ${r.name} ${r.aria}`.toLowerCase().match(/time|tod|hour|clock|sun|day/))"""
      )
      if tod_range_info:
        extracted["tod_range_id"] = tod_range_info[0]

      all_selects = page.locator("select").evaluate_all(
          """(sels) => sels.map((s) => ({
              id: s.id || '',
              name: s.name || '',
              aria: s.getAttribute('aria-label') || '',
              options: Array.from(s.options).map((o) => ({
                value: (o.value || '').trim(),
                label: (o.textContent || o.value || '').trim()
              })).filter((o) => o.value !== '' || o.label !== '')
          }))"""
      )
      extracted["camera_selects"] = [
          s
          for s in all_selects
          if re.search(
              r"cam|view|angle|persp",
              f"{s['id']} {s['name']} {s['aria']}".lower(),
          )
      ]
      extracted["room_selects"] = [
          s
          for s in all_selects
          if re.search(
              r"room|interior|tour|floor|zone|space",
              f"{s['id']} {s['name']} {s['aria']}".lower(),
          )
      ]

      all_buttons = page.locator("button, [role='button']").evaluate_all(
          """(els) => els.map((el) => ({
              id: el.id || '',
              text: (el.textContent || '').trim(),
              title: el.title || '',
              aria: el.getAttribute('aria-label') || ''
          }))"""
      )

      view_btns = []
      room_btns = []
      for b in all_buttons:
        sig = f"{b['id']} {b['text']} {b['title']} {b['aria']}".lower()
        if "rec" in sig or "delete" in sig or "reset" in sig:
          continue
        if re.search(
            r"room|interior|inside|tour|walk|living|kitchen|bed|bath|hall|balcony",
            sig,
        ):
          room_btns.append(b)
        elif re.search(
            r"cam|view|angle|orbit|exterior|top|front|side|3d", sig
        ):
          view_btns.append(b)

      extracted["view_buttons"] = view_btns
      extracted["room_buttons"] = room_btns

      browser.close()
  except Exception as exc:
    print(
        f"[WARN] Could not inspect options from {html_filename}, using"
        f" defaults: {exc}"
    )

  return extracted


def _option_val(item: Any) -> str:
  return item["value"] if isinstance(item, dict) else str(item)


def _option_label(item: Any) -> str:
  return (
      (item.get("label") or item.get("value"))
      if isinstance(item, dict)
      else str(item)
  )


def build_house_signature(spec: Dict[str, Any]) -> str:
  return (
      f"{spec['type_val']}|{spec['roof_val']}|{spec['beds']}|{spec['width']}"
      f"|{spec['depth']}|{spec['floors']}|{spec['wall_color']}|{spec['roof_color']}"
      f"|{spec['weather_val']}|{spec['tod_val']}"
  )


def generate_house_designs_from_index(
    index_options: Dict[str, Any],
    count: int = 10,
    seen_signatures: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
  target_count = max(10, count)
  seen = set(seen_signatures or set())
  designs: List[Dict[str, Any]] = []

  types_list = index_options.get("types") or FALLBACK_TYPES
  roofs_list = index_options.get("roofs") or FALLBACK_ROOFS
  weather_list = index_options.get("weather") or FALLBACK_WEATHER
  tod_list = index_options.get("tod") or FALLBACK_TOD

  rng = random.Random(
      f"{datetime.now(timezone.utc).strftime('%Y-%m-%d')}-{os.getpid()}"
  )
  attempts = 0
  max_attempts = target_count * 50

  while len(designs) < target_count and attempts < max_attempts:
    attempts += 1
    t_item = types_list[(len(designs) + attempts) % len(types_list)]
    r_item = roofs_list[(len(designs) * 2 + attempts) % len(roofs_list)]
    theme = COLOR_THEMES[(len(designs) * 3 + attempts) % len(COLOR_THEMES)]
    w_item = rng.choice(weather_list)
    d_item = rng.choice(tod_list)

    type_label_lower = _option_label(t_item).lower()
    floors = 1 if "bungalow" in type_label_lower else rng.choice([1, 2, 2, 3])
    beds = rng.randint(2, 6 if "mansion" in type_label_lower else 5)
    width = rng.choice([10, 12, 14, 16, 18, 20, 22])
    depth = rng.choice([9, 11, 12, 14, 16, 18])

    spec = {
        "type_val": _option_val(t_item),
        "type_label": _option_label(t_item),
        "roof_val": _option_val(r_item),
        "roof_label": _option_label(r_item),
        "beds": beds,
        "width": width,
        "depth": depth,
        "floors": floors,
        "theme_name": theme["name"],
        "wall_color": theme["wall"],
        "roof_color": theme["roof"],
        "weather_val": _option_val(w_item),
        "weather_label": _option_label(w_item),
        "tod_val": _option_val(d_item),
        "tod_label": _option_label(d_item),
    }
    sig = build_house_signature(spec)
    if sig in seen:
      continue
    seen.add(sig)
    designs.append(spec)

  while len(designs) < target_count:
    idx = len(designs)
    t_item = types_list[idx % len(types_list)]
    r_item = roofs_list[idx % len(roofs_list)]
    theme = COLOR_THEMES[idx % len(COLOR_THEMES)]
    w_item = weather_list[idx % len(weather_list)]
    d_item = tod_list[idx % len(tod_list)]
    designs.append({
        "type_val": _option_val(t_item),
        "type_label": _option_label(t_item),
        "roof_val": _option_val(r_item),
        "roof_label": _option_label(r_item),
        "beds": 2 + (idx % 5),
        "width": 12 + (idx % 5) * 2,
        "depth": 10 + (idx % 4) * 2,
        "floors": 1 + (idx % 2),
        "theme_name": theme["name"],
        "wall_color": theme["wall"],
        "roof_color": theme["roof"],
        "weather_val": _option_val(w_item),
        "weather_label": _option_label(w_item),
        "tod_val": _option_val(d_item),
        "tod_label": _option_label(d_item),
    })

  return designs


# ==============================================================================
# Controls, Camera Rotation, Room-by-Room Tour & All-Views Finale
# ==============================================================================
def _set_control_if_present(page, selector: str, value: Any) -> bool:
  locator = page.locator(selector)
  if locator.count() == 0:
    return False
  el = locator.first
  tag_info = el.evaluate(
      """(node) => ({
          tag: node.tagName.toLowerCase(),
          type: (node.type || '').toLowerCase()
      })"""
  )
  tag = tag_info.get("tag")

  if tag == "select":
    target = str(value)
    options = el.locator("option").evaluate_all(
        """(opts) => opts.map((o) => ({
            value: o.value,
            text: (o.textContent || '').trim()
        }))"""
    )
    for opt in options:
      if opt["value"] == target:
        el.select_option(value=target)
        return True
    for opt in options:
      if (
          target.lower() == opt["text"].lower()
          or target.lower() in opt["text"].lower()
      ):
        el.select_option(value=opt["value"])
        return True
    return False

  if tag == "input":
    el.fill(str(value))
    el.dispatch_event("input")
    el.dispatch_event("change")
    return True

  return False


def _click_if_present(page, selector: str) -> bool:
  locator = page.locator(selector)
  if locator.count() > 0:
    locator.first.click()
    return True
  return False


def _click_button_spec(page, btn: Dict[str, str]) -> bool:
  if btn.get("id"):
    return _click_if_present(page, f"#{btn['id']}")
  if btn.get("text"):
    loc = page.get_by_role("button", name=btn["text"], exact=False)
    if loc.count() > 0:
      loc.first.click()
      return True
  return False


def _read_activity_label(page) -> str:
  for sel in ["#lbl", "#status", "#step", "#stage", ".stage-label", ".status"]:
    loc = page.locator(sel)
    if loc.count() > 0:
      txt = (loc.first.text_content() or "").strip()
      if txt:
        return txt.lower()
  return ""


def _sweep_canvas(
    page,
    sx_off: float,
    sy_off: float,
    ex_off: float,
    ey_off: float,
    steps: int = 16,
) -> None:
  canvas = page.locator("canvas").first
  if canvas.count() == 0:
    return
  box = canvas.bounding_box()
  if not box or box["width"] < 100 or box["height"] < 100:
    return
  cx = box["x"] + box["width"] * 0.5
  cy = box["y"] + box["height"] * 0.52
  try:
    page.mouse.move(cx + sx_off, cy + sy_off)
    page.mouse.down()
    page.mouse.move(cx + ex_off, cy + ey_off, steps=steps)
    page.mouse.up()
  except Exception:
    pass


def _pick_best_camera_target(
    activity_text: str,
    progress_ratio: float,
    rotation_step: int,
    index_options: Dict[str, Any],
) -> Tuple[Optional[str], Optional[Dict[str, str]], int]:
  if any(
      k in activity_text
      for k in ["found", "slab", "foot", "base", "plot", "site", "plan"]
  ):
    preferred_keywords = [
        "top",
        "plan",
        "overview",
        "elevated",
        "iso",
        "front",
        "3d",
    ]
  elif any(
      k in activity_text
      for k in ["roof", "gable", "hip", "tile", "shingle", "top"]
  ):
    preferred_keywords = [
        "roof",
        "top",
        "aerial",
        "bird",
        "elevated",
        "iso",
        "side",
    ]
  elif any(
      k in activity_text
      for k in [
          "room",
          "interior",
          "floor",
          "wall",
          "window",
          "door",
          "stair",
      ]
  ):
    preferred_keywords = [
        "interior",
        "inside",
        "room",
        "front",
        "side",
        "angle",
        "3d",
    ]
  elif any(
      k in activity_text
      for k in [
          "garden",
          "pool",
          "yard",
          "drive",
          "paint",
          "finish",
          "complete",
          "done",
      ]
  ):
    preferred_keywords = [
        "hero",
        "front",
        "angle",
        "orbit",
        "3d",
        "overview",
        "side",
    ]
  else:
    if progress_ratio < 0.25:
      preferred_keywords = ["top", "overview", "elevated", "front", "3d"]
    elif progress_ratio < 0.65:
      preferred_keywords = ["side", "angle", "front", "iso", "3d"]
    elif progress_ratio < 0.9:
      preferred_keywords = ["roof", "elevated", "angle", "front", "3d"]
    else:
      preferred_keywords = ["hero", "front", "angle", "overview", "3d"]

  select_val: Optional[str] = None
  cam_selects = index_options.get("camera_selects") or []
  if cam_selects:
    opts = [
        o
        for o in (cam_selects[0].get("options") or [])
        if o.get("value") or o.get("label")
    ]
    if opts:
      matched = None
      for kw in preferred_keywords:
        for opt in opts:
          hay = f"{opt.get('value', '')} {opt.get('label', '')}".lower()
          if kw in hay:
            matched = opt
            break
        if matched:
          break
      chosen = matched if matched else opts[rotation_step % len(opts)]
      select_val = chosen.get("value") or chosen.get("label")

  chosen_btn: Optional[Dict[str, str]] = None
  view_buttons = index_options.get("view_buttons") or []
  if view_buttons:
    matched_btn = None
    for kw in preferred_keywords:
      for btn in view_buttons:
        hay = (
            f"{btn.get('id', '')} {btn.get('text', '')} {btn.get('title', '')}"
            f" {btn.get('aria', '')}"
        ).lower()
        if kw in hay:
          matched_btn = btn
          break
      if matched_btn:
        break
    chosen_btn = (
        matched_btn
        if matched_btn
        else view_buttons[rotation_step % len(view_buttons)]
    )

  orbit_idx = (rotation_step + int(progress_ratio * 4)) % 4
  return select_val, chosen_btn, orbit_idx


def _rotate_weather_and_time(
    page,
    rotation_step: int,
    progress_ratio: float,
    index_options: Dict[str, Any],
    active_env: Dict[str, str],
) -> None:
  weather_opts = index_options.get("weather") or FALLBACK_WEATHER
  preferred_weather = [
      o
      for o in weather_opts
      if any(
          k in _option_label(o).lower()
          for k in ["clear", "sun", "day", "partly", "calm", "breeze"]
      )
  ] or weather_opts

  w_choice = preferred_weather[rotation_step % len(preferred_weather)]
  w_val = _option_val(w_choice)
  w_lbl = _option_label(w_choice)
  if _set_control_if_present(page, "#wx", w_val):
    active_env["weather"] = w_lbl

  tod_range = index_options.get("tod_range_id")
  if isinstance(tod_range, dict) and tod_range.get("id"):
    r_min = float(tod_range.get("min", 0))
    r_max = float(tod_range.get("max", 24))
    span = max(1.0, r_max - r_min)
    cycle_frac = ((progress_ratio * 0.85) + (rotation_step * 0.04)) % 1.0
    hour_val = round(r_min + cycle_frac * span, 2)
    if _set_control_if_present(page, f"#{tod_range['id']}", hour_val):
      active_env["tod"] = f"{hour_val:g}"
  else:
    tod_opts = index_options.get("tod") or FALLBACK_TOD
    d_choice = tod_opts[rotation_step % len(tod_opts)]
    d_val = _option_val(d_choice)
    d_lbl = _option_label(d_choice)
    if _set_control_if_present(page, "#tod", d_val):
      active_env["tod"] = d_lbl


def _apply_camera_weather_and_time(
    page,
    activity_text: str,
    progress_ratio: float,
    rotation_step: int,
    index_options: Dict[str, Any],
    active_env: Dict[str, str],
) -> None:
  select_val, chosen_btn, orbit_idx = _pick_best_camera_target(
      activity_text=activity_text,
      progress_ratio=progress_ratio,
      rotation_step=rotation_step,
      index_options=index_options,
  )

  cam_selects = index_options.get("camera_selects") or []
  if select_val and cam_selects and cam_selects[0].get("id"):
    _set_control_if_present(page, f"#{cam_selects[0]['id']}", select_val)

  if chosen_btn:
    _click_button_spec(page, chosen_btn)

  _rotate_weather_and_time(
      page=page,
      rotation_step=rotation_step,
      progress_ratio=progress_ratio,
      index_options=index_options,
      active_env=active_env,
  )

  sweeps = [
      (-165, -35, 95, -85),
      (145, -105, -115, -65),
      (-125, -95, 160, -45),
      (120, -55, -90, -90),
  ]
  sx, sy, ex, ey = sweeps[orbit_idx]
  _sweep_canvas(page, sx, sy, ex, ey, steps=14)


def _run_interior_room_tour(
    page,
    spec: Dict[str, Any],
    index_options: Dict[str, Any],
) -> List[str]:
  """Tours every room inside the finished house one by one."""
  visited_rooms: List[str] = []
  wait_ms = int(ROOM_TOUR_SECONDS_PER_ROOM * 1000)

  room_buttons = index_options.get("room_buttons") or []
  cam_selects = index_options.get("camera_selects") or []
  room_selects = index_options.get("room_selects") or []

  for btn in room_buttons:
    sig = (
        f"{btn.get('id', '')} {btn.get('text', '')} {btn.get('title', '')}"
    ).lower()
    if any(k in sig for k in ["interior", "inside", "walk", "tour"]):
      _click_button_spec(page, btn)
      page.wait_for_timeout(700)
      break

  if cam_selects and cam_selects[0].get("id"):
    for opt in cam_selects[0].get("options") or []:
      hay = f"{opt.get('value', '')} {opt.get('label', '')}".lower()
      if any(
          k in hay for k in ["interior", "inside", "walk", "room", "first"]
      ):
        _set_control_if_present(
            page,
            f"#{cam_selects[0]['id']}",
            opt.get("value") or opt.get("label"),
        )
        page.wait_for_timeout(700)
        break

  if room_selects and room_selects[0].get("id"):
    sel_id = room_selects[0]["id"]
    for opt in room_selects[0].get("options") or []:
      val = opt.get("value") or opt.get("label")
      lbl = opt.get("label") or val
      if not val:
        continue
      if _set_control_if_present(page, f"#{sel_id}", val):
        visited_rooms.append(lbl)
        _sweep_canvas(page, -90, -10, 90, -15, steps=18)
        page.wait_for_timeout(wait_ms)

  specific_room_btns = [
      b
      for b in room_buttons
      if any(
          k
          in f"{b.get('id', '')} {b.get('text', '')} {b.get('title', '')}".lower()
          for k in [
              "living",
              "kitchen",
              "bed",
              "bath",
              "hall",
              "balcony",
              "dining",
              "room",
          ]
      )
  ]
  for btn in specific_room_btns:
    lbl = btn.get("text") or btn.get("title") or btn.get("id") or "Room"
    if _click_button_spec(page, btn):
      if lbl not in visited_rooms:
        visited_rooms.append(lbl)
      _sweep_canvas(page, -85, -10, 85, -15, steps=18)
      page.wait_for_timeout(wait_ms)

  if cam_selects and cam_selects[0].get("id"):
    cam_id = cam_selects[0]["id"]
    for opt in cam_selects[0].get("options") or []:
      lbl = opt.get("label") or opt.get("value") or ""
      if any(
          k in lbl.lower()
          for k in [
              "living",
              "kitchen",
              "bed",
              "bath",
              "hall",
              "balcony",
              "dining",
              "room",
              "interior",
          ]
      ):
        if _set_control_if_present(page, f"#{cam_id}", opt.get("value") or lbl):
          if lbl not in visited_rooms:
            visited_rooms.append(lbl)
          _sweep_canvas(page, -85, -10, 85, -15, steps=18)
          page.wait_for_timeout(wait_ms)

  if not visited_rooms:
    default_rooms = [
        "Living Room",
        "Kitchen & Dining",
        "Master Bedroom",
        "Guest Bedroom(s)",
        "Bathroom & Hallway",
    ]
    if spec.get("floors", 1) >= 2:
      default_rooms.append("Upper Floor & Balcony")

    canvas = page.locator("canvas").first
    if canvas.count() > 0:
      try:
        canvas.click()
      except Exception:
        pass

    for idx, room_name in enumerate(default_rooms):
      visited_rooms.append(room_name)
      move_key = ["w", "d", "w", "a", "w", "s"][idx % 6]
      try:
        page.keyboard.down(move_key)
        page.wait_for_timeout(450)
        page.keyboard.up(move_key)
      except Exception:
        pass
      _sweep_canvas(page, -110, -12, 110, -18, steps=20)
      page.wait_for_timeout(max(1500, wait_ms - 500))

  return visited_rooms


def _run_all_views_showcase(
    page,
    index_options: Dict[str, Any],
    active_env: Dict[str, str],
) -> None:
  """Shows every available camera view/angle around the finished building before ending."""
  per_view_ms = int(EXTERIOR_VIEW_SECONDS_PER_ANGLE * 1000)

  weather_opts = index_options.get("weather") or FALLBACK_WEATHER
  clear_weather = next(
      (
          o
          for o in weather_opts
          if any(k in _option_label(o).lower() for k in ["clear", "sun"])
      ),
      weather_opts[0],
  )
  if _set_control_if_present(page, "#wx", _option_val(clear_weather)):
    active_env["weather"] = _option_label(clear_weather)

  cam_selects = index_options.get("camera_selects") or []
  if cam_selects and cam_selects[0].get("id"):
    cam_id = cam_selects[0]["id"]
    for opt in cam_selects[0].get("options") or []:
      val = opt.get("value") or opt.get("label")
      if not val:
        continue
      if _set_control_if_present(page, f"#{cam_id}", val):
        _sweep_canvas(page, -75, -20, 75, -35, steps=14)
        page.wait_for_timeout(per_view_ms)

  view_buttons = index_options.get("view_buttons") or []
  for btn in view_buttons:
    if _click_button_spec(page, btn):
      _sweep_canvas(page, -75, -20, 75, -35, steps=14)
      page.wait_for_timeout(per_view_ms)

  finale_angles = [
      (-180, -30, 180, -30),
      (180, -85, -180, -85),
      (-140, -25, 140, -45),
  ]
  for sx, sy, ex, ey in finale_angles:
    _sweep_canvas(page, sx, sy, ex, ey, steps=20)
    page.wait_for_timeout(per_view_ms)


# ==============================================================================
# Playwright + FFmpeg Video Renderer (App Sounds + Background Song)
# ==============================================================================
def render_house_video(
    spec: Dict[str, Any],
    base_url: str,
    html_filename: str,
    output_mp4: Path,
    index_options: Optional[Dict[str, Any]] = None,
    music_path: Optional[Path] = None,
) -> bool:
  VIDEO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
  raw_record_dir = VIDEO_OUTPUT_DIR / "_raw_tmp"
  raw_record_dir.mkdir(parents=True, exist_ok=True)

  opts = index_options or {}
  raw_video_path: Optional[Path] = None
  active_env = {
      "weather": spec["weather_label"],
      "tod": spec["tod_label"],
  }

  try:
    with sync_playwright() as p:
      browser = p.chromium.launch(
          headless=HEADLESS_BROWSER,
          args=_browser_args(),
      )
      context = browser.new_context(
          viewport={"width": 1280, "height": 720},
          record_video_dir=str(raw_record_dir),
          record_video_size={"width": 1280, "height": 720},
      )
      context.set_default_timeout(0)
      page = context.new_page()
      page.set_default_timeout(0)
      page.goto(
          f"{base_url}/{html_filename}",
          wait_until="domcontentloaded",
          timeout=0,
      )
      page.wait_for_timeout(1500)

      _set_control_if_present(page, "#type", spec["type_val"])
      _set_control_if_present(page, "#roof", spec["roof_val"])
      _set_control_if_present(page, "#beds", spec["beds"])
      _set_control_if_present(page, "#W", spec["width"])
      _set_control_if_present(page, "#D", spec["depth"])
      _set_control_if_present(page, "#fl", spec["floors"])
      _set_control_if_present(page, "#wall", spec["wall_color"])
      _set_control_if_present(page, "#rc", spec["roof_color"])
      _set_control_if_present(page, "#wx", spec["weather_val"])
      _set_control_if_present(page, "#tod", spec["tod_val"])

      _click_if_present(page, "#gen")
      page.wait_for_timeout(800)
      _click_if_present(page, "#go")

      # 1. Step-by-step construction phase — NO time limit; runs until 100% built
      build_start = time.time()
      last_activity = ""
      last_shift_time = 0.0
      last_progress_val = -1.0
      last_progress_change_time = build_start
      last_log_minute = 0
      rotation_step = 0

      while True:
        ratio = 0.0
        build_complete = False
        prog_locator = page.locator("#prog")

        if prog_locator.count() > 0:
          try:
            num_val = float(prog_locator.first.input_value())
            max_val = float(prog_locator.first.get_attribute("max") or "1000")
            if max_val > 0:
              ratio = min(1.0, max(0.0, num_val / max_val))
              if num_val >= max_val:
                build_complete = True
            if num_val != last_progress_val:
              last_progress_val = num_val
              last_progress_change_time = time.time()
          except (ValueError, TypeError):
            pass

        activity_text = _read_activity_label(page)
        if any(
            k in activity_text
            for k in [
                "construction complete",
                "build complete",
                "house complete",
                "100%",
            ]
        ):
          build_complete = True

        if build_complete:
          elapsed_mins = round((time.time() - build_start) / 60.0, 1)
          print(
              f"  [BUILD COMPLETE] Finished in {elapsed_mins} min(s)."
              " Starting interior room tour..."
          )
          break

        now = time.time()
        elapsed_min_int = int((now - build_start) // 60)
        if elapsed_min_int > last_log_minute:
          last_log_minute = elapsed_min_int
          print(
              f"  [PROGRESS] {elapsed_min_int} min elapsed | Build:"
              f" {ratio * 100:.1f}% | Stage: {activity_text or 'building'}"
          )

        if (
            STALL_GUARD_SECONDS > 0
            and (now - last_progress_change_time) >= STALL_GUARD_SECONDS
        ):
          print(
              f"  [WARN] No progress change for {STALL_GUARD_SECONDS}s;"
              " proceeding to tour."
          )
          break

        activity_changed = bool(
            activity_text and activity_text != last_activity
        )
        interval_elapsed = (now - last_shift_time) >= ENV_SHIFT_INTERVAL_SECONDS

        if activity_changed or interval_elapsed:
          last_activity = activity_text
          last_shift_time = now
          _apply_camera_weather_and_time(
              page=page,
              activity_text=activity_text,
              progress_ratio=ratio,
              rotation_step=rotation_step,
              index_options=opts,
              active_env=active_env,
          )
          rotation_step += 1

        page.wait_for_timeout(1000)

      # 2. Room-by-room interior tour once construction finishes
      visited_rooms = _run_interior_room_tour(
          page=page,
          spec=spec,
          index_options=opts,
      )
      spec["visited_rooms"] = visited_rooms

      # 3. Full exterior showcase across all camera views before video ends
      _run_all_views_showcase(
          page=page,
          index_options=opts,
          active_env=active_env,
      )
      spec["final_weather"] = active_env["weather"]
      spec["final_tod"] = active_env["tod"]
      spec["total_duration_mins"] = round((time.time() - build_start) / 60.0, 1)
      page.wait_for_timeout(1500)

      if page.video:
        raw_video_path = Path(page.video.path())

      context.close()
      browser.close()

    if not raw_video_path or not raw_video_path.exists():
      print(f"[VIDEO ERR] No recorded video produced for {spec}")
      return False

    muxed = _mux_video_and_audio(
        raw_video_path=raw_video_path,
        music_path=music_path,
        output_mp4=output_mp4,
    )
    raw_video_path.unlink(missing_ok=True)
    return muxed
  except Exception as exc:
    print(f"[VIDEO ERR] Failed rendering house video: {exc}")
    if raw_video_path and raw_video_path.exists():
      raw_video_path.unlink(missing_ok=True)
    return False


# ==============================================================================
# Detailed House Description, Design Hashtags & Facebook Video Posting
# ==============================================================================
def _slug_hashtag(label: str) -> str:
  cleaned = re.sub(r"[^A-Za-z0-9\s]", " ", label)
  parts = [p.capitalize() for p in cleaned.split() if p]
  return "".join(parts)


def build_house_hashtags(spec: Dict[str, Any]) -> str:
  weather_end = spec.get("final_weather") or spec["weather_label"]
  tod_end = spec.get("final_tod") or spec["tod_label"]

  base_tags = [
      "#HouseBuilder3D",
      "#3DHouseConstruction",
      "#StepByStepBuild",
      "#HomeTour",
      "#InteriorTour",
      "#3DArchitecture",
      "#HouseDesign",
      "#HomeConstruction",
      "#ArchitecturalDesign",
      "#3DModeling",
      "#DreamHomeDesign",
      "#ExteriorDesign",
      "#NatureEnvironment",
      "#TimeLapseBuild",
  ]
  dynamic_candidates = [
      f"#{_slug_hashtag(spec['type_label'])}Design",
      f"#{_slug_hashtag(spec['type_label'])}House",
      f"#{_slug_hashtag(spec['roof_label'])}Roof",
      f"#{_slug_hashtag(spec['theme_name'])}",
      f"#{spec['floors']}FloorHouse",
      f"#{spec['beds']}BedroomHome",
      f"#{_slug_hashtag(spec['weather_label'])}Weather",
      f"#{_slug_hashtag(weather_end)}Weather",
      f"#{_slug_hashtag(spec['tod_label'])}Light",
      f"#{_slug_hashtag(tod_end)}Light",
  ]

  seen_lower: Set[str] = set()
  ordered_tags: List[str] = []
  for tag in base_tags + dynamic_candidates:
    low = tag.lower()
    if len(tag) > 2 and low not in seen_lower:
      seen_lower.add(low)
      ordered_tags.append(tag)
  return " ".join(ordered_tags)


def build_house_caption(spec: Dict[str, Any]) -> Tuple[str, str]:
  weather_start = spec["weather_label"]
  weather_end = spec.get("final_weather") or weather_start
  tod_start = spec["tod_label"]
  tod_end = spec.get("final_tod") or tod_start
  rooms = spec.get("visited_rooms") or [
      "Living Room",
      "Kitchen",
      "Bedrooms",
      "Bathroom",
  ]
  rooms_line = ", ".join(rooms)

  title = (
      f"{spec['type_label'].title()} Complete Build & Room Tour"
      f" ({spec['theme_name']}) — {spec['floors']}F, {spec['beds']} Bed"
  )
  hashtags = build_house_hashtags(spec)
  description = (
      f"🏗️ COMPLETE 3D HOUSE BUILD + ROOM-BY-ROOM TOUR: {title}\n\n"
      "🏡 𝗔𝗕𝗢𝗨𝗧 𝗧𝗛𝗜𝗦 𝗛𝗢𝗨𝗦𝗘 𝗗𝗘𝗦𝗜𝗚𝗡:\n"
      f"Watch the entire uninterrupted construction of this {spec['width']}m ×"
      f" {spec['depth']}m {spec['type_label'].lower()} from start to finish"
      f" across {spec['floors']} floor(s) and {spec['beds']} bedrooms, topped"
      f" with a {spec['roof_label'].lower()} roof in a {spec['theme_name']}"
      f" palette (walls {spec['wall_color']}, roof {spec['roof_color']}).\n\n"
      "🎥 𝗪𝗛𝗔𝗧'𝗦 𝗜𝗡 𝗧𝗛𝗜𝗦 𝗩𝗜𝗗𝗘𝗢:\n"
      "1️⃣ Full step-by-step 3D construction from foundation to roof with"
      " activity-matched camera angles\n"
      f"2️⃣ Complete inside room-by-room tour ({rooms_line})\n"
      "3️⃣ Full multi-angle exterior showcase around the house & nature"
      " surroundings\n\n"
      "🌤️ 𝗪𝗘𝗔𝗧𝗛𝗘𝗥 & 𝗧𝗜𝗠𝗘 𝗣𝗥𝗢𝗚𝗥𝗘𝗦𝗦𝗜𝗢𝗡:\n"
      f"• Weather shifts ({weather_start.title()} → {weather_end.title()}) ·"
      f" Lighting moves ({tod_start.title()} → {tod_end.title()})\n\n"
      "👇 Official app links, games & community channels are in the first"
      " comment!\n\n"
      f"{hashtags}"
  )
  return title, description


def build_links_comment() -> str:
  return (
      "📲 𝗙𝗜𝗟𝗠 𝗕𝗢𝗫:\n"
      "🎬 Watch movies and series on the go with the official FILM BOX Android"
      " app—smooth streaming, quick browsing, and instant entertainment"
      " anytime.\n"
      f"🚀 Install: {FILM_BOX_LINK}\n\n"
      "🎮 𝗦𝗛𝗘𝗟𝗙 𝗦𝗢𝗥𝗧 - 𝗣𝗨𝗭𝗭𝗟𝗘 𝗚𝗔𝗠𝗘:\n"
      "🧠 Challenge your tactical sorting skills in Shelf Sort, an addictive"
      " puzzle game featuring multiple difficulty modes, strategic shelf"
      " organization, and immersive brain-teasing fun!\n"
      f"🚀 Install: {SHELF_SORT_LINK}\n\n"
      "🛒 𝗠𝗘𝗚𝗔 𝗠𝗔𝗥𝗧 𝗦𝗢𝗥𝗧 - 𝗦𝗨𝗣𝗘𝗥𝗠𝗔𝗥𝗞𝗘𝗧 𝗣𝗨𝗭𝗭𝗟𝗘:\n"
      "🏪 Master fast-paced retail organization in Mega Mart Sort! Match,"
      " stack, and clear vibrant supermarket aisles across escalating levels"
      " designed to sharpen your focus and strategy.\n"
      f"🚀 Install: {MEGA_MART_SORT_LINK}\n\n"
      "📖 𝗪𝗢𝗥𝗟𝗗 𝗦𝗖𝗥𝗜𝗣𝗧𝗨𝗥𝗘𝗦 - 𝗠𝗨𝗟𝗧𝗜𝗙𝗔𝗜𝗧𝗛 𝗟𝗜𝗕𝗥𝗔𝗥𝗬:\n"
      "🕊️ World Scriptures brings sacred texts from world"
      " religions—including Christianity, Judaism, Islam, and more—into one"
      " clean digital library for reading, listening, and study. Explore the"
      " Holy Bible (Old and New Testaments across Modern English, King James"
      " Version, and Bible in Basic English), the Holy Quran (English Pickthall"
      " translation and Arabic Uthmani text), and multilingual editions like"
      " Portuguese (Bíblia Almeida) and French (Bible de l'Épée). Includes"
      " audio narration, illustrated story cards, instant verse search,"
      " light/dark modes, and Download All for offline access.\n"
      f"🚀 Install: {WORLD_SCRIPTURES_LINK}\n\n"
      "🪵 𝗪𝗢𝗢𝗗𝗦𝗟𝗜𝗗𝗘 - 𝗦𝗟𝗜𝗗𝗜𝗡𝗚 𝗣𝗨𝗭𝗭𝗟𝗘:\n"
      "🧩 Slide wooden tiles smoothly into place across Classic, Time Attack,"
      " Move Limit, Word Builder, Blind Memory, Zen, and Daily Puzzle modes on"
      " 3×3 to 6×6 boards with Easy through Master difficulty, Numbers,"
      " Letters, Emoji, and Picture tiles (Sunset, Galaxy, Aurora), Undo, Hint,"
      " and best-move tracking.\n"
      f"🚀 Install: {WOODSLIDE_LINK}\n\n"
      "💰 𝗪𝗔𝗧𝗖𝗛 & 𝗘𝗔𝗥𝗡:\n"
      "✨ Create your account, select your country with full international"
      " phone support, watch ads to earn rewards, track your balance and"
      " history, and request withdrawals from a vibrant dashboard.\n"
      f"🚀 Install: {WATCH_EARN_LINK}\n\n"
      f"🌐 𝗕𝗟𝗢𝗚𝗚𝗘𝗥 𝗪𝗘𝗕𝗦𝗜𝗧𝗘:\n🔗 {BLOGGER_LINK}\n\n"
      f"📘 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗣𝗔𝗚𝗘:\n🔗 {FB_PAGE_LINK}\n\n"
      f"👥 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗚𝗥𝗢𝗨𝗣:\n🔗 {FB_GROUP_LINK}\n\n"
      f"📸 𝗜𝗡𝗦𝗧𝗔𝗚𝗥𝗔𝗠 (@FILMBOXSERIES):\n🔗 {INSTAGRAM_LINK}\n\n"
      f"💬 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗩𝗜𝗣 𝗖𝗢𝗠𝗠𝗨𝗡𝗜𝗧𝗬:\n🔗 {WHATSAPP_LINK}\n\n"
      f"📢 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗖𝗛𝗔𝗡𝗡𝗘𝗟:\n🔗 {WHATSAPP_CHANNEL_LINK}\n\n"
      f"☕ 𝗦𝗨𝗣𝗣𝗢𝗥𝗧 𝗩𝗜𝗔 𝗣𝗔𝗬𝗣𝗔𝗟:\n🔗 {PAYPAL_LINK}"
  )


def post_links_comment(post_id: str) -> None:
  url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{post_id}/comments"
  payload = {
      "message": build_links_comment(),
      "access_token": FB_PAGE_ACCESS_TOKEN,
  }
  try:
    response = requests.post(url, data=payload, timeout=REQUEST_TIMEOUT)
    if response.ok:
      print(f"  [OK] Links comment added to post {post_id}")
    else:
      print(f"  [WARN] Comment failed for {post_id}: {response.text}")
  except requests.RequestException as exc:
    print(f"  [WARN] Comment request error for {post_id}: {exc}")


def post_video_to_facebook_direct(video_path: Path, spec: Dict[str, Any]) -> str:
  title, description = build_house_caption(spec)
  endpoint = (
      f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}/videos"
  )

  try:
    with open(video_path, "rb") as vf:
      files = {"source": (video_path.name, vf, "video/mp4")}
      data = {
          "title": title,
          "description": description,
          "published": "true",
          "access_token": FB_PAGE_ACCESS_TOKEN,
      }
      response = requests.post(
          endpoint, data=data, files=files, timeout=VIDEO_UPLOAD_TIMEOUT
      )

    payload = response.json()
    if response.ok:
      video_id = payload.get("id") or payload.get("post_id")
      print(f"[FB-VIDEO OK] Published '{title}' (Video ID: {video_id})")
      if video_id:
        time.sleep(2)
        post_links_comment(str(video_id))
      return "ok"

    err_code = (payload.get("error") or {}).get("code")
    print(f"[FB-VIDEO ERR] Rejected '{title}': {payload}")
    if err_code in (4, 32, 368, 80001):
      return "rate_limited"
    return "error"
  except requests.RequestException as exc:
    print(f"[FB-VIDEO ERR] Network error for '{title}': {exc}")
    return "error"


# ==============================================================================
# Existing Movie Helpers (Kept for Optional Use)
# ==============================================================================
def fetch_movie_details(movie_id: int) -> Dict[str, Any]:
  url = f"https://api.themoviedb.org/3/movie/{movie_id}"
  try:
    response = requests.get(
        url, params={"api_key": TMDB_API_KEY}, timeout=REQUEST_TIMEOUT
    )
    if response.status_code == 200:
      return response.json()
  except requests.RequestException as exc:
    print(f"[WARN] Failed fetching details for movie ID {movie_id}: {exc}")
  return {}


def fetch_category_movie(
    genre_name: str, genre_id: int, excluded_ids: Set[int]
) -> Optional[Dict[str, Any]]:
  for page in range(1, 51):
    url = "https://api.themoviedb.org/3/discover/movie"
    params = {
        "api_key": TMDB_API_KEY,
        "with_genres": genre_id,
        "sort_by": "popularity.desc",
        "page": page,
    }
    try:
      response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
      if response.status_code != 200:
        continue
      results = response.json().get("results", [])
      if not results:
        break
      for movie in results:
        movie_id = movie.get("id")
        if not movie_id or movie_id in excluded_ids:
          continue
        details = fetch_movie_details(movie_id)
        title = movie.get("title") or details.get("title", "Unknown Title")
        overview = (
            details.get("overview")
            or movie.get("overview")
            or "No description available for this cinematic release."
        )
        release_date = (
            details.get("release_date")
            or movie.get("release_date")
            or "Coming Soon"
        )
        vote_average = details.get(
            "vote_average", movie.get("vote_average", 0)
        )
        vote_count = details.get("vote_count", 0)
        tagline = details.get("tagline", "")
        runtime = details.get("runtime", 0)
        genres_list = details.get("genres", [])
        genres_str = (
            ", ".join(g.get("name", "") for g in genres_list if g.get("name"))
            or genre_name
        )
        poster_path = details.get("poster_path") or movie.get("poster_path")
        poster_url = (
            f"https://image.tmdb.org/t/p/w780{poster_path}"
            if poster_path
            else ""
        )
        return {
            "id": movie_id,
            "title": title,
            "overview": overview,
            "release_date": release_date,
            "vote_average": vote_average,
            "vote_count": vote_count,
            "tagline": tagline,
            "runtime": runtime,
            "genres": genres_str,
            "category": genre_name,
            "poster_url": poster_url,
        }
    except requests.RequestException as exc:
      print(f"[WARN] TMDB discover error ({genre_name}, page {page}): {exc}")
  return None


def build_caption(
    movie: Dict[str, Any], include_comment_note: bool = True
) -> str:
  runtime_str = f"{movie['runtime']} mins" if movie["runtime"] else "Feature Film"
  tagline_str = f'"{movie["tagline"]}"\n\n' if movie["tagline"] else ""
  comment_line = (
      "👇 Official app install links & community channels are in the first"
      " comment!\n\n"
      if include_comment_note
      else ""
  )
  return (
      f"🎬 {movie['title']}\n"
      f"{tagline_str}"
      f"📅 Release: {movie['release_date']} | ⭐ Rating:"
      f" {movie['vote_average']}/10 ({movie['vote_count']} votes)\n"
      f"⏱️ Runtime: {runtime_str} | 🎭 Genres: {movie['genres']}\n\n"
      f"📖 𝗦𝗧𝗢𝗥𝗬 𝗢𝗩𝗘𝗥𝗩𝗜𝗘𝗪:\n{movie['overview']}\n\n"
      "🍿 Stream thousands of movies in full HD on FILM BOX!\n"
      f"{comment_line}"
      "#FilmBox #Movies #TrendingMovies #Cinema #MovieNight"
  )


def post_to_facebook_direct(movie: Dict[str, Any]) -> str:
  title = movie["title"]
  poster_url = movie["poster_url"]
  caption = build_caption(movie, include_comment_note=True)
  if poster_url:
    endpoint = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}/photos"
    payload = {
        "url": poster_url,
        "caption": caption,
        "published": "true",
        "access_token": FB_PAGE_ACCESS_TOKEN,
    }
  else:
    endpoint = (
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}/feed"
    )
    payload = {
        "message": caption,
        "access_token": FB_PAGE_ACCESS_TOKEN,
    }
  try:
    response = requests.post(endpoint, data=payload, timeout=REQUEST_TIMEOUT)
    data = response.json()
    if response.ok:
      target_post_id = data.get("post_id") or data.get("id")
      print(f"[FB-DIRECT OK] Published '{title}' (Post ID: {target_post_id})")
      if target_post_id:
        time.sleep(2)
        post_links_comment(target_post_id)
      return "ok"
    err_code = (data.get("error") or {}).get("code")
    print(f"[FB-DIRECT ERR] Rejected '{title}': {data}")
    if err_code in (4, 32, 368, 80001):
      return "rate_limited"
    return "error"
  except requests.RequestException as exc:
    print(f"[FB-DIRECT ERR] Network error for '{title}': {exc}")
    return "error"


def post_to_buffer_facebook(
    movie: Dict[str, Any], channel_id: str, scheduled_for: datetime
) -> bool:
  if not BUFFER_API_KEY or not channel_id:
    return False
  due_at_iso = scheduled_for.astimezone(timezone.utc).strftime(
      "%Y-%m-%dT%H:%M:%SZ"
  )
  base_caption = build_caption(movie, include_comment_note=False)
  text = f"{base_caption}\n\n{build_links_comment()}"
  mutation = """
    mutation CreateMoviePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            status
            dueAt
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """
  variables: Dict[str, Any] = {
      "input": {
          "text": text,
          "channelId": channel_id,
          "schedulingType": "automatic",
          "mode": "customScheduled",
          "dueAt": due_at_iso,
          "metadata": {"facebook": {"type": "post"}},
      }
  }
  if movie.get("poster_url"):
    variables["input"]["assets"] = [{"image": {"url": movie["poster_url"]}}]

  headers = {
      "Authorization": f"Bearer {BUFFER_API_KEY}",
      "Content-Type": "application/json",
  }
  try:
    response = requests.post(
        BUFFER_GRAPHQL_URL,
        headers=headers,
        json={"query": mutation, "variables": variables},
        timeout=REQUEST_TIMEOUT,
    )
    body = response.json()
    if body.get("errors"):
      print(
          f"[BUFFER-FB ERR] GraphQL errors for '{movie['title']}':"
          f" {body['errors']}"
      )
      return False
    result = (body.get("data") or {}).get("createPost") or {}
    if "post" in result and result["post"]:
      post_obj = result["post"]
      print(
          f"[BUFFER-FB OK] Scheduled '{movie['title']}' at {due_at_iso}"
          f" (ID: {post_obj.get('id')}, dueAt: {post_obj.get('dueAt')})"
      )
      return True
    print(
        f"[BUFFER-FB ERR] Failed '{movie['title']}':"
        f" {result.get('message', body)}"
    )
    return False
  except requests.RequestException as exc:
    print(f"[BUFFER-FB ERR] Network error for '{movie['title']}': {exc}")
    return False


# ==============================================================================
# Main Runner
# ==============================================================================
def run_daily_house_videos() -> None:
  html_path = Path(INDEX_HTML_FILE).resolve()
  if not html_path.exists():
    print(f"[FATAL] Missing HTML file at: {html_path}")
    sys.exit(1)

  music_path = Path(BG_MUSIC_FILE).resolve()
  if music_path.exists():
    print(f"[INFO] Using background audio track: {music_path.name}")
  else:
    print(
        f"[WARN] Background song '{BG_MUSIC_FILE}' not found; recording app/video"
        " audio only."
    )
    music_path = None

  if not FB_PAGE_ACCESS_TOKEN:
    print("[FATAL] Missing FB_PAGE_ACCESS_TOKEN environment variable.")
    sys.exit(1)

  seen_houses = load_house_history()
  published_count = 0
  stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

  with serve_directory(html_path.parent) as base_url:
    print(f"[INFO] Serving {html_path.name} from {base_url}")
    index_options = inspect_index_options(base_url, html_path.name)
    designs = generate_house_designs_from_index(
        index_options=index_options,
        count=DAILY_HOUSE_VIDEO_COUNT,
        seen_signatures=seen_houses,
    )
    print(
        f"[INFO] Prepared {len(designs)} distinct house builds from"
        f" {html_path.name}."
    )

    for idx, spec in enumerate(designs, 1):
      mp4_path = VIDEO_OUTPUT_DIR / f"house_build_{stamp}_{idx:02d}.mp4"
      print(
          f"[BUILD {idx}/{len(designs)}] {spec['type_label']} |"
          f" {spec['theme_name']} | {spec['floors']}F"
      )
      if not render_house_video(
          spec,
          base_url,
          html_path.name,
          mp4_path,
          index_options=index_options,
          music_path=music_path,
      ):
        continue

      status = post_video_to_facebook_direct(mp4_path, spec)
      if status == "ok":
        published_count += 1
        seen_houses.add(build_house_signature(spec))
        save_house_history(seen_houses)
      elif status == "rate_limited":
        print(
            "[WARN] Meta rate/policy limit hit; stopping video batch early."
        )
        break

      if idx < len(designs):
        time.sleep(POST_DELAY_SECONDS)

  print(f"[DONE] Published {published_count}/{len(designs)} 3D house videos.")


def main() -> None:
  run_daily_house_videos()

  if TOTAL_NEEDED > 0:
    if not TMDB_API_KEY or not FB_PAGE_ACCESS_TOKEN:
      print(
          "[FATAL] Missing TMDB_API_KEY or FB_PAGE_ACCESS_TOKEN for movie batch."
      )
      sys.exit(1)

    posted_ids = load_history()
    pool_ids: Set[int] = set(posted_ids)
    movie_pool: List[Dict[str, Any]] = []

    while len(movie_pool) < TOTAL_NEEDED:
      added_this_round = 0
      for genre_name, genre_id in GENRES.items():
        if len(movie_pool) >= TOTAL_NEEDED:
          break
        movie = fetch_category_movie(genre_name, genre_id, pool_ids)
        if movie:
          movie_pool.append(movie)
          pool_ids.add(movie["id"])
          added_this_round += 1
      if added_this_round == 0:
        break

    direct_fb_movies = movie_pool[:DIRECT_FB_COUNT]
    buffer_fb_movies = movie_pool[
        DIRECT_FB_COUNT : DIRECT_FB_COUNT + BUFFER_FB_COUNT
    ]

    fb_direct_ok = 0
    for movie in direct_fb_movies:
      status = post_to_facebook_direct(movie)
      if status == "ok":
        posted_ids.add(movie["id"])
        fb_direct_ok += 1
      elif status == "rate_limited":
        break
      time.sleep(POST_DELAY_SECONDS)

    buf_fb_ok = 0
    if BUFFER_API_KEY and BUFFER_FB_CHANNEL_ID and BUFFER_FB_COUNT > 0:
      base_time = datetime.now(timezone.utc) + timedelta(
          hours=BUFFER_START_DELAY_HOURS
      )
      for idx, movie in enumerate(buffer_fb_movies):
        slot_time = base_time + timedelta(hours=idx * BUFFER_INTERVAL_HOURS)
        if post_to_buffer_facebook(movie, BUFFER_FB_CHANNEL_ID, slot_time):
          posted_ids.add(movie["id"])
          buf_fb_ok += 1
        time.sleep(POST_DELAY_SECONDS)

    save_history(posted_ids)
    print(
        f"[MOVIES DONE] Direct FB: {fb_direct_ok}/{len(direct_fb_movies)} |"
        f" Buffer FB: {buf_fb_ok}/{len(buffer_fb_movies)}"
    )


if __name__ == "__main__":
  main()
