#!/usr/bin/env python3
"""Compare a pull request's check runs with the base branch's active rulesets."""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request


API = "https://api.github.com/repos/matwol/mailrise-image"


def get_json(path):
    request = urllib.request.Request(
        API + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "mailrise-required-checks-diagnostic",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def get_pages(path, key=None):
    page = 1
    while True:
        separator = "&" if "?" in path else "?"
        data = get_json(f"{path}{separator}per_page=100&page={page}")
        items = data[key] if key else data
        yield from items
        if len(items) < 100:
            return
        page += 1


def check_requirements(rules, check_runs):
    required = [
        check
        for rule in rules
        if rule["type"] == "required_status_checks"
        for check in rule["parameters"]["required_status_checks"]
    ]
    if not required:
        print("No required status checks found in active rulesets.", file=sys.stderr)
        return False

    success = True
    for requirement in required:
        name = requirement["context"]
        app_id = requirement.get("integration_id")
        matches = [
            check for check in check_runs
            if check["name"] == name
            and (app_id is None or (check.get("app") or {}).get("id") == app_id)
        ]
        if not matches:
            print(f"MISSING: {name} (expected app ID: {app_id})")
            success = False
            continue
        check = matches[0]
        result = check["conclusion"] or check["status"]
        print(f"{name}: {result}")
        if check["status"] != "completed" or result not in ("success", "neutral", "skipped"):
            success = False
    return success


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print(f"Usage: python3 {sys.argv[0]} PULL_REQUEST_NUMBER", file=sys.stderr)
        return 2
    try:
        pr = get_json(f"/pulls/{sys.argv[1]}")
        branch = urllib.parse.quote(pr["base"]["ref"], safe="")
        sha = pr["head"]["sha"]
        rules = list(get_pages(f"/rules/branches/{branch}"))
        checks = list(get_pages(f"/commits/{sha}/check-runs?filter=latest", "check_runs"))
        print(f"PR #{sys.argv[1]}: {sha} -> {pr['base']['ref']}")
        print("Checking active rulesets against check runs; legacy branch protection and commit statuses are not included.")
        return 0 if check_requirements(rules, checks) else 1
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as error:
        print(f"Could not inspect GitHub checks: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
