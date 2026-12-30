from datetime import datetime, timedelta, timezone
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import requests

# Force unbuffered stdout in CI/GitHub Actions so logs appear immediately
try:
  sys.stdout.reconfigure(line_buffering=True)
  sys.stderr.reconfigure(line_buffering=True)
except Exception:
  pass

# Configuration & Credentials
TMDB_API_KEY = os.getenv("TMDB_API_KEY")
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "1544855625380900")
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

GRAPH_API_VERSION = "v27.0"
BUFFER_GRAPHQL_URL = "https://api.buffer.com"
HISTORY_FILE = "posted_movies.json"

# 20 movie posts per trigger (every 2 hours)
DIRECT_FB_COUNT = int(os.getenv("DIRECT_FB_COUNT", "20"))
BUFFER_FB_COUNT = 0

# Dedicated multi-image app posts on every run
POST_APPS_EACH_RUN = os.getenv("POST_APPS_EACH_RUN", "true").lower() == "true"
ASSETS_BASE_URL = os.getenv(
    "ASSETS_BASE_URL",
    "https://raw.githubusercontent.com/AmazonAssociates/facebook/main",
).rstrip("/")

BUFFER_START_DELAY_HOURS = 1
BUFFER_INTERVAL_HOURS = 1

REQUEST_TIMEOUT = 15
POST_DELAY_SECONDS = 2
MAX_ITEM_RETRIES = 2
RETRY_BACKOFF_SECONDS = 10
MAX_RUN_ATTEMPTS = 1
RUN_RETRY_WAIT_SECONDS = 15

# Official Links
FILM_BOX_TV_LINK = "https://drive.google.com/file/d/15YuI39ccXY4lznuBBGoi5NS_hPfBcvPQ/view?usp=sharing"
FILM_BOX_LINK = "https://drive.google.com/file/d/1eNO6ClWqPI0ePXBOdURvJ8j4WHaPb9TN/view?usp=sharing"
MOVIE_ONE_APP_LINK = "https://drive.google.com/file/d/1xb7cPkyD5LM76vZ_bIiR8kssZOECgw50/view?usp=sharing"
SHELF_SORT_LINK = "https://drive.google.com/file/d/1nM02IkAQLLxzpiWlxg-qqOFhQrFsbIrq/view?usp=sharing"
WOODSLIDE_PUZZLE_LINK = "https://drive.google.com/file/d/1hAD42WUxKGa-JFKp7xVw95GiL3m5oNDw/view?usp=sharing"
MEGA_MART_SORT_LINK = "https://drive.google.com/file/d/1kGV2DVJi9TqSXQ6TaficLgYUXZGTUh1i/view?usp=sharing"
GAPSHOT_LINK = "https://drive.google.com/file/d/1WIEQK3BtNQLUCQESC6xGO7wMSLDy3vzf/view?usp=sharing"
BUGGY_RUN_LINK = "https://drive.google.com/file/d/1Ov1YeII1U9rU3klanC9zrW9F5XpG21qe/view?usp=drive_link"

FB_GROUP_LINK = os.getenv(
    "FB_GROUP_LINK", "https://www.facebook.com/share/g/19zsQAbGu7/"
)
WHATSAPP_LINK = (
    "https://chat.whatsapp.com/L02vNHjowvW83MLbJVqIwC?s=cl&p=a&mlu=4&ilr=4"
)
BLOGGER_LINK = "https://filmboxproductions.blogspot.com"

# Top 10 trending/high-volume hashtags (mix of reach + movie niche)
TOP_10_HASHTAGS: List[str] = [
    "#viral",
    "#trending",
    "#explore",
    "#explorepage",
    "#reels",
    "#video",
    "#Movies",
    "#TrendingMovies",
    "#Cinema",
    "#FilmBox",
]
BASE_HASHTAGS: str = " ".join(TOP_10_HASHTAGS)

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


