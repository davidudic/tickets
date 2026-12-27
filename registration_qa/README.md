# Registration regression suite

Run from this directory with Python 3.9+ and synthetic fixtures only.

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m playwright install chromium
    .venv/bin/python run.py
    .venv/bin/python check_proxy.py
    .venv/bin/python run.py --fail-first --pause 0 0

Append --chrome to use installed Google Chrome. The proxy smoke test expects
the five bundled cases. To test a separate local HTTP proxy, pass
--proxy-port PORT to run.py. It must permit loopback destinations.

Use --csv FILE with the exact cases.csv header. Keep telephone numbers as text.
Expected outcomes are queued or the first rejected field in name, address,
phone, email order. The sandbox accepts ten digits and example.test addresses.
Each attempt starts an empty loopback application and browser context.
The challenge hook clicks a mock widget. No provider key is needed.
The suite runs sequentially and does not measure concurrent capacity.

--pause MIN MAX specifies milliseconds between actions. --seed controls the
random sequence. --fail-first resets the first account request per case.
--retries 0 disables the single retry on execution errors. Assertion failures
are final. Exit codes are 0 for success, 1 for failed cases and 2 for setup errors.

Keep the original CSV for replay. Owner-only JSONL files in runs/ reference
its SHA-256 digest and one-based data row. They include options, timings,
pauses, response codes, validation outcomes and errors. Logs are plaintext.
Remove old files according to your local retention policy.
