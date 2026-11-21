import asyncio
from google import genai
from google.genai import types
import os

async def main():
    api_key = os.environ.get("GEMINI_API_KEY", "YOUR_API_KEY_HERE")
    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents="Say hi"
        )
        print("Success:", response.text)
    except Exception as e:
        print("Error:", repr(e))

asyncio.run(main())