def asset_url(filename: str) -> str:
  return f"{ASSETS_BASE_URL}/{filename}"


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
  for attempt in range(1, 3):
    try:
      response = requests.get(
          url, params={"api_key": TMDB_API_KEY}, timeout=REQUEST_TIMEOUT
      )
      if response.status_code == 200:
        return response.json()
      if response.status_code == 429:
        time.sleep(2 * attempt)
    except requests.RequestException as exc:
      print(
          f"[WARN] Failed fetching details for movie ID {movie_id}"
          f" (attempt {attempt}): {exc}"
      )
      time.sleep(1)
  return {}


def fetch_category_movie(
    genre_name: str,
    genre_id: int,
    excluded_ids: Set[int],
    genre_pages: Dict[str, int],
) -> Optional[Dict[str, Any]]:
  start_page = max(1, genre_pages.get(genre_name, 1))
  max_page = min(500, start_page + 15)
  for page in range(start_page, max_page + 1):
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
        print(f"[TMDB] 429 rate limit on {genre_name} page {page}; sleeping 4s")
        time.sleep(4)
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
      time.sleep(1)

  return None


def build_buggy_run_text() -> str:
  return (
      "🏎️ 𝗕𝗨𝗚𝗚𝗬 𝗥𝗨𝗡 - 𝟯𝗗 𝗢𝗙𝗙-𝗥𝗢𝗔𝗗 𝗔𝗖𝗧𝗜𝗢𝗡 𝗚𝗔𝗠𝗘:\n"
      "🌿 Race across dynamic 3D terrain in full-screen landscape with smooth"
      " drag/tap controls, weather shifts, and 30-minute free trial play"
      " (full unlock available).\n"
      f"🚀 Install Buggy Run: {BUGGY_RUN_LINK}"
  )


def build_shelf_sort_text() -> str:
  return (
      "🛒 𝗦𝗛𝗘𝗟𝗙 𝗦𝗢𝗥𝗧 - 𝗦𝗔𝗧𝗜𝗦𝗙𝗬𝗜𝗡𝗚 𝗣𝗨𝗭𝗭𝗟𝗘 𝗚𝗔𝗠𝗘:\n"
      "🧩 Match, organize, and clear colorful items across packed shelves!"
      " Smooth controls, relaxing gameplay, and addictive levels built to test"
      " your speed and focus.\n"
      f"🚀 Install Shelf Sort: {SHELF_SORT_LINK}"
  )


def build_woodslide_puzzle_text() -> str:
  return (
      "🪵 𝗪𝗢𝗢𝗗𝗦𝗟𝗜𝗗𝗘 𝗣𝗨𝗭𝗭𝗟𝗘 - 𝗖𝗟𝗔𝗦𝗦𝗜𝗖 𝗕𝗟𝗢𝗖𝗞 𝗖𝗛𝗔𝗟𝗟𝗘𝗡𝗚𝗘:\n"
      "🧠 Slide wooden blocks, clear complete rows, and sharpen your mind with"
      " clean visuals and rewarding combos—perfect for quick offline breaks or"
      " long puzzle sessions.\n"
      f"🚀 Install Woodslide Puzzle: {WOODSLIDE_PUZZLE_LINK}"
  )


def build_mega_mart_sort_text() -> str:
  return (
      "🏪 𝗠𝗘𝗚𝗔 𝗠𝗔𝗥𝗧 𝗦𝗢𝗥𝗧 - 𝗦𝗨𝗣𝗘𝗥𝗠𝗔𝗥𝗞𝗘𝗧 𝗦𝗢𝗥𝗧𝗜𝗡𝗚 𝗙𝗨𝗡:\n"
      "🛍️ Sort snacks, drinks, and everyday goods into matching sets before the"
      " clock runs out! Fast, vibrant, and packed with fun levels to beat.\n"
      f"🚀 Install Mega Mart Sort: {MEGA_MART_SORT_LINK}"
  )


def build_gapshot_text() -> str:
  return (
      "🏹 𝗚𝗔𝗣𝗦𝗛𝗢𝗧 - 𝗣𝗥𝗘𝗖𝗜𝗦𝗜𝗢𝗡 𝗔𝗥𝗖𝗛𝗘𝗥𝗬 𝗣𝗨𝗭𝗭𝗟𝗘:\n"
      "🎯 Time your shot, fire through rotating wooden rings, and hit the"
      " glowing target without colliding with stuck arrows! Simple to play,"
      " thrilling to master.\n"
      f"🚀 Install GapShot: {GAPSHOT_LINK}"
  )


