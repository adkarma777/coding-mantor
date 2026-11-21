import asyncio
import datetime
import html
import httpx
import json
import re
from pathlib import Path
from cache import get_cached_contest, set_cached_contest
from schemas import ContestResponse, ProblemSchema


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t]+")
_BLANK_LINE_RE = re.compile(r"\n\s*\n+")


def _clean_html(raw: str) -> str:
    """Strip HTML tags and decode entities from a LeetCode problem body."""
    if not raw:
        return ""
    text = _TAG_RE.sub(" ", raw)
    text = html.unescape(text)
    text = _WS_RE.sub(" ", text)
    text = _BLANK_LINE_RE.sub("\n\n", text)
    return text.strip()

LEETCODE_GRAPHQL = "https://leetcode.com/graphql"
ALFA_LEETCODE_API = "https://alfa-leetcode-api.onrender.com"
STATIC_LC_CONTEST_CACHE = Path(__file__).parent / "data" / "lc_contests_static.json"
CODEFORCES_API = "https://codeforces.com/api"


class ContestFetchError(Exception):
    """Raised when a single contest-data source fails so the next can be tried."""


# LeetCode's GraphQL endpoint blocks generic bot User-Agents — send a browser one.
_LC_HEADERS = {
    "Content-Type": "application/json",
    "Referer": "https://leetcode.com/contest/",
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
}


def parse_contest_input(user_input: str) -> dict | None:
    """Parse 'LC weekly 435', 'leetcode 435', 'CF 950', 'codeforces round 950'"""
    text = user_input.lower()

    bi = re.search(r'bi.?weekly[^\d]*(\d+)', text)
    if bi:
        return {"platform": "leetcode", "type": "biweekly", "number": int(bi.group(1))}

    lc = re.search(r'(lc|leetcode)[^\d]*(\d+)', text)
    if lc:
        return {"platform": "leetcode", "type": "weekly", "number": int(lc.group(2))}

    cf = re.search(r'(cf|codeforces)[^\d]*(\d+)', text)
    if cf:
        return {"platform": "codeforces", "number": int(cf.group(2))}

    return None


