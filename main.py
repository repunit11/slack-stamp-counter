import argparse
import csv
import datetime as dt
import sys
from typing import Dict, Iterable, List

import requests

SLACK_API_BASE = "https://slack.com/api"

START_ISO = "2025-01-01"
END_ISO = "2025-12-31T23:59:59"

BRANCH_CHANNELS = [
    "branch_bkc",
    "branch_京女",
    "branch_奈良女",
    "branch_茨城大",
    "branch_金沢大",
    "branch_明学",
    "branch_同女",
    "branch_駒大_all",
    "branch_京大",
    "branch_apu",
    "branch_同志社",
    "branch_福女",
    "branch_東大",
    "branch_兵庫県立",
    "branch_成蹊",
    "branch_埼大_all",
    "branch_お茶",
    "branch_宮学",
    "branch_東女",
    "branch_本女",
    "branch_長大_all",
    "branch_筑波_全体",
    "branch_府大_mtg",
]

DISTRICT_CHANNELS = [
    "area_east_関東_all",
    "area_west_関西",
    "area_中四国九州",
]

ALL_CHANNELS = [
    "studyfortwo_all",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aggregate Slack stamp(reaction) usage in fixed settings.",
    )
    parser.add_argument("--token", required=True, help="Slack Bot/User token (xoxb-...)")
    return parser.parse_args()


def parse_datetime(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value)


def to_epoch_seconds(timestamp: dt.datetime) -> float:
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=dt.timezone.utc)
    return timestamp.timestamp()


def slack_get(session: requests.Session, method: str, token: str, params: Dict) -> Dict:
    url = f"{SLACK_API_BASE}/{method}"
    headers = {"Authorization": f"Bearer {token}"}
    resp = session.get(url, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok", False):
        error = data.get("error", "unknown_error")
        needed = data.get("needed") or data.get("required_scopes")
        provided = data.get("provided")
        detail_parts = []
        if needed:
            detail_parts.append(f"needed={needed}")
        if provided:
            detail_parts.append(f"provided={provided}")
        detail = f" ({'; '.join(detail_parts)})" if detail_parts else ""
        raise RuntimeError(f"Slack API error on {method}: {error}{detail}")
    return data


def fetch_channels(session: requests.Session, token: str) -> Iterable[Dict]:
    params = {
        "types": "public_channel",
        "limit": 200,
        "exclude_archived": True,
    }
    while True:
        data = slack_get(session, "conversations.list", token, params)
        for channel in data.get("channels", []):
            yield channel

        cursor = data.get("response_metadata", {}).get("next_cursor")
        if cursor:
            params["cursor"] = cursor
        else:
            break


def fetch_messages(
    session: requests.Session,
    token: str,
    *,
    channel_id: str,
    oldest: float,
    latest: float,
) -> Iterable[Dict]:
    params = {
        "channel": channel_id,
        "limit": 200,
        "oldest": oldest,
        "latest": latest,
        "inclusive": True,
    }

    while True:
        data = slack_get(session, "conversations.history", token, params)
        for message in data.get("messages", []):
            yield message

        cursor = data.get("response_metadata", {}).get("next_cursor")
        has_more = data.get("has_more")
        if cursor:
            params["cursor"] = cursor
        elif has_more:
            params["latest"] = data["messages"][-1]["ts"]
        else:
            break


def aggregate_reactions(messages: Iterable[Dict]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for message in messages:
        for reaction in message.get("reactions", []):
            name = reaction.get("name")
            if not name:
                continue
            count = int(reaction.get("count", 0))
            counts[name] = counts.get(name, 0) + count
    return counts


def write_csv(path: str, counts: Dict[str, int]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["reaction", "count"])
        for name, total in sorted(counts.items(), key=lambda kv: kv[1], reverse=True):
            writer.writerow([name, total])


def main() -> None:
    args = parse_args()

    start_dt = parse_datetime(START_ISO)
    end_dt = parse_datetime(END_ISO)
    if end_dt < start_dt:
        raise SystemExit("end must be >= start")

    oldest = to_epoch_seconds(start_dt)
    latest = to_epoch_seconds(end_dt)

    group_names = {
        "branch": set(BRANCH_CHANNELS),
        "district": set(DISTRICT_CHANNELS),
        "all": set(ALL_CHANNELS),
    }

    session = requests.Session()
    print("Listing channels...", file=sys.stderr)
    channels = list(fetch_channels(session, args.token))
    print(f"Found {len(channels)} channels", file=sys.stderr)
    selected_channels = []
    for channel in channels:
        name = channel.get("name")
        if name in group_names["branch"] or name in group_names["district"] or name in group_names["all"]:
            selected_channels.append(channel)
    print(f"Selected {len(selected_channels)} channels", file=sys.stderr)

    total_counts = {
        "branch": {},
        "district": {},
        "all": {},
    }

    for idx, channel in enumerate(selected_channels, 1):
        channel_id = channel.get("id")
        channel_name = channel.get("name")
        print(f"[{idx}/{len(selected_channels)}] Fetching {channel_name} ({channel_id})", file=sys.stderr)
        groups = [
            group
            for group, names in group_names.items()
            if channel_name in names
        ]
        if not groups:
            continue

        messages = fetch_messages(
            session,
            args.token,
            channel_id=channel_id,
            oldest=oldest,
            latest=latest,
        )
        counts = aggregate_reactions(messages)

        for group in groups:
            target = total_counts[group]
            for name, count in counts.items():
                target[name] = target.get(name, 0) + count

    outputs = {
        "branch": "reactions_branch.csv",
        "district": "reactions_district.csv",
        "all": "reactions_all.csv",
    }
    for group, path in outputs.items():
        write_csv(path, total_counts[group])

    print(
        "Done. Wrote "
        f"{len(total_counts['branch'])}/{len(total_counts['district'])}/"
        f"{len(total_counts['all'])} reactions to "
        f"{outputs['branch']}, {outputs['district']}, {outputs['all']}"
    )


if __name__ == "__main__":
    main()
