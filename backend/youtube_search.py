import httpx
from config import settings

CURATED_CHANNEL_IDS = [
    "UC0RhatS1pyxInC00YKjjBqQ",  # NeetCode
    "UCBr_Fu6q9iHYQCh13jmpbrg",  # Errichto
    "UCKuDLsO0Wwef53qdHPjbU2Q",  # William Lin
    "UCZCFT08LPz7MKn8ORX_noKQ",  # Abdul Bari
    "UC1fLEeYICmo3O9cUsqIi7HA",  # Nick White
]

CHANNEL_NAMES = {
    "UC0RhatS1pyxInC00YKjjBqQ": "NeetCode",
    "UCBr_Fu6q9iHYQCh13jmpbrg": "Errichto",
    "UCKuDLsO0Wwef53qdHPjbU2Q": "William Lin",
    "UCZCFT08LPz7MKn8ORX_noKQ": "Abdul Bari",
    "UC1fLEeYICmo3O9cUsqIi7HA": "Nick White",
}


async def search_youtube(query: str, max_results: int = 3) -> list[dict]:
    if not settings.youtube_api_key:
        return []

    channel_filter = "|".join(CURATED_CHANNEL_IDS)
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "key": settings.youtube_api_key,
                "q": query,
                "type": "video",
                "part": "snippet",
                "maxResults": max_results * 3,  # over-fetch, then filter
            }
        )
        resp.raise_for_status()
        data = resp.json()

    results = []
    for item in data.get("items", []):
        channel_id = item["snippet"]["channelId"]
        if channel_id not in CURATED_CHANNEL_IDS:
            continue
        video_id = item["id"]["videoId"]
        results.append({
            "title": item["snippet"]["title"],
            "channel": CHANNEL_NAMES.get(channel_id, item["snippet"]["channelTitle"]),
            "thumbnail": item["snippet"]["thumbnails"]["medium"]["url"],
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "video_id": video_id,
        })
        if len(results) >= max_results:
            break

    return results


async def search_for_problem(problem_title: str, contest_name: str = "") -> list[dict]:
    query = f"{problem_title} {contest_name} solution explanation".strip()
    return await search_youtube(query)


async def get_problem_resources(
    problem_title: str,
    problem_slug: str,
    contest_name: str = "",
    tags: list[str] = []
) -> dict:
    import asyncio

    solution_query = f"{problem_title} {contest_name} solution"
    concept_query = f"{tags[0]} technique explained" if tags else f"{problem_title} approach"

    solution_videos, concept_videos = await asyncio.gather(
        search_youtube(solution_query, max_results=2),
        search_youtube(concept_query, max_results=2),
    )

    return {
        "solution_videos": solution_videos,
        "concept_videos": concept_videos,
        "editorial_url": f"https://leetcode.com/problems/{problem_slug}/editorial/",
        "problem_url": f"https://leetcode.com/problems/{problem_slug}/",
    }