_CONTEST_QUERY = """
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

# Per-question fields live on the top-level question(titleSlug:) root, NOT on
# contest.questions. Asking for content/exampleTestcases inside contest.questions
# makes GraphQL return data.contest = null with no other signal.
_QUESTION_DETAIL_QUERY = """
query questionDetail($titleSlug: String!) {
  question(titleSlug: $titleSlug) {
    difficulty
    content
    exampleTestcases
    topicTags { name }
  }
}
"""


async def _lc_post(client: httpx.AsyncClient, query: str, variables: dict) -> dict:
    resp = await client.post(
        LEETCODE_GRAPHQL,
        json={"query": query, "variables": variables},
        headers=_LC_HEADERS,
    )
    if resp.status_code >= 400:
        raise ContestFetchError(f"graphql http {resp.status_code}: {resp.text[:200]}")
    payload = resp.json()
    if payload.get("errors"):
        raise ContestFetchError(f"graphql errors: {payload['errors'][:1]}")
    return payload.get("data") or {}


async def _fetch_question_detail(client: httpx.AsyncClient, slug: str) -> dict:
    try:
        data = await _lc_post(client, _QUESTION_DETAIL_QUERY, {"titleSlug": slug})
        return data.get("question") or {}
    except Exception as e:
        # Detail enrichment is best-effort — the contest itself is still usable
        # without per-problem statements.
        print(f"LC question detail failed for {slug}: {e}")
        return {}


async def _fetch_lc_graphql(contest_number: int, contest_type: str) -> ContestResponse:
    slug = f"{contest_type}-contest-{contest_number}"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            data = await _lc_post(client, _CONTEST_QUERY, {"titleSlug": slug})
            contest = data.get("contest")
            if not contest:
                raise ContestFetchError(
                    f"graphql returned null contest for {slug} "
                    "(contest may not exist, or LC is blocking — check User-Agent)"
                )

            questions = contest.get("questions", []) or []
            if not questions:
                raise ContestFetchError(f"graphql returned no questions for {slug}")

            details = await asyncio.gather(
                *[_fetch_question_detail(client, q["titleSlug"]) for q in questions]
            )
    except httpx.HTTPError as e:
        raise ContestFetchError(f"graphql network: {e}") from e

    problems = []
    for i, (q, d) in enumerate(zip(questions, details), 1):
        problems.append(ProblemSchema(
            number=str(i),
            title=q["title"],
            difficulty=d.get("difficulty"),
            tags=[t["name"] for t in (d.get("topicTags") or [])],
            url=f"https://leetcode.com/problems/{q['titleSlug']}/",
            slug=q["titleSlug"],
            content=_clean_html(d.get("content") or ""),
            example_testcases=d.get("exampleTestcases") or "",
        ))

    return ContestResponse(
        platform="LeetCode",
        contest=contest["title"],
        contest_id=contest_number,
        start_time=contest.get("startTime"),
        problems=problems,
    )


async def _fetch_lc_alfa(contest_number: int, contest_type: str) -> ContestResponse:
    """Secondary source — currently a no-op.

    alfa-leetcode-api does not expose a 'get all problems for past contest N'
    endpoint (it only covers live/upcoming contests and individual problems by
    slug). Without the slug list from GraphQL, we can't enumerate the contest's
    questions here, so this tier is left as a fail-fast placeholder. Replace
    with a real secondary (a self-hosted scraper, a Cloudflare Worker mirror,
    etc.) when one exists.
    """
    raise ContestFetchError("alfa: no usable per-contest endpoint")


def _fetch_lc_static(contest_number: int, contest_type: str) -> ContestResponse:
    """Tertiary: read from bundled JSON of recent contests.

    Lets the bot stay useful for popular contests even if both APIs are down.
    """
    if not STATIC_LC_CONTEST_CACHE.exists():
        raise ContestFetchError("static cache file missing")
    try:
        with STATIC_LC_CONTEST_CACHE.open() as f:
            cache = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise ContestFetchError(f"static cache unreadable: {e}") from e

    key = f"{contest_type}-contest-{contest_number}"
    entry = cache.get(key)
    if not entry:
        raise ContestFetchError(f"static cache miss for {key}")
    try:
        return ContestResponse(**entry)
    except Exception as e:
        raise ContestFetchError(f"static cache malformed for {key}: {e}") from e


async def fetch_leetcode_contest(contest_number: int, contest_type: str = "weekly") -> ContestResponse:
    cache_platform = f"leetcode-{contest_type}"
    cached = await get_cached_contest(cache_platform, contest_number)
    if cached:
        return ContestResponse(**cached)

    sources = (
        ("graphql", lambda: _fetch_lc_graphql(contest_number, contest_type)),
        ("alfa", lambda: _fetch_lc_alfa(contest_number, contest_type)),
        ("static", lambda: _fetch_lc_static(contest_number, contest_type)),
    )

    last_err = None
    for name, fn in sources:
        try:
            coro = fn()
            result = await coro if hasattr(coro, "__await__") else coro
            await set_cached_contest(cache_platform, contest_number, result.model_dump())
            if name != "graphql":
                print(f"LC contest {contest_type}-{contest_number} served via fallback: {name}")
            return result
        except ContestFetchError as e:
            print(f"LC {name} failed for {contest_type}-{contest_number}: {e}")
            last_err = e
            continue
        except Exception as e:
            print(f"LC {name} unexpected error for {contest_type}-{contest_number}: {e}")
            last_err = e
            continue

    display_type = "Biweekly" if contest_type == "biweekly" else "Weekly"
    return {"error": f"Contest LC {display_type} {contest_number} not found (all sources failed: {last_err})"}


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


DAILY_QUESTION_QUERY = """
query questionOfToday {
  activeDailyCodingChallengeQuestion {
    date
    link
    question {
      title
      titleSlug
      difficulty
      topicTags { name }
      acRate
    }
  }
}
"""


async def fetch_daily_question() -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.post(
                LEETCODE_GRAPHQL,
                json={"query": DAILY_QUESTION_QUERY},
                headers={
                    "Content-Type": "application/json",
                    "Referer": "https://leetcode.com",
                    "User-Agent": (
                        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                    ),
                }
            )
            data = resp.json()
        except Exception as e:
            return {"error": f"Failed to fetch daily question: {e}"}

    daily = data.get("data", {}).get("activeDailyCodingChallengeQuestion")
    if not daily:
        return {"error": "Daily question not found"}

    q = daily["question"]
    return {
        "date": daily["date"],
        "platform": "LeetCode",
        "contest": "Daily Challenge",
        "problem": {
            "number": 1,
            "title": q["title"],
            "slug": q["titleSlug"],
            "difficulty": q["difficulty"],
            "tags": [t["name"] for t in q.get("topicTags", [])],
            "url": f"https://leetcode.com{daily['link']}",
        }
    }


DAILY_CONTEST_INPUT = "daily"


async def build_daily_contest(daily: dict) -> dict:
    """Turn a fetch_daily_question() result into contest-shaped data (one
    problem, number "1") with its statement, so chat can use it as context.
    Cached per UTC date."""
    date_key = int(daily["date"].replace("-", ""))
    cached = await get_cached_contest("leetcode-daily", date_key)
    if cached:
        return cached
    problem = dict(daily["problem"], number="1")
    if problem.get("slug"):
        async with httpx.AsyncClient(timeout=10) as client:
            detail = await _fetch_question_detail(client, problem["slug"])
        problem["content"] = _clean_html(detail.get("content") or "")
        problem["example_testcases"] = detail.get("exampleTestcases") or ""
    data = {
        "platform": "LeetCode",
        "contest": "Daily Challenge",
        "contest_id": date_key,
        "problems": [problem],
    }
    await set_cached_contest("leetcode-daily", date_key, data)
    return data


def seconds_until_midnight_utc() -> int:
    now = datetime.datetime.utcnow()
    midnight = (now + datetime.timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(int((midnight - now).total_seconds()), 60)


MAX_STATEMENT_CHARS = 500
MAX_EXAMPLES_CHARS = 300


def build_contest_context(contest_data, problem_number: int | None = None) -> str:
    """Build a string context to inject into LLM system prompt."""
    if isinstance(contest_data, dict) and "error" in contest_data:
        return ""

    if not isinstance(contest_data, dict):
        contest_data = contest_data.model_dump()

    platform = contest_data.get("platform")
    lines = [f"Contest: {contest_data.get('contest', 'Unknown')}" + (f" ({platform})" if platform else "")]
    lines.append("Problems:")
    focused = None
    for p in contest_data.get("problems", []):
        is_focus = problem_number and str(p["number"]) == str(problem_number)
        marker = " ← FOCUS" if is_focus else ""
        tags = ", ".join(p.get("tags", []))
        lines.append(f"  Q{p['number']}: {p['title']} [{tags}]{marker}")
        if is_focus:
            focused = p

    if focused:
        statement = (focused.get("content") or "").strip()
        examples = (focused.get("example_testcases") or "").strip()
        if statement:
            lines.append("")
            lines.append(f"--- Q{focused['number']} statement (truncated) ---")
            lines.append(statement[:MAX_STATEMENT_CHARS])
            if len(statement) > MAX_STATEMENT_CHARS:
                lines.append("...")
        if examples:
            lines.append("Examples:")
            lines.append(examples[:MAX_EXAMPLES_CHARS])
            if len(examples) > MAX_EXAMPLES_CHARS:
                lines.append("...")

    return "\n".join(lines)
