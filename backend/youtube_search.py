import httpx
from config import settings

CURATED_CHANNEL_IDS = [
    "UC_mYaQAE6-71rjSN6CeCA-g",  # NeetCode
    "UCJskGeByzRRSvmOyZOz61ig",  # takeUforward / Striver
    "UCZCFT11CWBi3MHNlGf019nw",  # Abdul Bari
    "UCmJz2DV1a3yfgrR7GqRtUUA",  # Back To Back SWE
    "UCKvwPt6BifPP54yzH99ff1g",  # Kevin Naughton Jr.
    "UCaw58edcO3ZqMw76Bvs0kGQ",  # codestorywithMIK
]

CHANNEL_NAMES = {
    "UC_mYaQAE6-71rjSN6CeCA-g": "NeetCode",
    "UCJskGeByzRRSvmOyZOz61ig": "takeUforward",
    "UCZCFT11CWBi3MHNlGf019nw": "Abdul Bari",
    "UCmJz2DV1a3yfgrR7GqRtUUA": "Back To Back SWE",
    "UCKvwPt6BifPP54yzH99ff1g": "Kevin Naughton Jr.",
    "UCaw58edcO3ZqMw76Bvs0kGQ": "codestorywithMIK",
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
