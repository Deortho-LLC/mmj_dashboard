# MMJ Dashboard

A local Flask dashboard for Florida medical marijuana patients. Logs into your own OMMU patient portal account and shows your purchase limits, card status, and order history in one place. Runs entirely on your own machine — nothing is sent to any third party.

## Features

- Purchase limits remaining per route (Inhalation, Smoking, Edibles, Oral, Sublingual, Topical)
- Medical marijuana card expiration date and days remaining
- Card ID number (masked to last 4 digits by default)
- Prescription order history
- Quick-link bookmarks to major Florida dispensary deal pages
- Local visit check-in log (never transmitted)
- Credentials and cached data encrypted at rest with a machine-local key

---

## Windows Setup

### Requirements
- Windows 10 or 11
- Python 3.9 or newer — download from [python.org](https://python.org/downloads)
  - **Important:** Check **"Add Python to PATH"** during installation

### Install
Open Command Prompt and run:

```
cd path\to\mmj_dashboard
python -m venv venv
venv\Scripts\activate
pip install flask cryptography requests beautifulsoup4 playwright
python -m playwright install chromium
```

If Playwright fails with a DLL error, install the Microsoft Visual C++ Redistributable:
[https://aka.ms/vs/17/release/vc_redist.x64.exe](https://aka.ms/vs/17/release/vc_redist.x64.exe)

### Running on Windows

Double-click **run.bat** to start the app. It will open minimized in your taskbar and automatically open Chrome to [http://localhost:5050](http://localhost:5050).

**Keep the Command Prompt window open (minimized is fine) while using the app.**

On first launch, enter your OMMU portal username and password. They are encrypted and saved for future use.

---

## Mac / Linux Setup

```
bash setup.sh
```

Then run:

```
bash run.sh
```

Open [http://localhost:5050](http://localhost:5050) in your browser.

---

## How It Works

1. Logs into [mmuregistry.flhealth.gov](https://mmuregistry.flhealth.gov) via headless Chromium (handles reCAPTCHA)
2. Extracts the session cookie, then switches to direct HTTPS calls against the portal's REST API
3. Caches encrypted patient data locally so the dashboard loads instantly on next launch
4. Visit check-ins are stored locally and never leave your machine

## Security Notes

- Binds to `127.0.0.1:5050` only — not accessible from your network
- Credentials encrypted with Fernet (AES-128-CBC) using a machine-local key
- `data/` is gitignored — keys, credentials, and cached data are never committed

## Disclaimer

This software is for personal use by Florida medical marijuana patients accessing their own OMMU account. Not affiliated with the Florida Department of Health or any dispensary. You are responsible for complying with the OMMU portal's terms of use.

The app accesses undocumented internal API endpoints using your authenticated session. The portal operator may change or restrict access at any time.

No warranty of any kind. See LICENSE for full terms.

## License

MIT — see LICENSE.
