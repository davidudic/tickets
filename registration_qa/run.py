"""Run sequential browser regressions against the bundled sandbox."""
import argparse
import csv
import hashlib
import json
import os
import random
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright
from sandbox import application

FIELDS = ('name', 'address', 'phone', 'email')


def sandbox_challenge(page):
    """Test-only hook for a deterministic challenge widget."""
    page.get_by_role('button', name='Sandbox challenge').click()


def journey(page, row, pause, log):
    for field in FIELDS:
        page.locator(f'input[name="{field}"]').fill(row[field])
        pause()

    def submit(button, endpoint):
        with page.expect_response(lambda r: urlsplit(r.url).path == endpoint) as response:
            page.get_by_role('button', name=button).click()
        result = response.value
        status = result.json()['status']
        log('backend', endpoint=endpoint, code=result.status, status=status)
        page.locator('output').filter(has_text=status).wait_for()
        return result.status, status

    code, status = submit('Create account', '/account')
    if code == 422:
        log('validation', field=status)
        return status if status in FIELDS else 'unexpected'
    if (code, status) != (201, 'created'):
        return 'unexpected'
    pause()
    sandbox_challenge(page)
    pause()
    return 'queued' if submit('Join queue', '/queue') == (200, 'queued') else 'unexpected'


def attempt(browser, row, args, log, rng, number):
    def pause():
        delay = rng.randint(*args.pause)
        log('pause', ms=delay)
        time.sleep(delay / 1000)

    with application() as origin, browser.new_context(service_workers='block') as context:
        context.set_default_timeout(4000)
        page = context.new_page()

        def route(request_route):
            url = request_route.request.url
            if not url.startswith(origin + '/'):
                return request_route.abort()
            if args.fail_first and number == 1 and url.endswith('/account'):
                return request_route.abort('connectionreset')
            request_route.continue_()

        page.route('**/*', route)
        page.on('requestfailed', lambda r: log('network_error', path=urlsplit(r.url).path,
                                               reason=r.failure))
        page.on('response', lambda r: log('response', path=urlsplit(r.url).path, code=r.status))
        page.on('pageerror', lambda e: log('browser_error', error=e.name))
        page.goto(origin)
        return journey(page, row, pause, log)


def run_case(browser, row, args, log, rng):
    for number in range(1, args.retries + 2):
        start = time.monotonic()
        log('attempt', number=number)
        try:
            actual = attempt(browser, row, args, log, rng, number)
        except (Error, OSError, ValueError, KeyError) as exc:
            log('exception', kind=type(exc).__name__, detail=str(exc).splitlines()[:1])
            actual = 'error'
        passed = actual == row['expected']
        log('result', actual=actual, passed=passed, elapsed_ms=round((time.monotonic()-start)*1000))
        if actual != 'error':  # Never retry a deterministic assertion mismatch.
            return passed
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=Path(__file__).with_name('cases.csv'))
    parser.add_argument('--pause', type=int, nargs=2, default=[50, 180])
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--retries', type=int, choices=[0, 1], default=1)
    parser.add_argument('--proxy-port', type=int, help='Local HTTP proxy port')
    parser.add_argument('--fail-first', action='store_true', help='Inject a connection reset')
    parser.add_argument('--chrome', action='store_true')
    args = parser.parse_args()
    if not 0 <= args.pause[0] <= args.pause[1] <= 10000:
        parser.error('Require 0 <= minimum <= maximum <= 10000 ms')
    if args.proxy_port is not None and not 1 <= args.proxy_port <= 65535:
        parser.error('Invalid proxy port')
    try:
        raw = args.csv.read_bytes()
        reader = csv.DictReader(raw.decode('utf-8-sig').splitlines(), strict=True)
        rows = list(reader)
        if reader.fieldnames != [*FIELDS, 'expected'] or not rows or any(
            None in row or None in row.values() or row['expected'] not in (*FIELDS, 'queued')
            for row in rows
        ):
            parser.error('Use the exact cases.csv schema and valid expected outcomes')
    except (OSError, UnicodeError, csv.Error) as exc:
        parser.error(str(exc))

    rng = random.Random(args.seed)
    proxy = None
    if args.proxy_port:
        proxy = dict(server=f'http://127.0.0.1:{args.proxy_port}', bypass='<-loopback>')
    os.umask(0o077)
    directory = Path(__file__).parent / 'runs'
    directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / f'{uuid.uuid4()}.jsonl'
    print(path)
    with path.open('x', encoding='utf8') as stream:
        case = 0

        def log(event, **data):
            print(json.dumps(dict(time=time.time(), case=case, event=event, **data)),
                  file=stream, flush=True)

        # Keep a digest and row index instead of duplicating personal data.
        log('configuration', options=vars(args) | {'csv': args.csv.name},
            sha256=hashlib.sha256(raw).hexdigest())
        passed = 0
        try:
            with sync_playwright() as driver:
                browser = driver.chromium.launch(proxy=proxy, channel='chrome' if args.chrome else None)
                for case, row in enumerate(rows, 1):
                    log('case', expected=row['expected'])
                    passed += run_case(browser, row, args, log, rng)
                browser.close()
        except Exception as exc:
            log('fatal', kind=type(exc).__name__, detail=str(exc)[:300])
            print('Run interrupted. See audit log.')
            return 2
        log('summary', passed=passed, total=len(rows))
        print(f'{passed}/{len(rows)} passed')
        return int(passed != len(rows))


if __name__ == '__main__':
    raise SystemExit(main())
