import json
import os
import time
from calendar import monthrange
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DIRECTORY = Path("/data/api-integrations")
PREFIX = "openai-organization-"
CREDIT_QUOTAS = Path("/credit-quotas")
OPENAI_GRANT_USD = Decimal(100)
INTEGRATION = "OpenAI organization (daily aggregates)"
USAGE_ENDPOINTS = {
    "completions": ("input_tokens", "output_tokens"),
    "embeddings": ("input_tokens", None),
    "moderations": ("input_tokens", None),
}


def pages(endpoint, key, start, end, groups=()):
    query = [("start_time", start), ("end_time", end), ("bucket_width", "1d"), ("limit", 31)]
    query += [("group_by", value) for value in groups]
    cursor = None
    seen = set()
    while True:
        params = query + ([("page", cursor)] if cursor else [])
        url = f"https://api.openai.com/v1/organization/{endpoint}?{urlencode(params)}"
        with urlopen(Request(url, headers={"Authorization": f"Bearer {key}"}), timeout=20) as response:
            page = json.load(response, parse_float=Decimal)
        yield from page["data"]
        if not page["has_more"]:
            return
        cursor = page["next_page"]
        if not cursor or cursor in seen:
            raise ValueError(f"Invalid pagination cursor: {endpoint}")
        seen.add(cursor)


def midnight(day):
    return int(datetime.combine(day, datetime.min.time(), UTC).timestamp())


def day_path(directory, day):
    return directory / f"{PREFIX}{day.isoformat()}.jsonl"


def collect(key, directory, today):
    directory.mkdir(parents=True, exist_ok=True)
    missing = {
        midnight(day): day_path(directory, day)
        for offset in range(31, 1, -1)
        if not day_path(directory, day := today - timedelta(days=offset)).exists()
    }
    if not missing:
        return

    start, end = min(missing), max(missing) + 86400
    usage = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for endpoint, (input_field, output_field) in USAGE_ENDPOINTS.items():
        for bucket in pages(f"usage/{endpoint}", key, start, end, ("model",)):
            day = bucket["start_time"]
            if day not in missing:
                continue
            for result in bucket["results"]:
                model = result["model"] or endpoint
                totals = usage[day][model]
                totals[0] += result[input_field]
                totals[1] += result[output_field] if output_field else 0

    costs = defaultdict(Decimal)
    for bucket in pages("costs", key, start, end):
        day = bucket["start_time"]
        if day not in missing:
            continue
        for result in bucket["results"]:
            amount = result["amount"]
            if amount["currency"].lower() != "usd":
                raise ValueError("OpenAI returned a non-USD cost bucket")
            costs[day] += amount["value"]

    imported = 0
    for day, path in missing.items():
        if costs[day] < 0:
            print(f"OpenAI {path.stem}: negative net spend cannot be imported by OnWatch")
        timestamp = datetime.fromtimestamp(day, UTC).isoformat()
        base = {"ts": timestamp, "integration": INTEGRATION, "provider": "openai"}
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as output:
            for model, (prompt, completion) in sorted(usage[day].items()):
                event = dict(base, model=model, prompt_tokens=prompt, completion_tokens=completion)
                output.write(json.dumps(event) + "\n")
            if costs[day] > 0:
                event = dict(base, model="Organization spend (all models)", cost_usd=float(costs[day]))
                output.write(json.dumps(event) + "\n")
        tmp.replace(path)
        imported += 1
    print(f"OpenAI organization: published {imported} daily buckets")


def billing_cycle(today, renewal_day):
    def renewal(month):
        last_day = monthrange(month.year, month.month)[1]
        return month.replace(day=min(renewal_day, last_day))

    month = today.replace(day=1)
    if today < renewal(month):
        month = (month - timedelta(days=1)).replace(day=1)
    next_month = (month + timedelta(days=31)).replace(day=1)
    return tuple(datetime.combine(renewal(m), datetime.min.time(), UTC) for m in (month, next_month))


def read_openai_credit_usage(key, now, renewal_day):
    start, reset = billing_cycle(now.date(), renewal_day)
    spend = Decimal(0)
    start_ts, end_ts = int(start.timestamp()), int(now.timestamp())
    if end_ts > start_ts:
        for bucket in pages("costs", key, start_ts, end_ts):
            for result in bucket["results"]:
                amount = result["amount"]
                if amount["currency"].lower() != "usd":
                    raise ValueError("OpenAI returned a non-USD cost bucket")
                spend += amount["value"]
    return float(spend / OPENAI_GRANT_USD * 100), reset


def read_openrouter_credit_usage(key):
    request = Request("https://openrouter.ai/api/v1/credits", headers={"Authorization": f"Bearer {key}"})
    with urlopen(request, timeout=20) as response:
        credits = json.load(response, parse_float=Decimal)["data"]
    balance = credits["total_credits"] - credits["total_usage"]
    return float((1 - balance / 20) * 100), None


def publish_credit_quota(provider, now, read_usage):
    try:
        used_percent, reset = read_usage()
        expires = now + timedelta(hours=2)
        if reset is not None:
            expires = min(expires, reset)
        snapshot = {"used_percent": used_percent, "expires_at": expires.isoformat()}
        if reset is not None:
            snapshot["resets_at"] = reset.isoformat()
        path = CREDIT_QUOTAS / f"{provider}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(snapshot, allow_nan=False), encoding="utf-8")
        tmp.replace(path)
    except HTTPError as error:
        print(f"{provider} quota request failed: HTTP {error.code}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"{provider} quota collection failed: {type(error).__name__}")


def run():
    key = os.environ["OPENAI_ADMIN_KEY"].strip()
    renewal_setting = os.getenv("OPENAI_RENEWAL_DAY", "").strip()
    renewal_day = int(renewal_setting) if renewal_setting.isdecimal() else 0
    openrouter_key = os.getenv("OPENROUTER_MANAGEMENT_KEY", "").strip()
    while True:
        now = datetime.now(UTC)
        today = now.date()
        if 1 <= renewal_day <= 31:
            publish_credit_quota("openai", now, lambda: read_openai_credit_usage(key, now, renewal_day))
        if openrouter_key:
            publish_credit_quota("openrouter", now, lambda: read_openrouter_credit_usage(openrouter_key))
        try:
            collect(key, DIRECTORY, today)
            cutoff = day_path(DIRECTORY, today - timedelta(days=60)).name
            for path in DIRECTORY.glob(f"{PREFIX}????-??-??.jsonl"):
                if path.name < cutoff:
                    path.unlink()
        except HTTPError as error:
            print(f"OpenAI organization request failed: HTTP {error.code}")
        except (URLError, OSError, ValueError, KeyError) as error:
            print(f"OpenAI organization collection failed: {type(error).__name__}")
        time.sleep(3600)


if __name__ == "__main__":
    run()
