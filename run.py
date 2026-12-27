"""Parallel QA runner for the bundled loopback application only."""
import argparse
import csv
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from playwright.sync_api import Error, sync_playwright
from registration_qa.sandbox import application

ROOT = Path(__file__).resolve().parent
FIELDS = ["name", "address", "phone", "email"]


def attempt(browser, row, reset, failures):
    with application() as origin, browser.new_context(service_workers="block") as ctx:
        ctx.set_default_timeout(4000)
        page = ctx.new_page()

        def intercept(route):
            url = route.request.url
            if not url.startswith(origin + "/"):
                return route.abort()
            if reset and url == origin + "/account":
                return route.abort("connectionreset")
            route.continue_()

        ctx.route("**/*", intercept)
        page.on("requestfailed", lambda req: failures.append(req.failure)
                if req.url in (origin + "/", origin + "/account", origin + "/queue") else None)
        page.goto(origin)
        for key in FIELDS:
            page.locator(f'input[name="{key}"]').fill(row[key])

        def submit(button, path):
            with page.expect_response(origin + path) as result:
                page.get_by_role("button", name=button).click()
            response = result.value
            status = response.json()["status"]
            page.locator("output").filter(has_text=status).wait_for()
            return response.status, status

        code, status = submit("Create account", "/account")
        if code == 422 and status in FIELDS:
            return status
        if (code, status) != (201, "created"):
            return "unexpected"
        page.locator("#challenge").click()
        return "queued" if submit("Join queue", "/queue") == (200, "queued") else "unexpected"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=Path, default=ROOT / "registration_qa/cases.csv")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--fail-first", action="store_true")
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames != FIELDS + ["expected"]:
            parser.error("Expected name,address,phone,email,expected")
        rows = list(reader)
    if not rows or any(None in r or r["expected"] not in FIELDS + ["queued"] for r in rows):
        parser.error("Missing or malformed cases")
    path = ROOT / "runs" / (uuid.uuid4().hex + ".jsonl")
    path.parent.mkdir(exist_ok=True, mode=0o700)
    lock = Lock()
    with open(path, "x", encoding="utf8", opener=lambda p, f: os.open(p, f, 0o600)) as audit:
        def run_case(item):
            index, row = item
            for number in (1, 2):
                start = time.monotonic()
                failures = []
                retry = False
                try:
                    with sync_playwright() as pw:
                        browser = pw.chromium.launch()
                        try:
                            actual = attempt(browser, row, args.fail_first and number == 1, failures)
                        finally:
                            browser.close()
                except Exception as exc:
                    actual = type(exc).__name__
                    retry = number == 1 and isinstance(exc, Error) and any(
                        reason in ("net::ERR_CONNECTION_RESET", "net::ERR_CONNECTION_REFUSED",
                                   "net::ERR_TIMED_OUT", "net::ERR_CONNECTION_CLOSED",
                                   "net::ERR_EMPTY_RESPONSE") for reason in failures)
                passed = actual == row["expected"]
                event = dict(timestamp=time.time(), row=index, attempt=number,
                             ms=round(1000 * (time.monotonic() - start)), network=failures,
                             expected=row["expected"], actual=actual, passed=passed, retry=retry)
                with lock:
                    print(json.dumps(event), file=audit, flush=True)
                if not retry:
                    return passed
                time.sleep(0.25)

        with ThreadPoolExecutor(args.workers) as pool:
            count = sum(pool.map(run_case, enumerate(rows, 1)))
    print(f"{count}/{len(rows)} passed  {path}")
    return int(count != len(rows))


if __name__ == "__main__":
    raise SystemExit(main())