def build_film_box_text() -> str:
  return (
      "📲 𝗙𝗜𝗟𝗠 𝗕𝗢𝗫:\n"
      "🎬 Watch movies and series on the go with the official FILM BOX Android"
      " app—smooth streaming, quick browsing, and instant entertainment"
      " anytime.\n"
      f"🚀 Install Film Box: {FILM_BOX_LINK}"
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
      f"🚀 Install Film Box TV: {FILM_BOX_TV_LINK}"
  )


def build_movie_one_app_text() -> str:
  return (
      "🌍 𝗠𝗢𝗩𝗜𝗘 𝗢𝗡𝗘 𝗔𝗣𝗣 - 𝗟𝗜𝗩𝗘 𝗧𝗩, 𝗥𝗔𝗗𝗜𝗢, 𝗠𝗢𝗩𝗜𝗘𝗦 & 𝟯𝗗 𝗠𝗔𝗣𝗦:\n"
      "📺 Watch 6,489+ live TV channels from every country worldwide—News,"
      " Kids, Religious, Education, Business, Culture, Science, Weather,"
      " Parliament, Music, Travel, Cooking, Lifestyle, Outdoor, Cars, Family,"
      " Shopping & more! Includes Movies, global Radio, Favourites, Data Saver,"
      " and custom M3U playlist uploads.\n"
      "🗺️ Explore the Earth on interactive 3D & Satellite maps: ✨ Teleport to"
      " any city, track 🛰️ live satellites & Starlink, 🧑‍🚀 Space Station,"
      " ✈️ live aircraft, 🚁 Drone mode & 📻 Radio on the map!\n"
      f"🚀 Install MOVIE ONE APP: {MOVIE_ONE_APP_LINK}"
  )


def build_community_links_text() -> str:
  return (
      f"🌐 𝗕𝗟𝗢𝗚𝗚𝗘𝗥 𝗪𝗘𝗕𝗦𝗜𝗧𝗘:\n🔗 {BLOGGER_LINK}\n\n"
      f"👥 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗚𝗥𝗢𝗨𝗣:\n🔗 {FB_GROUP_LINK}\n\n"
      f"💬 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗩𝗜𝗣 𝗖𝗢𝗠𝗠𝗨𝗡𝗜𝗧𝗬:\n🔗 {WHATSAPP_LINK}"
  )


def get_app_posts() -> List[Dict[str, Any]]:
  """Dedicated app posts with all screenshot filenames (served from ASSETS_BASE_URL)."""
  return [
      {
          "name": "Buggy Run",
          "text": build_buggy_run_text(),
          "images": [
              "buggy.png",
              "buggy1.png",
              "buggy2.png",
              "buggy3.png",
              "byggy4.png",
          ],
          "hashtags": (
              "#BuggyRun #RacingGame #3DGame #AndroidGames #MobileGaming"
              " #viral #trending"
          ),
      },
      {
          "name": "GapShot",
          "text": build_gapshot_text(),
          "images": ["shot.png", "shot1.png", "shot2.png"],
          "hashtags": (
              "#GapShot #ArcheryGame #PuzzleGame #AndroidGames #MobileGaming"
              " #viral #trending"
          ),
      },
      {
          "name": "Shelf Sort",
          "text": build_shelf_sort_text(),
          "images": ["sh1.png", "sh2.png"],
          "hashtags": (
              "#ShelfSort #PuzzleGame #AndroidGames #MobileGaming #viral"
              " #trending"
          ),
      },
      {
          "name": "MOVIE ONE APP",
          "text": build_movie_one_app_text(),
          "images": ["move1.png", "move2.png", "move3.png"],
          "hashtags": (
              "#MovieOne #LiveTV #Movies #WorldRadio #AndroidApp #viral"
              " #trending"
          ),
      },
      {
          "name": "Film Box TV",
          "text": build_film_box_tv_text(),
          "images": ["tv1.png", "tv2.png", "tv3.png"],
          "hashtags": (
              "#FilmBoxTV #LiveFootball #LiveTV #WorldRadio #AndroidApp #viral"
              " #trending"
          ),
      },
      {
          "name": "Woodslide Puzzle",
          "text": build_woodslide_puzzle_text(),
          "images": ["wood1.png", "wood2.png", "wood3.png"],
          "hashtags": (
              "#WoodslidePuzzle #BlockPuzzle #OfflineGames #AndroidGames #viral"
              " #trending"
          ),
      },
      {
          "name": "Mega Mart Sort",
          "text": build_mega_mart_sort_text(),
          "images": ["mega1.png", "mega2.png", "mega3.png", "mega4.png"],
          "hashtags": (
              "#MegaMartSort #SortingGame #PuzzleGame #AndroidGames #viral"
              " #trending"
          ),
      },
      {
          "name": "Film Box",
          "text": build_film_box_text(),
          "images": ["tv1.png", "tv2.png", "tv3.png"],
          "hashtags": (
              "#FilmBox #Movies #Streaming #MovieNight #AndroidApp #viral"
              " #trending"
          ),
      },
  ]


