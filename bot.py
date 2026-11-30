import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Set
import requests

# Configuration & Credentials
TMDB_API_KEY = os.getenv("TMDB_API_KEY")
FB_PAGE_ID = os.getenv("FB_PAGE_ID", "61595278122419")
FB_PAGE_ACCESS_TOKEN = os.getenv("FB_PAGE_ACCESS_TOKEN")

GRAPH_API_VERSION = "v22.0"
HISTORY_FILE = "posted_movies.json"
MAX_POSTS_PER_RUN = 10
REQUEST_TIMEOUT = 30
POST_DELAY_SECONDS = 3

# Official App Links & Platforms
FILM_BOX_LINK = "https://drive.google.com/file/d/1eNO6ClWqPI0ePXBOdURvJ8j4WHaPb9TN/view?usp=sharing"
SHELF_SORT_LINK = "https://drive.google.com/file/d/1nM02IkAQLLxzpiWlxg-qqOFhQrFsbIrq/view?usp=sharing"
MEGA_MART_SORT_LINK = "https://drive.google.com/file/d/1kGV2DVJi9TqSXQ6TaficLgYUXZGTUh1i/view?usp=drive_link"
WORLD_SCRIPTURES_LINK = "https://drive.google.com/file/d/1inBpnvbO881w94TNaZvKNwCCuVQseMu_/view?usp=drive_link"
WOODSLIDE_LINK = "https://drive.google.com/file/d/1hAD42WUxKGa-JFKp7xVw95GiL3m5oNDw/view?usp=sharing"
ADVAULT_LINK = "https://drive.google.com/file/d/1qoeEPn959aHk3UXsUWQQteNv5WR2kU4K/view?usp=sharing"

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

# TMDB Category / Genre IDs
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


def load_history() -> Set[int]:
  """Loads previously published TMDB movie IDs from disk."""
  if not os.path.exists(HISTORY_FILE):
    return set()
  try:
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
      return set(json.load(f))
  except (json.JSONDecodeError, OSError) as exc:
    print(f"[WARN] Could not read {HISTORY_FILE}, starting fresh: {exc}")
    return set()


def save_history(posted_ids: Set[int]) -> None:
  """Persists published TMDB movie IDs to disk."""
  with open(HISTORY_FILE, "w", encoding="utf-8") as f:
    json.dump(sorted(posted_ids), f, indent=2)


def fetch_movie_details(movie_id: int) -> Dict[str, Any]:
  """Retrieves extended metadata for a single TMDB movie."""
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
  """Finds the top unposted popular movie for a given TMDB genre across up to 50 pages."""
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


def build_links_comment() -> str:
  """Builds the structured first comment containing all official app descriptions and links."""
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
      "💰 𝗔𝗗𝗩𝗔𝗨𝗟𝗧 - 𝗪𝗔𝗧𝗖𝗛 & 𝗘𝗔𝗥𝗡:\n"
      "✨ Create your account, select your country with full international"
      " phone support, watch ads to earn rewards, track your balance and"
      " history, and request withdrawals from a vibrant dashboard.\n"
      f"🚀 Install: {ADVAULT_LINK}\n\n"
      f"🌐 𝗕𝗟𝗢𝗚𝗚𝗘𝗥 𝗪𝗘𝗕𝗦𝗜𝗧𝗘:\n🔗 {BLOGGER_LINK}\n\n"
      f"📘 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗣𝗔𝗚𝗘:\n🔗 {FB_PAGE_LINK}\n\n"
      f"👥 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗚𝗥𝗢𝗨𝗣:\n🔗 {FB_GROUP_LINK}\n\n"
      f"📸 𝗜𝗡𝗦𝗧𝗔𝗚𝗥𝗔𝗠 (@FILMBOXSERIES):\n🔗 {INSTAGRAM_LINK}\n\n"
      f"💬 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗩𝗜𝗣 𝗖𝗢𝗠𝗠𝗨𝗡𝗜𝗧𝗬:\n🔗 {WHATSAPP_LINK}\n\n"
      f"📢 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗖𝗛𝗔𝗡𝗡𝗘𝗟:\n🔗 {WHATSAPP_CHANNEL_LINK}\n\n"
      f"☕ 𝗦𝗨𝗣𝗣𝗢𝗥𝗧 𝗩𝗜𝗔 𝗣𝗔𝗬𝗣𝗔𝗟:\n🔗 {PAYPAL_LINK}"
  )


def post_links_comment(post_id: str) -> None:
  """Attaches the official apps and community links as the first comment on the post."""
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


def post_to_facebook(movie: Dict[str, Any]) -> bool:
  """Publishes a movie poster and overview directly to the Facebook Page."""
  title = movie["title"]
  overview = movie["overview"]
  tagline = movie["tagline"]
  release_date = movie["release_date"]
  vote_average = movie["vote_average"]
  vote_count = movie["vote_count"]
  runtime = movie["runtime"]
  genres = movie["genres"]
  poster_url = movie["poster_url"]

  runtime_str = f"{runtime} mins" if runtime else "Feature Film"
  tagline_str = f'"{tagline}"\n\n' if tagline else ""

  caption = (
      f"🎬 {title}\n"
      f"{tagline_str}"
      f"📅 Release: {release_date} | ⭐ Rating: {vote_average}/10 ({vote_count} votes)\n"
      f"⏱️ Runtime: {runtime_str} | 🎭 Genres: {genres}\n\n"
      f"📖 𝗦𝗧𝗢𝗥𝗬 𝗢𝗩𝗘𝗥𝗩𝗜𝗘𝗪:\n{overview}\n\n"
      "🍿 Stream thousands of movies in full HD on FILM BOX!\n"
      "👇 Official app install links & community channels are in the first"
      " comment!\n\n"
      "#FilmBox #Movies #TrendingMovies #Cinema #MovieNight"
  )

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
      print(f"[SUCCESS] Published '{title}' (Post ID: {target_post_id})")
      if target_post_id:
        time.sleep(2)
        post_links_comment(target_post_id)
      return True

    print(f"[ERROR] Facebook API rejected '{title}': {data}")
    return False
  except requests.RequestException as exc:
    print(f"[ERROR] Network error posting '{title}': {exc}")
    return False


def main() -> None:
  if not TMDB_API_KEY or not FB_PAGE_ACCESS_TOKEN:
    print(
        "[FATAL] Missing required environment variables: TMDB_API_KEY or"
        " FB_PAGE_ACCESS_TOKEN."
    )
    sys.exit(1)

  posted_ids = load_history()
  selected_ids: Set[int] = set(posted_ids)
  selected_movies: List[Dict[str, Any]] = []

  while len(selected_movies) < MAX_POSTS_PER_RUN:
    added_this_round = 0
    for genre_name, genre_id in GENRES.items():
      if len(selected_movies) >= MAX_POSTS_PER_RUN:
        break
      movie = fetch_category_movie(genre_name, genre_id, selected_ids)
      if movie:
        selected_movies.append(movie)
        selected_ids.add(movie["id"])
        added_this_round += 1

    if added_this_round == 0:
      break

  print(
      f"[INFO] Selected {len(selected_movies)} unique movies for batch"
      " publishing."
  )

  published_count = 0
  for movie in selected_movies:
    if post_to_facebook(movie):
      posted_ids.add(movie["id"])
      published_count += 1
    time.sleep(POST_DELAY_SECONDS)

  save_history(posted_ids)
  print(
      f"[DONE] Batch complete: {published_count}/{len(selected_movies)} posts"
      " published."
  )


if __name__ == "__main__":
  main()
