from datetime import datetime, timedelta, timezone
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import requests

# Configuration & Credentials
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

# Direct FB runs every 2 hours (12 runs/day * 12 posts = 144 posts/day)
# Buffer runs ONCE per UTC day (10 posts/day) -> ~154 total posts/day
DIRECT_FB_COUNT = 500
BUFFER_FB_COUNT = 10

BUFFER_START_DELAY_HOURS = 1
BUFFER_INTERVAL_HOURS = 1

REQUEST_TIMEOUT = 30
POST_DELAY_SECONDS = 8
MAX_ITEM_RETRIES = 5
RETRY_BACKOFF_SECONDS = 45
MAX_RUN_ATTEMPTS = 6
RUN_RETRY_WAIT_SECONDS = 180

# Official App Links & Platforms
FILM_BOX_TV_LINK = "https://drive.google.com/file/d/15YuI39ccXY4lznuBBGoi5NS_hPfBcvPQ/view?usp=sharing"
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

# Movie tags + #followers + Top 10 high-volume social media hashtags + extra hashtags
TOP_10_HASHTAGS: List[str] = [
    "#love",
    "#instagood",
    "#fashion",
    "#photooftheday",
    "#beautiful",
    "#art",
    "#photography",
    "#happy",
    "#nature",
    "#fitness",
]
EXTRA_HASHTAGS: List[str] = [
    "#seriesnetflix",
    "#SeriesFinale",
    "#seriesbl",
    "#seriestv",
    "#series2",
    "#séries",
    "#film_jp",
    "#filmmaking",
    "#filming",
    "#filmes",
    "#filme",
    "#supernatural",
    "#sheexplores",
    "#housedesignsdreamhome",
    "#housedesigners",
    "#housedesigninteriordecorating",
    "#housedesigninspiration",
    "#housedesignph",
    "#housedesigns",
    "#housedesignideas",
    "#housedesigning",
    "#FoundFootageFriday",
    "#housedesign",
    "#HouseDesignIndia",
    "#films",
    "#fypシ゚viralシ",
    "#fypシ",
    "#fb",
    "#trending",
    "#treandingreels",
]
BASE_HASHTAGS: str = (
    "#FilmBox #Movies #TrendingMovies #Cinema #MovieNight #followers "
    + " ".join(TOP_10_HASHTAGS)
    + " "
    + " ".join(EXTRA_HASHTAGS)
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

# Tracks whether Facebook's comment rate limit (368 / 1390008) has been reached
COMMENT_LIMIT_REACHED = False
BUFFER_DAILY_LIMIT_HIT = False


def load_history() -> Tuple[Set[int], str, int, Dict[str, int]]:
  """Returns (posted_movie_ids, buffer_last_run_date_utc, buffer_scheduled_count, genre_page_cursors)."""
  if not os.path.exists(HISTORY_FILE):
    return set(), "", 0, {}
  try:
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
      data = json.load(f)
      if isinstance(data, list):
        return set(data), "", 0, {}
      if isinstance(data, dict):
        posted_ids = set(data.get("posted_ids", []))
        last_buf_date = str(data.get("buffer_last_run_date", "")).strip()
        raw_buf_count = data.get("buffer_scheduled_count", 0)
        try:
          buf_count = max(0, int(raw_buf_count))
        except (TypeError, ValueError):
          buf_count = 0
        raw_pages = data.get("genre_pages", {})
        genre_pages = (
            {str(k): int(v) for k, v in raw_pages.items()}
            if isinstance(raw_pages, dict)
            else {}
        )
        return posted_ids, last_buf_date, buf_count, genre_pages
      return set(), "", 0, {}
  except (json.JSONDecodeError, OSError) as exc:
    print(f"[WARN] Could not read {HISTORY_FILE}, starting fresh: {exc}")
    return set(), "", 0, {}


def save_history(
    posted_ids: Set[int],
    buffer_last_run_date: str,
    buffer_scheduled_count: int,
    genre_pages: Dict[str, int],
) -> None:
  payload = {
      "buffer_last_run_date": buffer_last_run_date,
      "buffer_scheduled_count": max(0, int(buffer_scheduled_count)),
      "last_run_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
      "genre_pages": genre_pages,
      "posted_ids": sorted(posted_ids),
  }
  with open(HISTORY_FILE, "w", encoding="utf-8") as f:
    json.dump(payload, f, indent=2)


def fetch_movie_details(movie_id: int) -> Dict[str, Any]:
  url = f"https://api.themoviedb.org/3/movie/{movie_id}"
  for attempt in range(1, 4):
    try:
      response = requests.get(
          url, params={"api_key": TMDB_API_KEY}, timeout=REQUEST_TIMEOUT
      )
      if response.status_code == 200:
        return response.json()
      if response.status_code == 429:
        time.sleep(5 * attempt)
    except requests.RequestException as exc:
      print(
          f"[WARN] Failed fetching details for movie ID {movie_id}"
          f" (attempt {attempt}): {exc}"
      )
      time.sleep(2 * attempt)
  return {}


def fetch_category_movie(
    genre_name: str,
    genre_id: int,
    excluded_ids: Set[int],
    genre_pages: Dict[str, int],
) -> Optional[Dict[str, Any]]:
  start_page = max(1, genre_pages.get(genre_name, 1))
  for page in range(start_page, 501):
    url = "https://api.themoviedb.org/3/discover/movie"
    params = {
        "api_key": TMDB_API_KEY,
        "with_genres": genre_id,
        "sort_by": "popularity.desc",
        "page": page,
    }
    try:
      response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
      if response.status_code == 429:
        time.sleep(10)
        continue
      if response.status_code != 200:
        continue

      results = response.json().get("results", [])
      if not results:
        genre_pages[genre_name] = 1
        break

      for movie in results:
        movie_id = movie.get("id")
        if not movie_id or movie_id in excluded_ids:
          continue

        genre_pages[genre_name] = page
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

      genre_pages[genre_name] = page + 1
    except requests.RequestException as exc:
      print(f"[WARN] TMDB discover error ({genre_name}, page {page}): {exc}")
      time.sleep(3)

  return None


def build_other_apk_links_text() -> str:
  return (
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
      f"🚀 Install: {WATCH_EARN_LINK}"
  )


def build_other_links_comment() -> str:
  return (
      f"{build_other_apk_links_text()}\n\n"
      f"🌐 𝗕𝗟𝗢𝗚𝗚𝗘𝗥 𝗪𝗘𝗕𝗦𝗜𝗧𝗘:\n🔗 {BLOGGER_LINK}\n\n"
      f"📘 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗣𝗔𝗚𝗘:\n🔗 {FB_PAGE_LINK}\n\n"
      f"👥 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗚𝗥𝗢𝗨𝗣:\n🔗 {FB_GROUP_LINK}\n\n"
      f"📸 𝗜𝗡𝗦𝗧𝗔𝗚𝗥𝗔𝗠 (@FILMBOXSERIES):\n🔗 {INSTAGRAM_LINK}\n\n"
      f"💬 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗩𝗜𝗣 𝗖𝗢𝗠𝗠𝗨𝗡𝗜𝗧𝗬:\n🔗 {WHATSAPP_LINK}\n\n"
      f"📢 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗖𝗛𝗔𝗡𝗡𝗘𝗟:\n🔗 {WHATSAPP_CHANNEL_LINK}\n\n"
      f"☕ 𝗦𝗨𝗣𝗣𝗢𝗥𝗧 𝗩𝗜𝗔 𝗣𝗔𝗬𝗣𝗔𝗟:\n🔗 {PAYPAL_LINK}"
  )


def build_film_box_text() -> str:
  return (
      "📲 𝗙𝗜𝗟𝗠 𝗕𝗢𝗫:\n"
      "🎬 Watch movies and series on the go with the official FILM BOX Android"
      " app—smooth streaming, quick browsing, and instant entertainment"
      " anytime.\n"
      f"🚀 Install: {FILM_BOX_LINK}"
  )


def build_film_box_tv_text() -> str:
  return (
      "📺 𝗙𝗜𝗟𝗠 𝗕𝗢𝗫 𝗧𝗩 - 𝗟𝗜𝗩𝗘 𝗧𝗩, 𝗙𝗢𝗢𝗧𝗕𝗔𝗟𝗟 & 𝗪𝗢𝗥𝗟𝗗 𝗥𝗔𝗗𝗜𝗢:\n"
      "🌍 Experience unlimited global entertainment in one powerful app!"
      " Watch thousands of live international TV channels, catch every major"
      " live football match and tournament in real time, and tune in to tens"
      " of thousands of live radio stations from every corner of the world—all"
      " with crystal-clear streaming, fast channel switching, and instant"
      " access anytime, anywhere.\n"
      f"🚀 Install: {FILM_BOX_TV_LINK}"
  )


def build_post_links_block() -> str:
  """On-post links: ONLY APK links, Blogger, and WhatsApp links (Film Box & Film Box TV first)."""
  blogger_and_whatsapp = (
      f"🌐 𝗕𝗟𝗢𝗚𝗚𝗘𝗥 𝗪𝗘𝗕𝗦𝗜𝗧𝗘:\n🔗 {BLOGGER_LINK}\n\n"
      f"💬 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗩𝗜𝗣 𝗖𝗢𝗠𝗠𝗨𝗡𝗜𝗧𝗬:\n🔗 {WHATSAPP_LINK}\n\n"
      f"📢 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗖𝗛𝗔𝗡𝗡𝗘𝗟:\n🔗 {WHATSAPP_CHANNEL_LINK}"
  )
  return "\n\n".join([
      build_film_box_text(),
      build_film_box_tv_text(),
      build_other_apk_links_text(),
      blogger_and_whatsapp,
  ])


def build_comment_sequence() -> List[Tuple[str, str]]:
  """Comment sequence: Other links first, then Film Box and Film Box TV last."""
  return [
      ("Comment 1 (Other Apps & Links)", build_other_links_comment()),
      ("Comment 2 (Film Box)", build_film_box_text()),
      ("Comment 3 (Film Box TV)", build_film_box_tv_text()),
  ]


def build_caption(
    movie: Dict[str, Any],
    include_comment_note: bool = True,
    inline_links: bool = False,
) -> str:
  runtime_str = f"{movie['runtime']} mins" if movie["runtime"] else "Feature Film"
  tagline_str = f'"{movie["tagline"]}"\n\n' if movie["tagline"] else ""
  if inline_links:
    comment_line = ""
    links_suffix = f"\n\n{build_post_links_block()}"
  else:
    comment_line = (
        "👇 Official app install links & community channels are in the comments"
        " below!\n\n"
        if include_comment_note
        else ""
    )
    links_suffix = ""

  return (
      f"🎬 {movie['title']}\n"
      f"{tagline_str}"
      f"📅 Release: {movie['release_date']} | ⭐ Rating:"
      f" {movie['vote_average']}/10 ({movie['vote_count']} votes)\n"
      f"⏱️ Runtime: {runtime_str} | 🎭 Genres: {movie['genres']}\n\n"
      f"📖 𝗦𝗧𝗢𝗥𝗬 𝗢𝗩𝗘𝗥𝗩𝗜𝗘𝗪:\n{movie['overview']}\n\n"
      "🍿 Stream thousands of movies in full HD on FILM BOX!\n"
      f"{comment_line}"
      f"{links_suffix}"
      f"\n\n{BASE_HASHTAGS}"
  )


def is_comment_rate_limit(data: Dict[str, Any]) -> bool:
  err = data.get("error") or {}
  code = err.get("code")
  subcode = err.get("error_subcode")
  msg = str(err.get("message", "")).lower()
  return (
      code == 368
      or subcode == 1390008
      or "limit how often you can post, comment" in msg
  )


def attach_links_to_post(
    post_id: str, movie: Dict[str, Any], has_photo: bool = False
) -> bool:
  """Updates the post with APK, WhatsApp, and Blogger links when commenting fails."""
  global COMMENT_LIMIT_REACHED
  url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{post_id}"
  updated_text = build_caption(
      movie, include_comment_note=False, inline_links=True
  )
  payload = {
      "message": updated_text,
      "access_token": FB_PAGE_ACCESS_TOKEN,
  }
  for attempt in range(1, 4):
    try:
      response = requests.post(url, data=payload, timeout=REQUEST_TIMEOUT)
      body = response.json()
      if response.ok:
        print(
            f"  [OK] Comment failed — APK, WhatsApp & Blogger links added to"
            f" post {post_id}"
        )
        return True
      if is_comment_rate_limit(body):
        COMMENT_LIMIT_REACHED = True
        print(
            f"  [LIMIT] Facebook rate limit hit while updating post {post_id};"
            " skipping further post edits."
        )
        return False
      print(
          f"  [WARN] Failed adding links to post {post_id}"
          f" (attempt {attempt}): {body}"
      )
    except requests.RequestException as exc:
      print(
          f"  [WARN] Error adding links to post {post_id}"
          f" (attempt {attempt}): {exc}"
      )
    time.sleep(5 * attempt)
  return False


def post_single_comment(
    post_id: str, message: str, label: str
) -> Tuple[bool, bool]:
  """Returns (success, comment_limit_reached)."""
  global COMMENT_LIMIT_REACHED
  url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{post_id}/comments"
  payload = {
      "message": message,
      "access_token": FB_PAGE_ACCESS_TOKEN,
  }
  for attempt in range(1, 4):
    try:
      response = requests.post(url, data=payload, timeout=REQUEST_TIMEOUT)
      if response.ok:
        print(f"  [OK] {label} comment added to post {post_id}")
        return True, False

      body = response.json()
      if is_comment_rate_limit(body):
        COMMENT_LIMIT_REACHED = True
        print(
            f"  [LIMIT] Facebook comment limit hit on {label} for {post_id}:"
            f" {body.get('error', {}).get('message', body)}"
        )
        return False, True

      print(
          f"  [WARN] {label} comment attempt {attempt} failed for {post_id}:"
          f" {body}"
      )
    except requests.RequestException as exc:
      print(
          f"  [WARN] {label} comment request error attempt {attempt} for"
          f" {post_id}: {exc}"
      )
    time.sleep(5 * attempt)
  return False, False


def post_links_comments(post_id: str) -> Tuple[bool, bool]:
  """Attempts the 3 comments. Returns (any_failed, rate_limited)."""
  comments = build_comment_sequence()
  for idx, (label, text) in enumerate(comments):
    if idx > 0:
      time.sleep(2)
    ok, rate_limited = post_single_comment(post_id, text, label)
    if rate_limited:
      return True, True
    if not ok:
      print(f"  [WARN] {label} failed on {post_id}; switching to post fallback.")
      return True, False
  return False, False


def post_to_facebook_direct(movie: Dict[str, Any]) -> str:
  """Put links directly on the post when comment limit is reached; otherwise try comments first."""
  global COMMENT_LIMIT_REACHED
  title = movie["title"]
  poster_url = movie["poster_url"]
  has_photo = bool(poster_url)
  put_links_on_post = COMMENT_LIMIT_REACHED
  caption = build_caption(
      movie,
      include_comment_note=not put_links_on_post,
      inline_links=put_links_on_post,
  )

  if has_photo:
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

  for attempt in range(1, MAX_ITEM_RETRIES + 1):
    try:
      response = requests.post(endpoint, data=payload, timeout=REQUEST_TIMEOUT)
      data = response.json()
      if response.ok:
        target_post_id = data.get("post_id") or data.get("id")
        print(f"[FB-DIRECT OK] Published '{title}' (Post ID: {target_post_id})")
        if target_post_id and not put_links_on_post:
          time.sleep(2)
          comment_failed, rate_limited = post_links_comments(target_post_id)
          if comment_failed and not rate_limited:
            attach_links_to_post(target_post_id, movie, has_photo)
        return "ok"

      err_obj = data.get("error") or {}
      err_code = err_obj.get("code")
      print(
          f"[FB-DIRECT ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} rejected"
          f" '{title}': {data}"
      )

      # 368 = temporary policy/spam block on post creation; pause longer before retrying
      if err_code == 368:
        if attempt < MAX_ITEM_RETRIES:
          print("[WAIT] Meta 368 temporary block; waiting 120s to retry...")
          time.sleep(120)
          continue
        return "spam_blocked"

      # 190 = invalid/expired token (cannot recover by retrying)
      if err_code == 190:
        print("[FATAL] FB_PAGE_ACCESS_TOKEN is invalid or expired.")
        sys.exit(1)

    except requests.RequestException as exc:
      print(
          f"[FB-DIRECT ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} network error"
          f" for '{title}': {exc}"
      )

    if attempt < MAX_ITEM_RETRIES:
      wait_s = RETRY_BACKOFF_SECONDS * attempt
      print(f"[RETRY] Waiting {wait_s}s before retrying '{title}'...")
      time.sleep(wait_s)

  return "error"


def count_buffer_posts_today(channel_id: str, today_utc: str) -> Optional[int]:
  """Returns how many Buffer posts are already scheduled/queued for today_utc, or None if check fails."""
  if not BUFFER_API_KEY or not channel_id:
    return None

  query = """
    query ChannelPosts($input: PostsInput!) {
      posts(input: $input) {
        edges {
          node {
            id
            status
            dueAt
          }
        }
      }
    }
    """
  variables = {
      "input": {
          "channelId": channel_id,
          "filter": {"status": ["scheduled", "draft"]},
          "first": 50,
      }
  }
  headers = {
      "Authorization": f"Bearer {BUFFER_API_KEY}",
      "Content-Type": "application/json",
  }
  try:
    resp = requests.post(
        BUFFER_GRAPHQL_URL,
        headers=headers,
        json={"query": query, "variables": variables},
        timeout=REQUEST_TIMEOUT,
    )
    if not resp.ok:
      return None
    data = resp.json()
    if data.get("errors"):
      return None
    edges = (((data.get("data") or {}).get("posts") or {}).get("edges")) or []
    count = 0
    for edge in edges:
      node = (edge or {}).get("node") or {}
      due_at = str(node.get("dueAt") or "")
      if due_at.startswith(today_utc):
        count += 1
    return count
  except requests.RequestException:
    return None


def post_to_buffer_facebook(
    movie: Dict[str, Any], channel_id: str, scheduled_for: datetime
) -> bool:
  global BUFFER_DAILY_LIMIT_HIT
  if not BUFFER_API_KEY or not channel_id or BUFFER_DAILY_LIMIT_HIT:
    return False

  due_at_iso = scheduled_for.astimezone(timezone.utc).strftime(
      "%Y-%m-%dT%H:%M:%SZ"
  )
  text = build_caption(movie, include_comment_note=False, inline_links=True)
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
          "metadata": {
              "facebook": {
                  "type": "post",
              }
          },
      }
  }
  if movie.get("poster_url"):
    variables["input"]["assets"] = [{"image": {"url": movie["poster_url"]}}]

  headers = {
      "Authorization": f"Bearer {BUFFER_API_KEY}",
      "Content-Type": "application/json",
  }

  for attempt in range(1, MAX_ITEM_RETRIES + 1):
    try:
      response = requests.post(
          BUFFER_GRAPHQL_URL,
          headers=headers,
          json={"query": mutation, "variables": variables},
          timeout=REQUEST_TIMEOUT,
      )
      body = response.json()
      if body.get("errors"):
        err_str = str(body["errors"])
        print(
            f"[BUFFER-FB ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} GraphQL"
            f" errors for '{movie['title']}': {err_str}"
        )
        if "limit" in err_str.lower() or "queue" in err_str.lower():
          BUFFER_DAILY_LIMIT_HIT = True
          return False
      else:
        result = (body.get("data") or {}).get("createPost") or {}
        if "post" in result and result["post"]:
          post_obj = result["post"]
          print(
              f"[BUFFER-FB OK] Scheduled '{movie['title']}' at {due_at_iso}"
              f" (ID: {post_obj.get('id')}, dueAt: {post_obj.get('dueAt')})"
          )
          return True
        msg = str(result.get("message", body))
        print(
            f"[BUFFER-FB ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} failed"
            f" '{movie['title']}': {msg}"
        )
        if "limit" in msg.lower() or "queue" in msg.lower():
          BUFFER_DAILY_LIMIT_HIT = True
          return False
    except requests.RequestException as exc:
      print(
          f"[BUFFER-FB ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} network error"
          f" for '{movie['title']}': {exc}"
      )

    if attempt < MAX_ITEM_RETRIES:
      wait_s = RETRY_BACKOFF_SECONDS * attempt
      print(
          f"[RETRY] Waiting {wait_s}s before retrying Buffer post"
          f" '{movie['title']}'..."
      )
      time.sleep(wait_s)

  return False


