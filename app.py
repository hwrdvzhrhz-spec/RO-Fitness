"""
Midgard Aero — Full-Stack FastAPI + Live Garmin Connect Sync Server
Serves index.html at '/' and provides POST /api/garmin/sync for live Garmin data.
"""
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from garminconnect import Garmin

load_dotenv()

app = FastAPI(title="Midgard Aero Garmin Bridge", version="1.0.0")

allowed = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
INDEX_HTML = BASE_DIR / "index.html"
TOKEN_DIR = Path(os.getenv("GARMIN_TOKEN_DIR", "/tmp/garmin_tokens"))
APP_API_TOKEN = os.getenv("APP_API_TOKEN", "")


def get_garmin_client() -> Garmin:
    email = os.getenv("GARMIN_EMAIL")
    password = os.getenv("GARMIN_PASSWORD")
    if not email or not password:
        raise HTTPException(
            status_code=500,
            detail="GARMIN_EMAIL and GARMIN_PASSWORD environment variables are not set.",
        )

    client = Garmin(email, password)
    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    try:
        client.login(str(TOKEN_DIR))
    except Exception:
        client.login()
        try:
            client.garth.dump(str(TOKEN_DIR))
        except Exception:
            pass
    return client


def map_sport(activity_type_key: str) -> str:
    key = (activity_type_key or "").lower()
    if any(k in key for k in ("run", "trail", "treadmill", "track")):
        return "Run"
    if any(k in key for k in ("cycl", "bik", "ride", "virtual_ride", "indoor_cycling")):
        return "Ride"
    return "Strength"


@app.get("/")
def serve_frontend():
    if not INDEX_HTML.exists():
        raise HTTPException(status_code=404, detail="index.html not found")
    return FileResponse(INDEX_HTML)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "midgard-aero-garmin-bridge"}


@app.post("/api/garmin/sync")
def sync_garmin(
    days: int = Query(default=42, ge=7, le=90),
    x_api_token: Optional[str] = Header(default=None),
):
    if APP_API_TOKEN and x_api_token != APP_API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid X-API-Token")

    client = get_garmin_client()
    today = date.today()
    start_date = today - timedelta(days=days - 1)

    # 1. Pull Garmin activities
    raw_activities = client.get_activities_by_date(
        start_date.isoformat(), today.isoformat()
    )
    activities = []
    for idx, a in enumerate(raw_activities or []):
        sport_key = (a.get("activityType") or {}).get("typeKey", "")
        sport = map_sport(sport_key)
        start_local = str(a.get("startTimeLocal") or today.isoformat())[:10]
        dur_sec = float(a.get("duration") or 0)
        dur_min = max(1, round(dur_sec / 60.0))
        dist_km = round(float(a.get("distance") or 0) / 1000.0, 2)
        avg_hr = round(float(a.get("averageHR") or 0)) or None
        norm_power = round(float(a.get("normPower") or a.get("avgPower") or 0)) or None
        max_20m_power = round(float(a.get("max20MinPower") or 0)) or norm_power
        tss = round(float(a.get("activityTrainingLoad") or (dur_min * 1.1)))
        pace_sec = round(dur_sec / dist_km) if (sport == "Run" and dist_km > 0.5) else None

        activities.append(
            {
                "id": f"garmin_{a.get('activityId', idx)}",
                "date": start_local,
                "type": sport,
                "title": a.get("activityName") or f"Garmin {sport}",
                "dur": dur_min,
                "dist": dist_km,
                "hr": avg_hr,
                "p20": max_20m_power if sport == "Ride" else None,
                "p5": round(max_20m_power * 1.17) if (sport == "Ride" and max_20m_power) else None,
                "pace": pace_sec,
                "best30Pace": pace_sec if (sport == "Run" and dur_min >= 20) else None,
                "tss": max(5, tss),
                "loc": "Garmin Connect Live",
            }
        )

    # 2. Pull recent 14 days of Garmin physiological/recovery metrics (HRV, Sleep, RHR, Body Battery)
    wellness = []
    for offset in range(min(days, 14) - 1, -1, -1):
        d = (today - timedelta(days=offset)).isoformat()
        hrv_val, sleep_hrs, rhr_val, bb_val = 65, 7.2, 52, 75
        try:
            hrv_data = client.get_hrv_data(d) or {}
            hrv_summary = hrv_data.get("hrvSummary") or {}
            if hrv_summary.get("lastNightAvg"):
                hrv_val = round(float(hrv_summary["lastNightAvg"]))
        except Exception:
            pass
        try:
            sleep_data = client.get_sleep_data(d) or {}
            daily_sleep = sleep_data.get("dailySleepDTO") or {}
            if daily_sleep.get("sleepTimeSeconds"):
                sleep_hrs = round(float(daily_sleep["sleepTimeSeconds"]) / 3600.0, 1)
        except Exception:
            pass
        try:
            stats = client.get_stats(d) or {}
            if stats.get("restingHeartRate"):
                rhr_val = round(float(stats["restingHeartRate"]))
            if stats.get("bodyBatteryMostRecentValue"):
                bb_val = round(float(stats["bodyBatteryMostRecentValue"]))
        except Exception:
            pass

        wellness.append(
            {
                "date": d,
                "hrv": hrv_val,
                "rhr": rhr_val,
                "sleep": sleep_hrs,
                "bodyBattery": bb_val,
            }
        )

    return {
        "syncedAt": today.isoformat(),
        "activities": activities,
        "wellness": wellness,
    }


import json
import urllib.request
from pydantic import BaseModel


class GeminiChatRequest(BaseModel):
    prompt: str
    context: str = ""
    model: str = "gemini-2.5-flash"


@app.post("/api/gemini/chat")
def gemini_chat(
    req: GeminiChatRequest,
    x_api_token: Optional[str] = Header(default=None),
):
    if APP_API_TOKEN and x_api_token != APP_API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid X-API-Token")

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY environment variable is not set on the server.",
        )

    allowed_models = {"gemini-2.5-flash", "gemini-2.5-pro"}
    model = req.model if req.model in allowed_models else "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"

    sys_text = (
        "You are Midgard Aero's endurance sports coach, aviation fatigue specialist, and sports nutritionist "
        "for a Singapore-based commercial pilot. Give concise, practical, actionable guidance using exact paces, "
        "wattages, macros, Singapore heat adjustments, and jet-lag strategies based on the athlete's live data:\n\n"
        + req.context
    )
    payload = json.dumps({
        "system_instruction": {"parts": [{"text": sys_text}]},
        "contents": [{"role": "user", "parts": [{"text": req.prompt}]}],
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            reply = "\n".join(p.get("text", "") for p in parts if p.get("text"))
            return {"reply": reply or "No response returned from Gemini."}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}")
