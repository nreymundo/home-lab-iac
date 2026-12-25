import json
import math
import re
from collections import defaultdict
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

ONWATCH = "http://127.0.0.1:9211"
LOCAL_HTTP = build_opener(ProxyHandler({}))
MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
PROVIDERS = {"codex": "Codex", "zai": "Z.ai", "mistral": "Mistral"}
CREDIT_QUOTAS = Path("/credit-quotas")
WINDOWS = {
    "five_hour": ("session", "5-hour limit"),
    "seven_day": ("weekly", "Weekly limit"),
    "code_review": ("other", "Review requests"),
    "openrouter_wallet": ("other", "Wallet balance"),
    "openai_grant": ("monthly", "Remaining grant (estimate)"),
    "tokens": ("other", "Tokens"),
    "time": ("other", "Time"),
    "session_usage": ("session", "Session usage"),
    "weekly_usage": ("weekly", "Weekly usage"),
    "monthly_included_usage": ("monthly", "Monthly included usage"),
    "api_included": ("monthly", "Included API"),
    "vibe_included": ("monthly", "Included Vibe Code"),
}
SAMPLE = re.compile(r'onwatch_quota_(utilization_percent|reset_timestamp_seconds)\{([^}]+)\}\s+(\S+)')
LABEL = re.compile(r'(\w+)="([a-z0-9_-]+)"')


def read_onwatch(path):
    with LOCAL_HTTP.open(ONWATCH + path, timeout=3) as response:
        body = response.read(MAX_SNAPSHOT_BYTES + 1)
    if len(body) > MAX_SNAPSHOT_BYTES:
        raise ValueError("onWatch snapshot exceeds size limit")
    return body


def quota_window(key, percent, reset=None, remaining_usd=None):
    kind, label = WINDOWS[key]
    window = {"id": key, "kind": kind, "label": label, "usedPercent": min(100, max(0, percent))}
    if remaining_usd is not None:
        window["remainingUsd"] = remaining_usd
    if reset:
        window["resetsAt"] = reset.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return window


def metrics_accounts(metrics):
    used, resets = {}, {}
    for line in metrics.splitlines():
        match = SAMPLE.fullmatch(line)
        if match is None:
            continue
        metric, raw_labels, raw_value = match.groups()
        labels = dict(LABEL.findall(raw_labels))
        provider, account, quota = (labels.get(name) for name in ("provider", "account_id", "quota_type"))
        if provider not in PROVIDERS or not account or quota not in WINDOWS:
            continue
        value = float(raw_value)
        if not math.isfinite(value):
            continue
        if metric == "utilization_percent":
            used[provider, account, quota] = value
        elif 0 < value < 253402300800:
            resets[provider, account, quota] = datetime.fromtimestamp(value, UTC)

    accounts = defaultdict(list)
    for (provider, account, quota), percent in sorted(used.items()):
        accounts[provider, account].append(quota_window(quota, percent, resets.get((provider, account, quota))))
    return [
        {
            "id": f"{provider}:{account}",
            "label": f"Codex (account {account})" if provider == "codex" else PROVIDERS[provider],
            "windows": windows,
        }
        for (provider, account), windows in accounts.items()
    ]


def ollama_accounts(summary):
    for card in summary["providers"] or []:
        if card["base_provider"] != "ollama" or card.get("stale"):
            continue
        windows = []
        for quota in card["quotas"]:
            key = quota["key"]
            limit = quota.get("limit", 0)
            if key not in WINDOWS or limit <= 0 or quota.get("is_stale"):
                continue
            percent = quota.get("used", 0) / limit * 100
            if not math.isfinite(percent):
                continue
            reset = datetime.fromisoformat(quota["reset_at"]) if quota.get("reset_at") else None
            windows.append(quota_window(key, percent, reset))
        if windows:
            yield {"id": "ollama", "label": "Ollama Cloud", "windows": windows}


def credit_accounts(now):
    for provider, label, key, reference_usd in (
        ("openrouter", "OpenRouter", "openrouter_wallet", 20.0),
        ("openai", "OpenAI API", "openai_grant", 100.0),
    ):
        try:
            snapshot = json.loads((CREDIT_QUOTAS / f"{provider}.json").read_text(encoding="utf-8"))
            if datetime.fromisoformat(snapshot["expires_at"]) <= now:
                continue
            reset = datetime.fromisoformat(snapshot["resets_at"]) if "resets_at" in snapshot else None
            remaining = snapshot["remaining_usd"]
            if type(remaining) not in (int, float) or not math.isfinite(remaining):
                continue
            remaining = max(0.0, remaining)
            percent = (reference_usd - remaining) / reference_usd * 100
            window = quota_window(key, percent, reset, remaining_usd=remaining)
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            continue
        yield {"id": provider, "label": label, "windows": [window]}


def quota_snapshot():
    accounts = metrics_accounts(read_onwatch("/metrics").decode())
    accounts.extend(ollama_accounts(json.loads(read_onwatch("/api/menubar/summary"))))
    accounts.extend(credit_accounts(datetime.now(UTC)))
    return {"version": 1, "accounts": accounts}


class QuotaHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/quota":
            self.send_error(404)
            return
        try:
            body = json.dumps(quota_snapshot(), allow_nan=False).encode()
        except (OSError, ValueError, KeyError, TypeError):
            self.send_error(502, "onWatch quota unavailable")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code="-", size="-"):
        if code != 200:
            super().log_request(code, size)


if __name__ == "__main__":
    with ThreadingHTTPServer(("0.0.0.0", 9212), QuotaHandler) as server:
        server.serve_forever()
