import os
import json
import requests
from datetime import datetime, timedelta, timezone

TMDB_API_KEY = os.getenv("TMDB_API_KEY")
BUFFER_API_KEY = os.getenv("BUFFER_API_KEY")

# Facebook Page Channel ID
PAGE_CHANNEL_ID = os.getenv("BUFFER_CHANNEL_IDS", "6ad4ee63778b240e2f4a7dcc").split(",")[0].strip()

HISTORY_FILE = "posted_movies.json"

# Official App Links & Platforms
FILM_BOX_LINK = "https://drive.google.com/file/d/1eNO6ClWqPI0ePXBOdURvJ8j4WHaPb9TN/view?usp=sharing"
SHELF_SORT_LINK = "https://drive.google.com/file/d/1nM02IkAQLLxzpiWlxg-qqOFhQrFsbIrq/view?usp=sharing"
MEGA_MART_SORT_LINK = "https://drive.google.com/file/d/1kGV2DVJi9TqSXQ6TaficLgYUXZGTUh1i/view?usp=drive_link"
WORLD_SCRIPTURES_LINK = "https://drive.google.com/file/d/1inBpnvbO881w94TNaZvKNwCCuVQseMu_/view?usp=drive_link"
WOODSLIDE_LINK = "https://drive.google.com/file/d/1hAD42WUxKGa-JFKp7xVw95GiL3m5oNDw/view?usp=sharing"
ADVAULT_LINK = "https://drive.google.com/file/d/1qoeEPn959aHk3UXsUWQQteNv5WR2kU4K/view?usp=sharing"
WHATSAPP_LINK = "https://chat.whatsapp.com/L02vNHjowvW83MLbJVqIwC?s=cl&p=a&mlu=4&ilr=4"
WHATSAPP_CHANNEL_LINK = "https://whatsapp.com/channel/0029Vb9dDgtBPzjYQWsyKg0u"
FB_PAGE_LINK = "https://www.facebook.com/profile.php?id=61595278122419"
FB_GROUP_LINK = "https://www.facebook.com/share/g/19zsQAbGu7/"
INSTAGRAM_LINK = "https://www.instagram.com/filmboxseries?exln=cTF0dnRlZXV0MXhm"
BLOGGER_LINK = "https://filmboxproductions.blogspot.com"
PAYPAL_LINK = "https://www.paypal.com/donate?business=lomalianorman@gmail.com&currency_code=USD"

# TMDB Category / Genre IDs
GENRES = {
    "Action": 28,
    "Comedy": 35,
    "Horror": 27,
    "Romance": 10749,
    "Sci-Fi": 878,
    "Adventure": 12,
    "Thriller": 53,
    "Animation": 16,
    "Fantasy": 14,
    "Crime": 80
}

def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def save_history(posted_ids):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(list(posted_ids), f)

def fetch_movie_details(movie_id):
    url = f"https://api.themoviedb.org/3/movie/{movie_id}?api_key={TMDB_API_KEY}"
    try:
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        print(f"Error fetching details for movie ID {movie_id}: {e}")
    return {}

def fetch_category_movies(genre_name, genre_id, posted_ids):
    for page in range(1, 6):
        url = f"https://api.themoviedb.org/3/discover/movie?api_key={TMDB_API_KEY}&with_genres={genre_id}&sort_by=popularity.desc&page={page}"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            results = response.json().get("results", [])
            for movie in results:
                movie_id = movie.get("id")
                if movie_id and movie_id not in posted_ids:
                    details = fetch_movie_details(movie_id)

                    title = movie.get("title") or details.get("title", "Unknown Title")
                    overview = details.get("overview") or movie.get("overview", "No description available for this cinematic release.")
                    release_date = details.get("release_date") or movie.get("release_date", "Coming Soon")
                    vote_average = details.get("vote_average", movie.get("vote_average", 0))
                    vote_count = details.get("vote_count", 0)
                    tagline = details.get("tagline", "")
                    runtime = details.get("runtime", 0)

                    genres_list = details.get("genres", [])
                    genres_str = ", ".join([g.get("name", "") for g in genres_list]) if genres_list else genre_name

                    poster_path = details.get("poster_path") or movie.get("poster_path")
                    poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else ""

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
                        "poster_url": poster_url
                    }
    return None