def get_app_groups() -> List[Dict[str, Any]]:
  """3 groups that pair media/TV apps with games so every movie post stays relevant."""
  return [
      {
          "promo_line": (
              "🍿 Watch on Film Box or race in Buggy Run & GapShot!"
          ),
          "apps": [
              ("Film Box", build_film_box_text()),
              ("Buggy Run", build_buggy_run_text()),
              ("GapShot", build_gapshot_text()),
              ("Shelf Sort", build_shelf_sort_text()),
          ],
      },
      {
          "promo_line": (
              "📺 Catch live TV & football on Film Box TV or test your focus"
              " with Woodslide Puzzle!"
          ),
          "apps": [
              ("Film Box TV", build_film_box_tv_text()),
              ("Woodslide Puzzle", build_woodslide_puzzle_text()),
          ],
      },
      {
          "promo_line": (
              "🌍 Explore MOVIE ONE APP or sort shelves in Mega Mart Sort —"
              " featured downloads on this post!"
          ),
          "apps": [
              ("MOVIE ONE APP", build_movie_one_app_text()),
              ("Mega Mart Sort", build_mega_mart_sort_text()),
          ],
      },
  ]


def build_post_links_block(group_idx: int) -> str:
  """On-post fallback links for the assigned app group + community links."""
  groups = get_app_groups()
  selected = groups[group_idx % len(groups)]["apps"]
  return "\n\n".join(
      [text for _, text in selected] + [build_community_links_text()]
  )


def build_comment_sequence(group_idx: int) -> List[Tuple[str, str]]:
  """Comments for the assigned app group + community links."""
  groups = get_app_groups()
  selected = groups[group_idx % len(groups)]["apps"]
  comments = [(
      "Comment 1 (Blogger, FB Group & WhatsApp)",
      build_community_links_text(),
  )]
  for i, (app_name, app_text) in enumerate(selected, start=2):
    comments.append((f"Comment {i} ({app_name})", app_text))
  return comments