def main() -> None:
  global BUFFER_DAILY_LIMIT_HIT

  if not TMDB_API_KEY or not FB_PAGE_ACCESS_TOKEN:
    print(
        "[FATAL] Missing required environment variables: TMDB_API_KEY or"
        " FB_PAGE_ACCESS_TOKEN."
    )
    sys.exit(1)

  posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages = (
      load_history()
  )
  today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")

  if last_buffer_date != today_utc:
    buffer_scheduled_today = 0
    last_buffer_date = today_utc

  buffer_configured = (
      bool(BUFFER_API_KEY and BUFFER_FB_CHANNEL_ID) and BUFFER_FB_COUNT > 0
  )
  if buffer_configured:
    live_buf_count = count_buffer_posts_today(BUFFER_FB_CHANNEL_ID, today_utc)
    if live_buf_count is not None:
      buffer_scheduled_today = max(buffer_scheduled_today, live_buf_count)
      save_history(
          posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages
      )
      if buffer_scheduled_today >= BUFFER_FB_COUNT:
        BUFFER_DAILY_LIMIT_HIT = True
        print(
            f"[INFO] Confirmed {buffer_scheduled_today}/{BUFFER_FB_COUNT} Buffer"
            f" posts already queued for {today_utc}; skipping Buffer."
        )

  # Buffer runs ONCE per UTC day (10 posts); Direct FB runs on EVERY trigger
  run_buffer_today = (
      buffer_configured
      and buffer_scheduled_today < BUFFER_FB_COUNT
      and not BUFFER_DAILY_LIMIT_HIT
  )
  buffer_target_count = (
      max(0, BUFFER_FB_COUNT - buffer_scheduled_today)
      if run_buffer_today
      else 0
  )

  fb_direct_ok = 0
  buf_fb_ok = 0

  for run_attempt in range(1, MAX_RUN_ATTEMPTS + 1):
    remaining_direct = max(0, DIRECT_FB_COUNT - fb_direct_ok)
    remaining_buffer = (
        0
        if BUFFER_DAILY_LIMIT_HIT
        else max(0, buffer_target_count - buf_fb_ok)
    )
    total_needed = remaining_direct + remaining_buffer

    if total_needed == 0:
      break

    print(
        f"[RUN {run_attempt}/{MAX_RUN_ATTEMPTS}] Need {remaining_direct} Direct"
        f" FB and {remaining_buffer} Buffer FB posts"
        f" (Buffer today: {buffer_scheduled_today}/{BUFFER_FB_COUNT} on"
        f" {today_utc})."
    )

    pool_ids: Set[int] = set(posted_ids)
    movie_pool: List[Dict[str, Any]] = []

    while len(movie_pool) < total_needed:
      added_this_round = 0
      for genre_name, genre_id in GENRES.items():
        if len(movie_pool) >= total_needed:
          break
        movie = fetch_category_movie(
            genre_name, genre_id, pool_ids, genre_pages
        )
        if movie:
          movie_pool.append(movie)
          pool_ids.add(movie["id"])
          added_this_round += 1
      if added_this_round == 0:
        break

    direct_batch = movie_pool[:remaining_direct]
    buffer_batch = movie_pool[
        remaining_direct : remaining_direct + remaining_buffer
    ]

    for movie in direct_batch:
      status = post_to_facebook_direct(movie)
      if status == "ok":
        posted_ids.add(movie["id"])
        fb_direct_ok += 1
        save_history(
            posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages
        )
      elif status == "spam_blocked":
        print("[WARN] Meta spam block persisted; pausing this run attempt.")
        break
      time.sleep(POST_DELAY_SECONDS)

    if run_buffer_today and buffer_batch and not BUFFER_DAILY_LIMIT_HIT:
      base_time = datetime.now(timezone.utc) + timedelta(
          hours=BUFFER_START_DELAY_HOURS
      )
      for idx, movie in enumerate(buffer_batch):
        if (
            BUFFER_DAILY_LIMIT_HIT
            or buffer_scheduled_today >= BUFFER_FB_COUNT
        ):
          BUFFER_DAILY_LIMIT_HIT = True
          break
        slot_time = base_time + timedelta(
            hours=(buffer_scheduled_today + idx) * BUFFER_INTERVAL_HOURS
        )
        if post_to_buffer_facebook(movie, BUFFER_FB_CHANNEL_ID, slot_time):
          posted_ids.add(movie["id"])
          buf_fb_ok += 1
          buffer_scheduled_today += 1
          if buffer_scheduled_today >= BUFFER_FB_COUNT:
            BUFFER_DAILY_LIMIT_HIT = True
          save_history(
              posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages
          )
        time.sleep(POST_DELAY_SECONDS)

    if fb_direct_ok >= DIRECT_FB_COUNT and (
        buf_fb_ok >= buffer_target_count or BUFFER_DAILY_LIMIT_HIT
    ):
      break

    if run_attempt < MAX_RUN_ATTEMPTS:
      print(
          f"[WAIT] Batch incomplete ({fb_direct_ok}/{DIRECT_FB_COUNT} Direct,"
          f" {buf_fb_ok}/{buffer_target_count} Buffer). Waiting"
          f" {RUN_RETRY_WAIT_SECONDS}s before next attempt..."
      )
      time.sleep(RUN_RETRY_WAIT_SECONDS)

  if not run_buffer_today:
    if buffer_scheduled_today >= BUFFER_FB_COUNT:
      print(
          f"[INFO] Buffer Facebook batch skipped (already scheduled"
          f" {buffer_scheduled_today}/{BUFFER_FB_COUNT} posts today on"
          f" {today_utc})."
      )
    else:
      print(
          "[INFO] Buffer Facebook batch skipped (missing BUFFER_API_KEY or"
          " BUFFER_CHANNEL_IDS)."
      )

  save_history(
      posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages
  )
  print(
      f"[DONE] Direct FB: {fb_direct_ok}/{DIRECT_FB_COUNT} | "
      f"Buffer FB this run: {buf_fb_ok} | "
      f"Buffer FB today: {buffer_scheduled_today}/{BUFFER_FB_COUNT}"
  )

  # Exit non-zero if nothing posted so GitHub Actions retry loop triggers
  if fb_direct_ok == 0 and buf_fb_ok == 0:
    sys.exit(1)


if __name__ == "__main__":
  main()
