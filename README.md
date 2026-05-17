# MMJ Dashboard

A local Flask dashboard for Florida medical marijuana patients. Pulls live data from the OMMU (Office of Medical Marijuana Use) patient portal and Florida dispensary deal pages, displaying everything in one place in your browser.

## Features

- Purchase limits remaining per route (Inhalation, Smoking, Edibles, Oral, Sublingual, Topical)
- Card expiration date and card ID number
- Prescription order history
- Current deals from 9 Florida dispensaries
- Dispensary visit check-in log
- Credentials stored encrypted locally — nothing leaves your machine

## Setup

```bash
bash setup.sh
```

Installs a Python virtualenv, all dependencies, and Playwright's Chromium browser.

## Running

```bash
bash run.sh
```

Then open **http://localhost:5050** in your browser. Enter your OMMU portal credentials on first run; they're saved encrypted and reused on subsequent launches.

## How it works

1. Logs into `mmuregistry.flhealth.gov` via headless Chromium (handles reCAPTCHA)
2. Extracts the session cookie, then switches to direct HTTP calls against the portal's internal REST API (`/wapi/api/`) for all patient data — no HTML scraping
3. Scrapes dispensary deal pages with Playwright for sites that require JavaScript rendering
4. Caches everything to `data/cache.json` so the dashboard loads instantly on next start

## Dependencies

- Python 3.9+
- `flask`, `cryptography`, `requests`, `beautifulsoup4`, `playwright` (all installed by `setup.sh`)
- Chromium (installed automatically by Playwright)

## Security notes

- Runs on `127.0.0.1:5050` only — not accessible from the network
- Credentials encrypted with Fernet (AES-128-CBC) using a machine-local key at `data/local.key`
- `data/` is gitignored — keys, credentials, and cached patient data are never committed
