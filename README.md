# DomainChecker

DomainChecker is a Python-based, high-performance tool for brute-forcing and checking the availability of short `.com` domains. It queries the Verisign RDAP registry directly using a thread pool for concurrent, parallel execution, enabling you to quickly scan for available domains.

## Features

- **Concurrent Execution:** Uses parallel workers to speed up the process of checking domains.
- **Resumable:** Automatically tracks its progress. You can stop it at any time and resume exactly where you left off.
- **Customizable:** Allows you to specify the domain length, character set, and the number of workers.
- **Rate-Limit Aware:** Implements backoff when it detects HTTP 429 Too Many Requests.
- **Lightweight:** Uses only standard Python libraries. No external dependencies are required.

## Prerequisites

- Python 3.6 or higher.

## Installation

1. Clone or download this repository.
2. Navigate to the project directory:
   ```bash
   cd DomainChecker
   ```

## Usage

Run the main script `main.py` using Python 3.

### Basic Usage

To check for 4-letter domains using the default 15 workers:

```bash
python3 main.py --length 4
```

### Options

- `--length` **(Required)**: The length of the domain names to check (e.g., `4` for `abcd.com`).
- `--workers`: Number of concurrent threads to use. Default is `15`. If you get rate limited frequently, try lowering this number (e.g., `5` or `10`).
- `--resume`: Add this flag to resume a previously stopped run. The script saves progress in a local `domain_progress_{length}.json` file.
- `--charset`: Characters to generate domains from. Default is `abcdefghijklmnopqrstuvwxyz`.
- `--max-checks`: Maximum number of domains to check in one run. Default is `5000`.

### Examples

**Check 3-letter domains using only numbers, with 5 workers:**
```bash
python3 main.py --length 3 --charset 0123456789 --workers 5
```

**Resume a previous scan for 4-letter domains:**
```bash
python3 main.py --length 4 --resume
```

## Output

- **`available_domains.txt`**: All discovered available domains are appended to this file.
- **`domain_progress_{length}.json`**: Used internally by the script to track progress, allowing you to pause and resume.

## Important Note on Rate Limiting

The Verisign RDAP server will rate-limit you if you make too many requests too quickly. If you see numerous `Rate limited` or timeouts, cancel the script and run it again with a lower `--workers` count. Please use this tool responsibly!

## License

This project is open-source and available for anyone to use.