def build_caption(
    movie: Dict[str, Any],
    include_comment_note: bool = True,
    inline_links: bool = False,
    group_idx: int = 0,
) -> str:
  groups = get_app_groups()
  group = groups[group_idx % len(groups)]
  app_names = ", ".join(name for name, _ in group["apps"])
  promo_line = group["promo_line"]

  runtime_str = f"{movie['runtime']} mins" if movie["runtime"] else "Feature Film"
  tagline_str = f'"{movie["tagline"]}"\n\n' if movie["tagline"] else ""

  if inline_links:
    comment_line = ""
    links_suffix = f"\n\n{build_post_links_block(group_idx)}"
  else:
    comment_line = (
        f"👇 Download links for {app_names} + Blogger, Facebook Group &"
        " WhatsApp are in the comments below!\n\n"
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
      f"{promo_line}\n"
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
    post_id: str,
    movie: Dict[str, Any],
    has_photo: bool = False,
    group_idx: int = 0,
) -> bool:
  """Updates the post with the assigned app group + community links when commenting fails."""
  url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{post_id}"
  updated_text = build_caption(
      movie,
      include_comment_note=False,
      inline_links=True,
      group_idx=group_idx,
  )
  payload = {
      "message": updated_text,
      "access_token": FB_PAGE_ACCESS_TOKEN,
  }
  for attempt in range(1, 3):
    try:
      response = requests.post(url, data=payload, timeout=REQUEST_TIMEOUT)
      body = response.json()
      if response.ok:
        print(
            f"  [OK] Comment limit/failure — group {group_idx % 3 + 1} app &"
            f" community links added to post {post_id}"
        )
        return True
      if is_comment_rate_limit(body):
        print(
            f"  [WARN] Post edit rate-limited on {post_id}; future posts will"
            " include links inline."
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
    time.sleep(2 * attempt)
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
  for attempt in range(1, 3):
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
    time.sleep(2 * attempt)
  return False, False


def post_links_comments(post_id: str, group_idx: int = 0) -> Tuple[bool, bool]:
  """Attempts the comments for the assigned group with a 1s gap."""
  comments = build_comment_sequence(group_idx)
  for idx, (label, text) in enumerate(comments):
    if idx > 0:
      time.sleep(1)
    ok, rate_limited = post_single_comment(post_id, text, label)
    if rate_limited:
      return True, True
    if not ok:
      print(f"  [WARN] {label} failed on {post_id}; switching to post fallback.")
      return True, False
  return False, False


def upload_unpublished_photo(image_url: str) -> Optional[str]:
  """Uploads a photo as unpublished so multiple images can be attached to one post."""
  endpoint = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}/photos"
  payload = {
      "url": image_url,
      "published": "false",
      "access_token": FB_PAGE_ACCESS_TOKEN,
  }
  try:
    response = requests.post(endpoint, data=payload, timeout=REQUEST_TIMEOUT)
    body = response.json()
    if response.ok and body.get("id"):
      return str(body["id"])
    print(f"  [WARN] Unpublished photo upload failed for {image_url}: {body}")
  except requests.RequestException as exc:
    print(f"  [WARN] Error uploading unpublished photo {image_url}: {exc}")
  return None


def post_app_to_facebook(app: Dict[str, Any]) -> str:
  """Publishes a single app post with all of its screenshots attached."""
  name = app["name"]
  message = (
      f"{app['text']}\n\n"
      f"{build_community_links_text()}\n\n"
      f"{app['hashtags']}"
  )
  image_files: List[str] = app.get("images") or []
  attached_media: List[Dict[str, str]] = []

  for filename in image_files:
    img_url = asset_url(filename)
    media_fbid = upload_unpublished_photo(img_url)
    if media_fbid:
      attached_media.append({"media_fbid": media_fbid})

  endpoint = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}/feed"
  payload: Dict[str, Any] = {
      "message": message,
      "access_token": FB_PAGE_ACCESS_TOKEN,
  }
  for idx, item in enumerate(attached_media):
    payload[f"attached_media[{idx}]"] = json.dumps(item)

  for attempt in range(1, MAX_ITEM_RETRIES + 1):
    try:
      response = requests.post(endpoint, data=payload, timeout=REQUEST_TIMEOUT)
      data = response.json()
      if response.ok:
        target_post_id = data.get("id") or data.get("post_id")
        print(
            f"[APP OK] Published '{name}' with {len(attached_media)} image(s)"
            f" (Post ID: {target_post_id})"
        )
        return "ok"

      err_obj = data.get("error") or {}
      err_code = err_obj.get("code")
      print(
          f"[APP ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} rejected '{name}':"
          f" {data}"
      )
      if err_code == 100 and err_obj.get("error_subcode") == 33:
        return "fatal_perm"
      if err_code in (200, 240):
        return "fatal_perm"
      if err_code == 368:
        return "spam_blocked"
      if err_code == 190:
        print("[FATAL] FB_PAGE_ACCESS_TOKEN is invalid or expired.")
        sys.exit(1)
    except requests.RequestException as exc:
      print(
          f"[APP ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} network error for"
          f" '{name}': {exc}"
      )
    if attempt < MAX_ITEM_RETRIES:
      time.sleep(RETRY_BACKOFF_SECONDS * attempt)

  return "error"