def post_to_buffer(movie, scheduled_time):
    title = movie.get("title")
    overview = movie.get("overview", "No description available.")
    tagline = movie.get("tagline", "")
    release_date = movie.get("release_date", "N/A")
    vote_average = movie.get("vote_average", 0)
    vote_count = movie.get("vote_count", 0)
    runtime = movie.get("runtime", 0)
    genres = movie.get("genres", "")
    poster_url = movie.get("poster_url", "")

    due_at_iso = scheduled_time.strftime("%Y-%m-%dT%H:%M:%SZ")

    runtime_str = f"{runtime} mins" if runtime else "Feature Film"
    tagline_str = f"\"{tagline}\"\n\n" if tagline else ""

    post_text = (
        f"🎬 {title}\n"
        f"{tagline_str}"
        f"📅 Release: {release_date} | ⭐ Rating: {vote_average}/10 ({vote_count} votes)\n"
        f"⏱️ Runtime: {runtime_str} | 🎭 Genres: {genres}\n\n"
        f"📖 𝗦𝗧𝗢𝗥𝗬 𝗢𝗩𝗘𝗥𝗩𝗜𝗘𝗪:\n{overview}\n\n"
        f"🍿 Stream thousands of movies in full HD on FILM BOX!\n\n"
        f"📲 𝗙𝗜𝗟𝗠 𝗕𝗢𝗫:\n"
        f"🎬 Watch movies and series on the go with the official FILM BOX Android app—smooth streaming, quick browsing, and instant entertainment anytime.\n"
        f"🚀 Install: {FILM_BOX_LINK}\n\n"
        f"🎮 𝗦𝗛𝗘𝗟𝗙 𝗦𝗢𝗥𝗧 - 𝗣𝗨𝗭𝗭𝗟𝗘 𝗚𝗔𝗠𝗘:\n"
        f"🧠 Challenge your tactical sorting skills in Shelf Sort, an addictive puzzle game featuring multiple difficulty modes, strategic shelf organization, and immersive brain-teasing fun!\n"
        f"🚀 Install: {SHELF_SORT_LINK}\n\n"
        f"🛒 𝗠𝗘𝗚𝗔 𝗠𝗔𝗥𝗧 𝗦𝗢𝗥𝗧 - 𝗦𝗨𝗣𝗘𝗥𝗠𝗔𝗥𝗞𝗘𝗧 𝗣𝗨𝗭𝗭𝗟𝗘:\n"
        f"🏪 Master fast-paced retail organization in Mega Mart Sort! Match, stack, and clear vibrant supermarket aisles across escalating levels designed to sharpen your focus and strategy.\n"
        f"🚀 Install: {MEGA_MART_SORT_LINK}\n\n"
        f"📖 𝗪𝗢𝗥𝗟𝗗 𝗦𝗖𝗥𝗜𝗣𝗧𝗨𝗥𝗘𝗦 - 𝗠𝗨𝗟𝗧𝗜𝗙𝗔𝗜𝗧𝗛 𝗟𝗜𝗕𝗥𝗔𝗥𝗬:\n"
        f"🕊️ World Scriptures brings sacred texts from world religions—including Christianity, Judaism, Islam, and more—into one clean digital library for reading, listening, and study. Explore the Holy Bible (Old and New Testaments across Modern English, King James Version, and Bible in Basic English), the Holy Quran (English Pickthall translation and Arabic Uthmani text), and multilingual editions like Portuguese (Bíblia Almeida) and French (Bible de l'Épée). Includes audio narration, illustrated story cards, instant verse search, light/dark modes, and Download All for offline access.\n"
        f"🚀 Install: {WORLD_SCRIPTURES_LINK}\n\n"
        f"🪵 𝗪𝗢𝗢𝗗𝗦𝗟𝗜𝗗𝗘 - 𝗦𝗟𝗜𝗗𝗜𝗡𝗚 𝗣𝗨𝗭𝗭𝗟𝗘:\n"
        f"🧩 Slide wooden tiles smoothly into place across Classic, Time Attack, Move Limit, Word Builder, Blind Memory, Zen, and Daily Puzzle modes on 3×3 to 6×6 boards with Easy through Master difficulty, Numbers, Letters, Emoji, and Picture tiles (Sunset, Galaxy, Aurora), Undo, Hint, and best-move tracking.\n"
        f"🚀 Install: {WOODSLIDE_LINK}\n\n"
        f"💰 𝗔𝗗𝗩𝗔𝗨𝗟𝗧 - 𝗪𝗔𝗧𝗖𝗛 & 𝗘𝗔𝗥𝗡:\n"
        f"✨ Create your account, select your country with full international phone support, watch ads to earn rewards, track your balance and history, and request withdrawals from a vibrant dashboard.\n"
        f"🚀 Install: {ADVAULT_LINK}\n\n"
        f"🌐 𝗕𝗟𝗢𝗚𝗚𝗘𝗥 𝗪𝗘𝗕𝗦𝗜𝗧𝗘:\n"
        f"🔗 {BLOGGER_LINK}\n\n"
        f"📘 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗣𝗔𝗚𝗘:\n"
        f"🔗 {FB_PAGE_LINK}\n\n"
        f"👥 𝗙𝗔𝗖𝗘𝗕𝗢𝗢𝗞 𝗚𝗥𝗢𝗨𝗣:\n"
        f"🔗 {FB_GROUP_LINK}\n\n"
        f"📸 𝗜𝗡𝗦𝗧𝗔𝗚𝗥𝗔𝗠 (@FILMBOXSERIES):\n"
        f"🔗 {INSTAGRAM_LINK}\n\n"
        f"💬 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗩𝗜𝗣 𝗖𝗢𝗠𝗠𝗨𝗡𝗜𝗧𝗬:\n"
        f"🔗 {WHATSAPP_LINK}\n\n"
        f"📢 𝗪𝗛𝗔𝗧𝗦𝗔𝗣𝗣 𝗖𝗛𝗔𝗡𝗡𝗘𝗟:\n"
        f"🔗 {WHATSAPP_CHANNEL_LINK}\n\n"
        f"☕ 𝗦𝗨𝗣𝗣𝗢𝗥𝗧 𝗩𝗜𝗔 𝗣𝗔𝗬𝗣𝗔𝗟:\n"
        f"🔗 {PAYPAL_LINK}"
    )

    graphql_url = "https://api.buffer.com"

    input_data = {
        "text": post_text,
        "channelId": PAGE_CHANNEL_ID,
        "schedulingType": "automatic",
        "mode": "customScheduled",
        "dueAt": due_at_iso,
        "metadata": {
            "facebook": {
                "type": "post"
            }
        }
    }

    if poster_url:
        input_data["assets"] = {
            "image": {
                "url": poster_url
            }
        }

    mutation = {
        "query": """
            mutation CreatePost($input: CreatePostInput!) {
                createPost(input: $input) {
                    ... on PostActionSuccess {
                        post { id text dueAt }
                    }
                    ... on MutationError {
                        message
                    }
                }
            }
        """,
        "variables": {
            "input": input_data
        }
    }

    headers = {
        "Authorization": f"Bearer {BUFFER_API_KEY}",
        "Content-Type": "application/json"
    }

    res = requests.post(graphql_url, json=mutation, headers=headers, timeout=30)
    res_json = res.json()
    print(f"Scheduled '{title}' for {due_at_iso} on Facebook Page: {res_json}")

if __name__ == "__main__":
    if not TMDB_API_KEY or not BUFFER_API_KEY:
        print("Missing required environment variables!")
        exit(1)

    posted_ids = load_history()
    selected_movies = []

    for genre_name, genre_id in GENRES.items():
        movie = fetch_category_movies(genre_name, genre_id, posted_ids)
        if movie:
            selected_movies.append(movie)
            posted_ids.add(movie["id"])
            if len(selected_movies) >= 10:
                break

    print(f"Selected {len(selected_movies)} new unique movies across categories.")

    start_time = datetime.now(timezone.utc) + timedelta(minutes=10)

    for idx, movie in enumerate(selected_movies):
        post_time = start_time + timedelta(hours=idx)
        post_to_buffer(movie, post_time)

    save_history(posted_ids)
