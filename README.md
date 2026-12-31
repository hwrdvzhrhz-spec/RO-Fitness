# Midgard Aero — Self-Hosting Guide (Live Garmin Connect Sync + Pilot Roster)

This bundle hosts both the Ragnarok Online–themed web app (`index.html`) and the Python FastAPI Garmin Connect bridge (`app.py`) as **one single web service** in Singapore (`region: singapore`).

## Option 1: Deploy to Render (Recommended, Free Tier)
1. Unzip this folder and push the files to a **private** GitHub repository.
2. Sign in to [render.com](https://render.com), click **New + → Blueprint** (or **Web Service**), and connect your GitHub repo.
3. Render automatically detects `render.yaml` (Singapore region). Enter your secret environment variables:
   - `GARMIN_EMAIL` — your Garmin Connect email
   - `GARMIN_PASSWORD` — your Garmin Connect password
   - `APP_API_TOKEN` — copy the auto-generated secret token (or set your own)
4. Click **Deploy**. Once live (e.g. `https://midgard-aero.onrender.com`), open that URL in your browser.
5. In the app, go to **Garmin Kafra**, enter your live HTTPS URL and `APP_API_TOKEN`, click **Save Endpoint**, then click **Live Garmin Connect Sync**.

## Option 2: Deploy to Railway or Fly.io (Docker)
- This bundle includes a ready-to-run `Dockerfile`.
- Upload to Railway (`railway up`) or Fly.io (`fly launch --region sin`), set `GARMIN_EMAIL`, `GARMIN_PASSWORD`, and `APP_API_TOKEN` as secrets, and open your assigned HTTPS URL.

## Uploading Your Pilot Roster
- Go to **Flight Roster** and either:
  - Click **Upload .ICS / .CSV** to import your crew portal calendar export (`.ics`) or a `.csv` file (use **Sample CSV** to grab the exact column template), or
  - Paste copied lines from your roster PDF/email into **Quick Paste Airline Roster** (e.g. `2027-01-02 SQ638 SIN-NRT Layover`) and click **Parse & Apply**.