def post_to_facebook_direct(movie: Dict[str, Any], group_idx: int = 0) -> str:
  """Returns 'ok', 'fatal_perm', 'spam_blocked', or 'error'."""
  global COMMENT_LIMIT_REACHED
  title = movie["title"]
  poster_url = movie["poster_url"]
  has_photo = bool(poster_url)
  put_links_on_post = COMMENT_LIMIT_REACHED
  caption = build_caption(
      movie,
      include_comment_note=not put_links_on_post,
      inline_links=put_links_on_post,
      group_idx=group_idx,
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
        print(
            f"[FB-DIRECT OK] Published '{title}' [Group {group_idx % 3 + 1}]"
            f" (Post ID: {target_post_id})"
        )
        if target_post_id and not put_links_on_post:
          comment_failed, _ = post_links_comments(target_post_id, group_idx)
          if comment_failed:
            attach_links_to_post(
                target_post_id, movie, has_photo, group_idx
            )
        return "ok"

      err_obj = data.get("error") or {}
      err_code = err_obj.get("code")
      print(
          f"[FB-DIRECT ERR] Attempt {attempt}/{MAX_ITEM_RETRIES} rejected"
          f" '{title}': {data}"
      )

      if err_code == 100 and err_obj.get("error_subcode") == 33:
        print(
            "[FATAL] Meta error 100/33 (missing Page access or wrong ID/token);"
            " aborting run immediately."
        )
        return "fatal_perm"

      if err_code in (200, 240):
        print(
            f"[FATAL] Meta error {err_code} (permission/upload rejected);"
            " aborting run immediately."
        )
        return "fatal_perm"

      if err_code == 368:
        print("[WARN] Meta 368 spam/policy block; aborting run immediately.")
        return "spam_blocked"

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
    return sum(
        1
        for edge in edges
        if str(((edge or {}).get("node") or {}).get("dueAt") or "").startswith(
            today_utc
        )
    )
  except requests.RequestException:
    return None


def post_to_buffer_facebook(
    movie: Dict[str, Any],
    channel_id: str,
    scheduled_for: datetime,
    group_idx: int = 0,
) -> bool:
  global BUFFER_DAILY_LIMIT_HIT
  if not BUFFER_API_KEY or not channel_id or BUFFER_DAILY_LIMIT_HIT:
    return False
  due_at_iso = scheduled_for.astimezone(timezone.utc).strftime(
      "%Y-%m-%dT%H:%M:%SZ"
  )
  text = build_caption(
      movie,
      include_comment_note=False,
      inline_links=True,
      group_idx=group_idx,
  )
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
      err_str = str(body["errors"])
      if "limit" in err_str.lower() or "queue" in err_str.lower():
        BUFFER_DAILY_LIMIT_HIT = True
      return False
    result = (body.get("data") or {}).get("createPost") or {}
    if result.get("post"):
      return True
    msg = str(result.get("message", body))
    if "limit" in msg.lower() or "queue" in msg.lower():
      BUFFER_DAILY_LIMIT_HIT = True
  except requests.RequestException:
    pass
  return False


def verify_facebook_page_access() -> bool:
  """Fail fast if FB_PAGE_ID or FB_PAGE_ACCESS_TOKEN cannot read the target Page."""
  print(f"[FB-CHECK] Verifying Page {FB_PAGE_ID}...")
  url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}"
  params = {
      "fields": "id,name",
      "access_token": FB_PAGE_ACCESS_TOKEN,
  }
  try:
    response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    body = response.json()
    if response.ok and body.get("id"):
      print(
          f"[FB-CHECK OK] Connected to Page '{body.get('name')}' (ID:"
          f" {body.get('id')})"
      )
      return True
    err = body.get("error") or {}
    print(
        f"[FB-CHECK FAIL] Cannot access Page {FB_PAGE_ID}: "
        f"code={err.get('code')}, subcode={err.get('error_subcode')}, "
        f"message={err.get('message')}"
    )
    return False
  except requests.RequestException as exc:
    print(f"[FB-CHECK FAIL] Network error verifying Page {FB_PAGE_ID}: {exc}")
    return False


