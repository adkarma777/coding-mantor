import asyncio
import json
import httpx
from config import settings

async def main():
    print(f"API Key present: {bool(settings.youtube_api_key)}")
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "key": settings.youtube_api_key,
                "q": "Two Sum LeetCode solution explanation",
                "type": "video",
                "part": "snippet",
                "maxResults": 5,
            }
        )
        data = resp.json()
        print(f"Status Code: {resp.status_code}")
        print("Raw Response:")
        print(json.dumps(data, indent=2))

if __name__ == "__main__":
    asyncio.run(main())
