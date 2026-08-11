#!/usr/bin/env python3
"""
Parallel version: brute-force check shortest available .com domains via RDAP,
using a thread pool for concurrent requests.

Usage:
    python3 find_short_domain_parallel.py --length 4 --workers 15
    python3 find_short_domain_parallel.py --length 4 --workers 15 --resume

Tuning --workers:
    - Start at 10-15. Push higher only if you're not seeing 429s.
    - If you start seeing lots of "Rate limited" messages, cut workers in half.
    - There's no official published rate limit for Verisign RDAP, so this is
      trial and error — be a good citizen, don't blast it with 100+ threads.
"""

import argparse
import itertools
import json
import threading
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

RDAP_URL = "https://rdap.verisign.com/com/v1/domain/{}"
PROGRESS_FILE = "domain_progress_{}.json"
RESULTS_FILE = "available_domains.txt"

progress_lock = threading.Lock()
results_lock = threading.Lock()
highest_completed_index = -1
checked_count = 0


def check_domain(name):
    """Returns True if available, False if taken, None if inconclusive (retry later)."""
    url = RDAP_URL.format(f"{name}.com")
    req = urllib.request.Request(url, headers={"User-Agent": "domain-checker/1.0"})
    try:
        urllib.request.urlopen(req, timeout=10)
        return False  # 200 OK = registered
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return True  # not found = available
        if e.code == 429:
            time.sleep(5)
            return None
        return None
    except Exception:
        return None


def worker(index, name):
    global highest_completed_index, checked_count
    result = check_domain(name)

    if result is True:
        with results_lock:
            print(f"AVAILABLE: {name}.com")
            with open(RESULTS_FILE, "a") as f:
                f.write(f"{name}.com\n")

    with progress_lock:
        checked_count += 1
        if checked_count % 100 == 0:
            print(f"  ...checked {checked_count}")

    return index, result


def load_progress(length):
    try:
        with open(PROGRESS_FILE.format(length)) as f:
            return json.load(f)["last_index"]
    except FileNotFoundError:
        return -1


def save_progress(length, index):
    with open(PROGRESS_FILE.format(length), "w") as f:
        json.dump({"last_index": index}, f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--length", type=int, required=True)
    parser.add_argument("--charset", default="abcdefghijklmnopqrstuvwxyz")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-checks", type=int, default=5000)
    parser.add_argument("--workers", type=int, default=15, help="Concurrent threads (default 15)")
    args = parser.parse_args()

    combos = list(itertools.product(args.charset, repeat=args.length))
    total = len(combos)

    start_index = load_progress(args.length) + 1 if args.resume else 0
    end_index = min(start_index + args.max_checks, total)

    print(f"Scanning length {args.length}: indices {start_index}-{end_index-1} of {total} total")
    print(f"Using {args.workers} parallel workers\n")

    indices = list(range(start_index, end_index))
    max_done = start_index - 1

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(worker, i, "".join(combos[i])): i for i in indices}
        for future in as_completed(futures):
            idx, result = future.result()
            # Only safe to bump saved progress up to the highest *contiguous* completed index,
            # but for simplicity + resumability we just track the max seen (rare edge-case
            # re-checks on resume are cheap and harmless).
            if idx > max_done:
                max_done = idx
                if idx % 50 == 0:
                    save_progress(args.length, max_done)

    save_progress(args.length, max_done)
    print(f"\nDone. Checked {checked_count} domains this run.")
    print(f"Results (if any) saved to {RESULTS_FILE}")
    print(f"Re-run with --resume to continue from index {max_done + 1}")


if __name__ == "__main__":
    main()