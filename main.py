#!/usr/bin/env python3
"""
Parallel RDAP domain availability checker with TLD and pronounceable pattern support.

Usage:
    python3 main.py --length 4 --workers 15
    python3 main.py --length 4 --workers 15 --resume
    python3 main.py --pattern CVCV --tld ovh --workers 10
    python3 main.py --pattern CVCVC --tld com --clean --max-checks 2000

Pattern tokens:
    C = consonants (or clean consonants without q,x,j,z when --clean is set)
    V = vowels (aeiou)
    L = lowercase letters (a-z)
    D = digits (0-9)
    Any other lowercase alphanumeric character or '-' is treated as a literal.
"""

import argparse
import itertools
import json
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

RDAP_ENDPOINTS = {
    "com": "https://rdap.verisign.com/com/v1/domain/{}",
    "net": "https://rdap.verisign.com/net/v1/domain/{}",
    "org": "https://rdap.publicinterestregistry.org/rdap/domain/{}",
    "ovh": "https://rdap.nic.ovh/domain/{}",
    "in": "https://rdap.nixiregistry.in/rdap/domain/{}",
    "cc": "https://tld-rdap.verisign.com/cc/v1/domain/{}",
    "xyz": "https://rdap.centralnic.com/xyz/domain/{}",
    "dev": "https://pubapi.registry.google/rdap/domain/{}",
    "app": "https://pubapi.registry.google/rdap/domain/{}",
}

VOWELS = "aeiou"
CONSONANTS = "bcdfghjklmnpqrstvwxyz"
CLEAN_CONSONANTS = "bcdfghklmnprstvwyz"  # omits q, x, j
LETTERS = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"

PROGRESS_FILE = "domain_progress_{}.json"
RESULTS_FILE = "available_domains.txt"

progress_lock = threading.Lock()
results_lock = threading.Lock()
checked_count = 0


def resolve_rdap_template(tld):
    """Return RDAP domain URL template for a TLD, falling back to IANA bootstrap."""
    tld = tld.lower().lstrip(".")
    if tld in RDAP_ENDPOINTS:
        return RDAP_ENDPOINTS[tld]

    with urllib.request.urlopen("https://data.iana.org/rdap/dns.json", timeout=10) as r:
        data = json.loads(r.read())
    for tlds_list, urls in data.get("services", []):
        if tld in tlds_list and urls:
            base = urls[0].rstrip("/")
            return f"{base}/domain/{{}}"
    raise ValueError(f"No RDAP server found in IANA bootstrap for .{tld}")


def check_domain(fqdn, rdap_template):
    """Return True if available (404), False if taken (200), None if inconclusive."""
    url = rdap_template.format(fqdn)
    req = urllib.request.Request(url, headers={"User-Agent": "domain-checker/1.1"})
    try:
        with urllib.request.urlopen(req, timeout=10):
            return False
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return True
        if e.code == 429:
            time.sleep(5)
            return None
        return None
    except Exception:
        return None


def build_positions(length, charset, pattern, clean):
    """Return list of character pools per position."""
    if not pattern:
        return [charset] * length

    c_pool = CLEAN_CONSONANTS if clean else CONSONANTS
    mapping = {
        "C": c_pool,
        "V": VOWELS,
        "L": LETTERS,
        "D": DIGITS,
    }
    pools = []
    for ch in pattern:
        if ch in mapping:
            pools.append(mapping[ch])
        else:
            pools.append(ch)
    return pools


def total_combinations(pools):
    total = 1
    for p in pools:
        total *= len(p)
    return total


def combo_at(pools, index):
    """Compute the index-th combination without materializing all combinations."""
    chars = []
    rem = index
    for p in reversed(pools):
        base = len(p)
        chars.append(p[rem % base])
        rem //= base
    return "".join(reversed(chars))


def worker(index, fqdn, rdap_template, output_file):
    global checked_count
    result = check_domain(fqdn, rdap_template)

    if result is True:
        with results_lock:
            print(f"AVAILABLE: {fqdn}")
            with open(output_file, "a") as f:
                f.write(f"{fqdn}\n")

    with progress_lock:
        checked_count += 1
        if checked_count % 100 == 0:
            print(f"  ...checked {checked_count}")

    return index, result


def progress_key(args):
    if args.tld == "com" and not args.pattern and not args.clean:
        return str(args.length)
    tag = args.pattern if args.pattern else f"len{args.length}"
    if args.clean:
        tag += "_clean"
    return f"{args.tld}_{tag}"


def load_progress(key):
    try:
        with open(PROGRESS_FILE.format(key)) as f:
            return json.load(f)["last_index"]
    except FileNotFoundError:
        return -1


def save_progress(key, index):
    with open(PROGRESS_FILE.format(key), "w") as f:
        json.dump({"last_index": index}, f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--length", type=int, help="Domain label length (required unless --pattern is set)")
    parser.add_argument("--pattern", help="Brandable pattern e.g. CVCV, CVCVC, CVCCV")
    parser.add_argument("--tld", default="com", help="Top-level domain (default: com)")
    parser.add_argument("--clean", action="store_true", help="Omit q, x, j from C pattern consonants")
    parser.add_argument("--charset", default=LETTERS)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-checks", type=int, default=5000)
    parser.add_argument("--workers", type=int, default=15, help="Concurrent threads (default 15)")
    parser.add_argument("--output", default=RESULTS_FILE, help="Output file for available domains")
    args = parser.parse_args()

    if not args.pattern and not args.length:
        parser.error("Either --length or --pattern must be provided.")

    tld = args.tld.lower().lstrip(".")
    rdap_template = resolve_rdap_template(tld)
    pools = build_positions(args.length, args.charset, args.pattern, args.clean)
    total = total_combinations(pools)
    key = progress_key(args)

    start_index = load_progress(key) + 1 if args.resume else 0
    end_index = min(start_index + args.max_checks, total)

    if start_index >= total:
        print(f"Scan already complete ({total} total combinations).")
        return

    label_desc = f"pattern {args.pattern}" if args.pattern else f"length {args.length}"
    print(f"Scanning .{tld} ({label_desc}): indices {start_index}-{end_index-1} of {total} total")
    print(f"Using {args.workers} parallel workers\n")

    max_done = start_index - 1

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {
                pool.submit(worker, i, f"{combo_at(pools, i)}.{tld}", rdap_template, args.output): i
                for i in range(start_index, end_index)
            }
            for future in as_completed(futures):
                idx, _ = future.result()
                if idx > max_done:
                    max_done = idx
                    if idx % 50 == 0:
                        save_progress(key, max_done)
    except KeyboardInterrupt:
        print("\nInterrupted; saving progress...")
    finally:
        if max_done >= start_index:
            save_progress(key, max_done)

    print(f"\nDone. Checked {checked_count} domains this run.")
    print(f"Results (if any) saved to {args.output}")
    print(f"Re-run with --resume to continue from index {max_done + 1}")


if __name__ == "__main__":
    main()
