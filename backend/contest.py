import httpx
import re
from cache import get_cached_contest, set_cached_contest
from schemas import ContestResponse, ProblemSchema

LEETCODE_GRAPHQL = "https://leetcode.com/graphql"
CODEFORCES_API = "https://codeforces.com/api"

CURATED_CHANNELS = {
    "NeetCode":     "UC0RhatS1pyxInC00YKjjBqQ",
    "Errichto":     "UCBr_Fu6q9iHYQCh13jmpbrg",
    "William Lin":  "UCKuDLsO0Wwef53qdHPjbU2Q",
    "Abdul Bari":   "UCZCFT08LPz7MKn8ORX_noKQ",
    "Nick White":   "UC1fLEeYICmo3O9cUsqIi7HA",
}


def parse_contest_input(user_input: str) -> dict | None:
    """Parse 'LC weekly 435', 'leetcode 435', 'CF 950', 'codeforces round 950'"""
    text = user_input.lower()

    lc = re.search(r'(lc|leetcode)[^\d]*(\d+)', text)
    if lc:
        return {"platform": "leetcode", "number": int(lc.group(2))}

    cf = re.search(r'(cf|codeforces)[^\d]*(\d+)', text)
    if cf:
        return {"platform": "codeforces", "number": int(cf.group(2))}

    return None


async def fetch_leetcode_contest(contest_number: int) -> ContestResponse:
    cached = await get_cached_contest("leetcode", contest_number)
    if cached:
        return ContestResponse(**cached)

    query = """
    query contestInfo($titleSlug: String!) {
      contest(titleSlug: $titleSlug) {
        title
        startTime
        questions {
          title
          titleSlug
        }
      }
    }
    """
    slug = f"weekly-contest-{contest_number}"
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            LEETCODE_GRAPHQL,
            json={"query": query, "variables": {"titleSlug": slug}},
            headers={"Content-Type": "application/json", "Referer": "https://leetcode.com"}
        )
        data = resp.json()

    contest = data.get("data", {}).get("contest")
    if not contest:
        return {"error": f"Contest LC Weekly {contest_number} not found"}

    problems = []
    for i, q in enumerate(contest.get("questions", []), 1):
        problems.append(ProblemSchema(
            number=str(i),
            title=q["title"],
            difficulty=q.get("difficulty"),
            tags=[t["name"] for t in q.get("topicTags", [])] if q.get("topicTags") else [],
            url=f"https://leetcode.com/problems/{q['titleSlug']}/",
            slug=q["titleSlug"]
        ))

    result = ContestResponse(
        platform="LeetCode",
        contest=contest["title"],
        contest_id=contest_number,
        start_time=contest.get("startTime"),
        problems=problems
    )
    await set_cached_contest("leetcode", contest_number, result.model_dump())
    return result


async def fetch_codeforces_contest(round_number: int) -> ContestResponse:
    cached = await get_cached_contest("codeforces", round_number)
    if cached:
        return ContestResponse(**cached)

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            f"{CODEFORCES_API}/contest.standings?contestId={round_number}"
        )
        data = resp.json()

    if data.get("status") != "OK":
        return {"error": f"Codeforces round {round_number} not found"}

    problems_data = data["result"]["problems"]
    contest_info = data["result"].get("contest", {})

    problems = []
    for p in problems_data:
        editorial_url = f"https://codeforces.com/contest/{round_number}/problem/{p['index']}/editorial"
        problems.append(ProblemSchema(
            number=p["index"],
            title=p["name"],
            tags=p.get("tags", []),
            url=f"https://codeforces.com/contest/{round_number}/problem/{p['index']}",
            editorial_url=editorial_url
        ))

    result = ContestResponse(
        platform="Codeforces",
        contest=contest_info["name"] if contest_info else f"Codeforces Round {round_number}",
        contest_id=round_number,
        start_time=contest_info["startTimeSeconds"] if contest_info else None,
        problems=problems
    )
    await set_cached_contest("codeforces", round_number, result.model_dump())
    return result


def build_contest_context(contest_data, problem_number: int | None = None) -> str:
    """Build a string context to inject into LLM system prompt."""
    if isinstance(contest_data, dict) and "error" in contest_data:
        return ""

    if not isinstance(contest_data, dict):
        contest_data = contest_data.model_dump()

    lines = [f"Contest: {contest_data['contest']} ({contest_data['platform']})"]
    lines.append("Problems:")
    for p in contest_data.get("problems", []):
        marker = " ← FOCUS" if (problem_number and str(p["number"]) == str(problem_number)) else ""
        tags = ", ".join(p.get("tags", []))
        lines.append(f"  Q{p['number']}: {p['title']} [{tags}]{marker}")

    return "\n".join(lines)
