#!/usr/bin/env python3
"""Actualiza datos de Matamoras23 FC desde los endpoints públicos de EA."""
import json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "live.json"
BASE = "https://proclubs.ea.com/api/fc"
PLATFORM = "common-gen5"
CLUB_ID = "384498"
HEADERS = {
    "accept": "application/json",
    "accept-language": "en-US,en;q=0.9",
    "sec-ch-ua": '"Google Chrome";v="141", "Not?A_Brand";v="8", "Chromium";v="141"',
    "sec-fetch-site": "same-origin",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
}

def get(endpoint, **params):
    params["platform"] = PLATFORM
    url = f"{BASE}/{endpoint}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                return json.load(response)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))

def num(value):
    try: return int(float(value or 0))
    except (TypeError, ValueError): return 0

def normalize_match(match, match_type):
    clubs = match.get("clubs") or {}
    own = clubs.get(CLUB_ID) or clubs.get(str(int(CLUB_ID))) 
    if not own:
        return None
    opponent = next((v for k, v in clubs.items() if str(k) != CLUB_ID), {})
    players_by_id = (match.get("players") or {}).get(CLUB_ID, {})
    player_rows = []
    mvp = ""
    for p in players_by_id.values():
        name = p.get("playername") or ""
        if not name: continue
        goals, assists = num(p.get("goals")), num(p.get("assists"))
        if num(p.get("mom")) > 0: mvp = name
        player_rows.append({
            "n": name, "goles": goals, "asist": assists,
            "nota": float(p.get("rating") or 0),
        })
    player_rows.sort(key=lambda p: (p["goles"] + p["asist"], p["goles"]), reverse=True)
    mid = str(match.get("matchId") or "")
    if not mid: return None
    return {
        "id": mid, "timestamp": num(match.get("timestamp")),
        "type": match_type,
        "rival": opponent.get("details", {}).get("name") or opponent.get("name") or "Rival",
        "gf": num(own.get("goals")), "gc": num(own.get("goalsAgainst")),
        "mvp": mvp, "pl": player_rows,
    }

def main():
    old = {}
    if OUT.exists():
        try: old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception: old = {}
    # Si un endpoint falla, no se escribe nada y el historial anterior queda intacto.
    info = get("clubs/info", clubIds=CLUB_ID)
    overall = get("clubs/overallStats", clubIds=CLUB_ID)
    current = get("members/stats", clubId=CLUB_ID)
    career = get("members/career/stats", clubId=CLUB_ID)
    if not isinstance(info, dict) or CLUB_ID not in info:
        raise RuntimeError("EA no ha devuelto información del club 384498.")
    if not isinstance(overall, list) or not overall:
        raise RuntimeError("EA no ha devuelto las estadísticas generales del club.")
    if not isinstance(current, dict) or not isinstance(career, dict):
        raise RuntimeError("EA no ha devuelto las estadísticas de la plantilla.")

    incoming = []
    for kind in ("leagueMatch", "friendlyMatch", "playoffMatch"):
        rows = get("clubs/matches", clubIds=CLUB_ID, matchType=kind, maxResultCount=10)
        if isinstance(rows, list):
            for row in rows:
                normalized = normalize_match(row, kind)
                if normalized: incoming.append(normalized)

    # La web ya incluía estos diez partidos importados manualmente. En la primera
    # sincronización evitamos volver a añadirlos si EA aún los devuelve.
    if not old.get("updatedAt"):
        imported = {
            ("thesir world", 1, 2), ("les 3 c", 4, 2), ("mameluc0sfc", 2, 2),
            ("les pst5", 3, 0), ("fc troubadours", 6, 3), ("urbanfivefc", 4, 0),
            ("elite talents", 3, 0), ("turksport48", 0, 4), ("fc perrine", 1, 5),
            ("les avengerss", 6, 2),
        }
        incoming = [m for m in incoming if (m["rival"].strip().lower(), m["gf"], m["gc"]) not in imported]

    history = {str(m.get("id")): m for m in old.get("matches", []) if m.get("id")}
    for match in incoming:
        history[match["id"]] = match
    matches = sorted(history.values(), key=lambda m: (num(m.get("timestamp")), str(m.get("id"))), reverse=True)

    payload = {
        "updatedAt": int(time.time()),
        "club": info[CLUB_ID],
        "clubStats": overall[0],
        "currentMembers": current,
        "careerMembers": career,
        "matches": matches,
        "sync": {"received": len(incoming), "stored": len(matches)},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(OUT)
    print(f"Sincronizado: {len(incoming)} partidos recibidos; {len(matches)} en el historial.")

if __name__ == "__main__":
    main()