def main() -> None:
  global BUFFER_DAILY_LIMIT_HIT

  if not TMDB_API_KEY or not FB_PAGE_ACCESS_TOKEN:
    print(
        "[FATAL] Missing required environment variables: TMDB_API_KEY or"
        " FB_PAGE_ACCESS_TOKEN."
    )
    sys.exit(1)

  if not verify_facebook_page_access():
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
  app_posts_ok = 0
  buf_fb_ok = 0
  abort_run = False

  # 1. Dedicated app posts with all screenshots on every run
  if POST_APPS_EACH_RUN:
    apps = get_app_posts()
    print(f"[APPS] Publishing {len(apps)} dedicated app posts...")
    for app in apps:
      status = post_app_to_facebook(app)
      if status == "ok":
        app_posts_ok += 1
      elif status in ("fatal_perm", "spam_blocked"):
        abort_run = True
        break
      time.sleep(POST_DELAY_SECONDS)

  # 2. Movie posts batch (rotating through the 3 media+game groups per post)
  for run_attempt in range(1, MAX_RUN_ATTEMPTS + 1):
    remaining_direct = max(0, DIRECT_FB_COUNT - fb_direct_ok)
    if remaining_direct == 0 or abort_run:
      break

    print(
        f"[RUN {run_attempt}/{MAX_RUN_ATTEMPTS}] Streaming up to"
        f" {remaining_direct} Direct FB movie posts..."
    )

    pool_ids: Set[int] = set(posted_ids)
    genre_items = list(GENRES.items())
    genre_idx = 0
    attempts_without_movie = 0

    while fb_direct_ok < DIRECT_FB_COUNT and not abort_run:
      genre_name, genre_id = genre_items[genre_idx % len(genre_items)]
      genre_idx += 1

      movie = fetch_category_movie(genre_name, genre_id, pool_ids, genre_pages)
      if not movie:
        attempts_without_movie += 1
        if attempts_without_movie >= len(genre_items) * 2:
          print("[WARN] No more new TMDB movies found in current scan window.")
          break
        continue

      attempts_without_movie = 0
      pool_ids.add(movie["id"])

      group_idx = fb_direct_ok % 3
      status = post_to_facebook_direct(movie, group_idx)
      if status == "ok":
        posted_ids.add(movie["id"])
        fb_direct_ok += 1
        save_history(
            posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages
        )
      elif status in ("fatal_perm", "spam_blocked"):
        abort_run = True
        break

      time.sleep(POST_DELAY_SECONDS)

    if abort_run:
      break

    if run_buffer_today and not BUFFER_DAILY_LIMIT_HIT:
      base_time = datetime.now(timezone.utc) + timedelta(
          hours=BUFFER_START_DELAY_HOURS
      )
      for idx in range(buffer_target_count - buf_fb_ok):
        movie = fetch_category_movie("Action", 28, pool_ids, genre_pages)
        if not movie:
          break
        pool_ids.add(movie["id"])
        slot_time = base_time + timedelta(
            hours=(buffer_scheduled_today + idx) * BUFFER_INTERVAL_HOURS
        )
        group_idx = (buffer_scheduled_today + idx) % 3
        if post_to_buffer_facebook(
            movie, BUFFER_FB_CHANNEL_ID, slot_time, group_idx
        ):
          posted_ids.add(movie["id"])
          buf_fb_ok += 1
          buffer_scheduled_today += 1
          save_history(
              posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages
          )
        time.sleep(POST_DELAY_SECONDS)

  save_history(
      posted_ids, last_buffer_date, buffer_scheduled_today, genre_pages
  )
  print(
      f"[DONE] App posts: {app_posts_ok} | "
      f"Direct FB movies: {fb_direct_ok}/{DIRECT_FB_COUNT} | "
      f"Buffer FB this run: {buf_fb_ok} | "
      f"Buffer FB today: {buffer_scheduled_today}/{BUFFER_FB_COUNT}"
  )

  if fb_direct_ok == 0 and app_posts_ok == 0 and buf_fb_ok == 0:
    sys.exit(1)


if __name__ == "__main__":
  main()
