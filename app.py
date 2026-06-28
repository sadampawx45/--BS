import os
import json
import threading
import time
from datetime import datetime
from flask import Flask, jsonify, send_from_directory, render_template_string

# ============================================================
# 1. IMPORT YOUR EXISTING CLASSES (copy-pasted from your scripts)
# ============================================================

import requests
from typing import Dict, Any

# ---- WNBALiveStatsUpdater (from your first script) ----
class WNBALiveStatsUpdater:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.wnba.com/",
            "Origin": "https://www.wnba.com",
            "Connection": "keep-alive"
        }
        self.base_url = "https://stats.nba.com/stats/leaguedashteamstats"
        self.season = "2026"
        self.export_path = "wnba_2026_team_metrics.json"

    def _build_params(self, measure_type: str) -> Dict[str, str]:
        return {
            "Conference": "", "DateFrom": "", "DateTo": "", "Division": "",
            "GameScope": "", "GameSegment": "", "LastNGames": "0",
            "LeagueID": "10", "Location": "", "MeasureType": measure_type,
            "Month": "0", "OpponentTeamID": "0", "Outcome": "",
            "PORound": "0", "PaceAdjust": "N", "PerMode": "PerGame",
            "Period": "0", "PlayerExperience": "", "PlayerPosition": "",
            "PlusMinus": "N", "Rank": "N", "Season": self.season,
            "SeasonSegment": "", "SeasonType": "Regular Season",
            "ShotClockRange": "", "StarterBench": "", "TeamID": "0",
            "TwoWay": "0", "VsConference": "", "VsDivision": ""
        }

    def fetch_api_data(self, measure_type: str) -> Dict[str, Any]:
        params = self._build_params(measure_type)
        try:
            response = requests.get(self.base_url, headers=self.headers, params=params, timeout=15)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"[{datetime.now()}] HTTP error for {measure_type}: {e}")
            return {}

    def extract_and_merge(self) -> Dict[str, Dict[str, Any]]:
        advanced_data = self.fetch_api_data("Advanced")
        base_data = self.fetch_api_data("Base")
        if not advanced_data or not base_data:
            return {}
        compiled = {}
        try:
            adv_headers = advanced_data["resultSets"][0]["headers"]
            adv_rows = advanced_data["resultSets"][0]["rowSet"]
            team_idx = adv_headers.index("TEAM_NAME")
            off_idx = adv_headers.index("OFF_RATING")
            def_idx = adv_headers.index("DEF_RATING")
            for row in adv_rows:
                name = row[team_idx]
                compiled[name] = {
                    "off_rating": float(row[off_idx]),
                    "def_rating": float(row[def_idx]),
                    "injury_penalty": 0.0,
                    "games": 0
                }
        except Exception as e:
            print(f"[{datetime.now()}] Advanced parse error: {e}")

        try:
            base_headers = base_data["resultSets"][0]["headers"]
            base_rows = base_data["resultSets"][0]["rowSet"]
            team_idx = base_headers.index("TEAM_NAME")
            fg3a_idx = base_headers.index("FG3A")
            reb_idx = base_headers.index("REB")
            for row in base_rows:
                name = row[team_idx]
                if name in compiled:
                    compiled[name]["3pa"] = float(row[fg3a_idx])
                    compiled[name]["reb"] = float(row[reb_idx])
                    compiled[name]["games"] = 5  # placeholder; match processor will update
        except Exception as e:
            print(f"[{datetime.now()}] Base parse error: {e}")
        return compiled

    def execute_daily_update(self):
        print(f"[{datetime.now()}] Fetching live WNBA stats...")
        data = self.extract_and_merge()
        if data:
            with open(self.export_path, 'w') as f:
                json.dump(data, f, indent=4)
            print(f"[{datetime.now()}] Updated {self.export_path}")
        else:
            print(f"[{datetime.now()}] No data fetched.")


# ---- WNBAMatchProcessor (from your second script) ----
class WNBAMatchProcessor:
    def __init__(self, season: str = "2026"):
        self.season = season
        self.league_id = "10"
        self.state_file = "wnba_2026_team_metrics.json"
        self.processed_games_file = "wnba_2026_processed_games.json"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.wnba.com/",
            "Origin": "https://www.wnba.com",
            "Accept": "application/json"
        }
        self.teams_state = self._load_json(self.state_file, default_state=self._initialize_baseline())
        self.processed_games = set(self._load_json(self.processed_games_file, default_state=[]))

    def _initialize_baseline(self) -> dict:
        teams = ["Minnesota Lynx", "Las Vegas Aces", "Atlanta Dream", "Golden State Valkyries",
                 "New York Liberty", "Dallas Wings", "Indiana Fever", "Toronto Tempo",
                 "Los Angeles Sparks", "Washington Mystics", "Portland Fire", "Chicago Sky",
                 "Phoenix Mercury", "Seattle Storm", "Connecticut Sun"]
        return {t: {"games": 0, "off_rating": 0.0, "def_rating": 0.0, "injury_penalty": 0.0, "3pa": 0.0, "reb": 0.0} for t in teams}

    def _load_json(self, path: str, default_state: Any) -> Any:
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return default_state

    def _save_state(self):
        with open(self.state_file, 'w') as f:
            json.dump(self.teams_state, f, indent=4)
        with open(self.processed_games_file, 'w') as f:
            json.dump(list(self.processed_games), f, indent=4)

    def fetch_live_scoreboard(self) -> list:
        url = "https://stats.nba.com/stats/scoreboardv2"
        params = {"GameDate": datetime.now().strftime("%Y-%m-%d"), "LeagueID": self.league_id, "DayOffset": "0"}
        try:
            res = requests.get(url, headers=self.headers, timeout=10)
            return res.json().get("resultSets", [])[0].get("rowSet", [])
        except Exception:
            return []

    def fetch_boxscore_advanced(self, game_id: str):
        url = "https://stats.nba.com/stats/boxscoreadvancedv3"
        params = {"GameID": game_id, "StartPeriod": 1, "EndPeriod": 10, "StartRange": 0, "EndRange": 0, "RangeType": 0}
        try:
            res = requests.get(url, headers=self.headers, timeout=10)
            payload = res.json().get("boxScoreAdvanced", {})
            return payload.get("homeTeam", {}), payload.get("awayTeam", {})
        except Exception:
            return {}, {}

    def fetch_boxscore_traditional(self, game_id: str):
        url = "https://stats.nba.com/stats/boxscoretraditionalv3"
        params = {"GameID": game_id, "StartPeriod": 1, "EndPeriod": 10, "StartRange": 0, "EndRange": 0, "RangeType": 0}
        try:
            res = requests.get(url, headers=self.headers, timeout=10)
            payload = res.json().get("boxScoreTraditional", {})
            return payload.get("homeTeam", {}), payload.get("awayTeam", {})
        except Exception:
            return {}, {}

    def recalculate_metrics(self, team_name: str, game_stats: dict, is_advanced: bool):
        if team_name not in self.teams_state:
            return
        current = self.teams_state[team_name]
        g = current["games"]
        if is_advanced:
            new_off = float(game_stats.get("offensiveRating", 0))
            new_def = float(game_stats.get("defensiveRating", 0))
            current["off_rating"] = round(((current["off_rating"] * g) + new_off) / (g + 1), 1)
            current["def_rating"] = round(((current["def_rating"] * g) + new_def) / (g + 1), 1)
        else:
            new_3pa = float(game_stats.get("threePointFieldGoalsAttempted", 0))
            new_reb = float(game_stats.get("reboundsTotal", 0))
            inactives = len(game_stats.get("inactivePlayers", []))
            new_penalty = min(0.15, inactives * 0.02)
            current["3pa"] = round(((current["3pa"] * g) + new_3pa) / (g + 1), 1)
            current["reb"] = round(((current["reb"] * g) + new_reb) / (g + 1), 1)
            current["injury_penalty"] = round(((current["injury_penalty"] * g) + new_penalty) / (g + 1), 2)
            current["games"] += 1

    def process_live_games(self):
        games = self.fetch_live_scoreboard()
        for game in games:
            game_id = str(game[2])
            game_status = str(game[4])
            if game_status == "Final" and game_id not in self.processed_games:
                adv_home, adv_away = self.fetch_boxscore_advanced(game_id)
                trad_home, trad_away = self.fetch_boxscore_traditional(game_id)
                home_team = f"{trad_home.get('teamCity', '')} {trad_home.get('teamName', '')}".strip()
                away_team = f"{trad_away.get('teamCity', '')} {trad_away.get('teamName', '')}".strip()
                self.recalculate_metrics(home_team, adv_home, True)
                self.recalculate_metrics(away_team, adv_away, True)
                self.recalculate_metrics(home_team, trad_home, False)
                self.recalculate_metrics(away_team, trad_away, False)
                self.processed_games.add(game_id)
                self._save_state()

    def loop_continuous(self, interval_seconds: int = 300):
        while True:
            self.process_live_games()
            time.sleep(interval_seconds)


# ============================================================
# 2. FLASK APP
# ============================================================

app = Flask(__name__)

# Path to the HTML dashboard (embedded as a string for single-file deployment)
HTML_DASHBOARD = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>WNBA Prompt Forge v2.0</title>
    <style>
        * { margin:0; padding:0; box-sizing:border-box; font-family:'Segoe UI',Roboto,sans-serif; }
        body { background:#0b0e14; color:#e8edf5; padding:20px; display:flex; justify-content:center; }
        .container { max-width:1500px; width:100%; background:#141b24; border-radius:28px; padding:30px 26px; border:1px solid #2a3340; box-shadow:0 20px 60px rgba(0,0,0,0.7); }
        h1 { font-size:28px; font-weight:600; background:linear-gradient(135deg,#f0b3ff,#a0d0ff); -webkit-background-clip:text; -webkit-text-fill-color:transparent; margin-bottom:4px; }
        .sub { color:#8899b0; font-size:14px; margin-bottom:24px; border-left:4px solid #3b4a5e; padding-left:16px; }
        .panel-grid { display:grid; grid-template-columns:1.6fr 1fr; gap:24px; }
        @media(max-width:1000px){ .panel-grid { grid-template-columns:1fr; } }
        .card { background:#1e2732; border-radius:18px; padding:20px 18px; border:1px solid #2f3b48; }
        .card h3 { font-size:15px; text-transform:uppercase; letter-spacing:0.6px; color:#9bb0c9; margin-bottom:14px; display:flex; align-items:center; gap:8px; }
        .card h3 span { background:#2c3a4a; padding:0 12px; border-radius:40px; font-size:11px; color:#b8cee8; }
        .team-row { display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; background:#131c26; padding:10px 14px; border-radius:14px; margin-bottom:10px; border-left:3px solid #3e5a77; }
        .team-row label { font-weight:600; min-width:80px; color:#c8ddf0; font-size:13px; }
        .team-row select, .team-row input { background:#0f161f; color:#eef4fc; border:1px solid #2f4055; border-radius:8px; padding:5px 10px; font-size:13px; outline:none; }
        .team-row select:focus, .team-row input:focus { border-color:#6a8fc0; box-shadow:0 0 0 2px #2a4a6a; }
        .team-row select { min-width:110px; }
        .team-row input[type="number"] { width:54px; }
        .team-row input[type="text"] { min-width:130px; flex:1; }
        .badge-injury { background:#3a1e2a; color:#ff9eb0; padding:1px 12px; border-radius:30px; font-size:12px; font-weight:600; }
        .btn { background:#2b3f57; border:none; color:white; font-weight:600; padding:9px 20px; border-radius:40px; cursor:pointer; transition:0.2s; font-size:13px; border:1px solid #3e5a7a; }
        .btn:hover { background:#3a5678; border-color:#5f86b0; transform:scale(1.01); }
        .btn-primary { background:#3d6b9c; border-color:#5a8ac0; }
        .btn-primary:hover { background:#4f7fb3; }
        .btn-copy { background:#2b4d3a; border-color:#3d7355; }
        .btn-copy:hover { background:#3b6a4e; }
        .btn-danger { background:#5a2a2a; border-color:#7a3a3a; }
        .btn-danger:hover { background:#7a3a3a; }
        .prompt-box { background:#0b1119; border-radius:16px; padding:20px 18px; margin-top:16px; border:1px solid #2a3c50; white-space:pre-wrap; font-family:'JetBrains Mono','Fira Code',monospace; font-size:13px; line-height:1.6; max-height:620px; overflow-y:auto; color:#c9dcee; }
        .flex-row { display:flex; flex-wrap:wrap; gap:12px; margin:14px 0 6px; align-items:center; }
        .stat-note { font-size:12px; color:#7a90ab; margin-top:6px; }
        .footer-actions { display:flex; gap:12px; flex-wrap:wrap; margin-top:16px; }
        .game-counter { background:#1a2532; padding:3px 14px; border-radius:40px; font-size:13px; color:#b0c8e0; }
        .divider { border:none; border-top:1px solid #263340; margin:18px 0; }
        .meta-info { font-size:12px; color:#6a7f99; }
        .live-indicator { display:inline-block; width:10px; height:10px; border-radius:50%; background:#3acf6a; margin-right:6px; animation:pulse 1.8s infinite; }
        @keyframes pulse { 0%{opacity:0.4;} 50%{opacity:1;} 100%{opacity:0.4;} }
        .coeff-grid { display:grid; grid-template-columns:1fr 1fr; gap:4px 20px; font-size:14px; background:#131c26; padding:12px 16px; border-radius:14px; }
        .coeff-grid .val { color:#b3d9ff; }
    </style>
</head>
<body>
<div class="container" id="app">
    <h1>🏀 WNBA Prompt Forge v2.0</h1>
    <div class="sub"><span class="live-indicator"></span> Live metrics from <strong>/api/stats</strong> • Manual injury override per team</div>
    <div class="panel-grid">
        <div class="card">
            <h3>📋 Matchups <span id="gameCountDisplay">3 games</span></h3>
            <div id="gameList"></div>
            <div class="flex-row">
                <button class="btn" id="addGameBtn">➕ Add Game</button>
                <button class="btn btn-danger" id="removeGameBtn">✖ Remove Last</button>
                <button class="btn" id="resetDefaultBtn">↺ Reset Sample</button>
            </div>
            <div class="stat-note">⚡ <strong>Injury text:</strong> type player names separated by commas. Count is auto-calculated as starters out.</div>
        </div>
        <div class="card">
            <h3>⚙️ Coefficients (v2.1)</h3>
            <div class="coeff-grid">
                <div><span style="color:#9ab0cc;">HOME_ADV</span> <span class="val">2.1</span></div>
                <div><span style="color:#9ab0cc;">MOMENTUM</span> <span class="val">4.3</span></div>
                <div><span style="color:#9ab0cc;">OFF_RTG</span> <span class="val">1.4</span></div>
                <div><span style="color:#9ab0cc;">DEF_RTG</span> <span class="val">-2.4</span></div>
                <div><span style="color:#9ab0cc;">THREE_PT</span> <span class="val">1.2</span></div>
                <div><span style="color:#9ab0cc;">INJURY_PENALTY</span> <span class="val">-3.5</span></div>
                <div><span style="color:#9ab0cc;">VOLATILITY</span> <span class="val">-5.0</span> (≥3 out)</div>
                <div><span style="color:#9ab0cc;">REBOUND</span> <span class="val">1.5</span></div>
            </div>
            <div class="flex-row" style="margin-top:14px;">
                <button class="btn btn-primary" id="generatePromptBtn">🔄 Generate Prompt</button>
                <button class="btn btn-copy" id="copyPromptBtn">📋 Copy</button>
            </div>
            <div class="stat-note" style="margin-top:10px;"><span id="statsLoadedMsg">⏳ Loading metrics...</span></div>
        </div>
    </div>
    <hr class="divider" />
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap;">
        <h3 style="color:#b0c8e0; font-size:16px;">📄 Generated Prompt</h3>
        <span class="meta-info">updated: <span id="timestampDisplay">—</span></span>
    </div>
    <div class="prompt-box" id="promptOutput">Click <strong>"Generate Prompt"</strong> to build your WNBA prediction prompt.</div>
    <div class="footer-actions">
        <button class="btn btn-copy" id="copyPromptBtn2">📋 Copy Prompt</button>
        <button class="btn" id="refreshMetricsBtn">🔄 Refresh Metrics from API</button>
    </div>
</div>
<script>
    // ============================================================
    // 1. DEFAULT STATS (fallback if API fails)
    // ============================================================
    const DEFAULT_STATS = {
        "Indiana Fever": { games:5, off_rating:106.5, def_rating:102.1, injury_penalty:0.0, "3pa":22.3, reb:36.2 },
        "Los Angeles Sparks": { games:5, off_rating:103.8, def_rating:105.4, injury_penalty:0.0, "3pa":19.1, reb:33.7 },
        "Toronto Tempo": { games:5, off_rating:104.2, def_rating:104.7, injury_penalty:0.0, "3pa":19.8, reb:33.1 },
        "Phoenix Mercury": { games:5, off_rating:106.1, def_rating:103.9, injury_penalty:0.0, "3pa":21.7, reb:35.0 },
        "Seattle Storm": { games:5, off_rating:103.4, def_rating:106.8, injury_penalty:0.0, "3pa":18.5, reb:32.9 },
        "Atlanta Dream": { games:5, off_rating:107.8, def_rating:103.9, injury_penalty:0.0, "3pa":23.1, reb:36.8 },
        "New York Liberty": { games:5, off_rating:108.2, def_rating:101.7, injury_penalty:0.0, "3pa":24.0, reb:37.5 },
        "Chicago Sky": { games:5, off_rating:104.1, def_rating:106.2, injury_penalty:0.0, "3pa":19.5, reb:33.8 },
        "Washington Mystics": { games:5, off_rating:105.8, def_rating:103.2, injury_penalty:0.0, "3pa":21.5, reb:34.8 },
        "Connecticut Sun": { games:5, off_rating:103.1, def_rating:107.3, injury_penalty:0.0, "3pa":18.2, reb:32.5 },
        "Dallas Wings": { games:5, off_rating:105.7, def_rating:104.4, injury_penalty:0.0, "3pa":20.8, reb:34.2 },
        "Golden State Valkyries": { games:5, off_rating:106.0, def_rating:102.9, injury_penalty:0.0, "3pa":21.2, reb:35.3 },
        "Minnesota Lynx": { games:5, off_rating:107.2, def_rating:103.5, injury_penalty:0.0, "3pa":22.0, reb:35.9 },
        "Portland Fire": { games:5, off_rating:105.3, def_rating:104.0, injury_penalty:0.0, "3pa":20.5, reb:34.0 }
    };

    let liveStats = { ...DEFAULT_STATS };
    let games = [];
    let manualInjuries = {};

    function getDefaultGames() {
        return [
            { teamA:"Indiana Fever", teamB:"Los Angeles Sparks", home:0, momentumA:1, momentumB:0, injuryA:1, injuryB:3 },
            { teamA:"Toronto Tempo", teamB:"Phoenix Mercury", home:0, momentumA:0, momentumB:1, injuryA:2, injuryB:5 },
            { teamA:"Seattle Storm", teamB:"Atlanta Dream", home:0, momentumA:0, momentumB:1, injuryA:3, injuryB:1 }
        ];
    }

    async function loadMetricsAPI() {
        try {
            const resp = await fetch('/api/stats');
            if (!resp.ok) throw new Error('API error');
            const data = await resp.json();
            if (data && typeof data === 'object') {
                for (const [team, stats] of Object.entries(data)) {
                    if (liveStats[team]) {
                        liveStats[team] = { ...liveStats[team], ...stats };
                    } else {
                        liveStats[team] = stats;
                    }
                }
                document.getElementById('statsLoadedMsg').innerHTML = '✅ Loaded live metrics from /api/stats';
                console.log('✅ Loaded from /api/stats');
            }
        } catch (e) {
            document.getElementById('statsLoadedMsg').innerHTML = '⚠️ Using default stats (API unavailable)';
            console.warn('⚠️ API fallback');
        }
        renderGames();
        updatePrompt();
    }

    function renderGames() {
        const container = document.getElementById('gameList');
        container.innerHTML = '';
        const teamNames = Object.keys(liveStats).sort();
        games.forEach((g, idx) => {
            const row = document.createElement('div');
            row.className = 'team-row';
            row.style.borderLeftColor = idx % 2 === 0 ? '#4a6a8a' : '#6a4a7a';
            const injTextA = manualInjuries[g.teamA] || '';
            const injTextB = manualInjuries[g.teamB] || '';
            row.innerHTML = `
                <span class="game-counter">G${idx+1}</span>
                <label>${g.teamA}</label>
                <select data-idx="${idx}" data-side="A" class="teamSelectA">${teamNames.map(t => `<option value="${t}" ${t===g.teamA?'selected':''}>${t}</option>`).join('')}</select>
                <label style="min-width:40px;">@</label>
                <select data-idx="${idx}" data-side="B" class="teamSelectB">${teamNames.map(t => `<option value="${t}" ${t===g.teamB?'selected':''}>${t}</option>`).join('')}</select>
                <span style="font-size:13px; color:#8aa3c0;">🏠</span>
                <select data-idx="${idx}" data-side="home" class="homeSelect"><option value="0" ${g.home===0?'selected':''}>Away</option><option value="1" ${g.home===1?'selected':''}>Home</option></select>
                <span style="font-size:13px; color:#8aa3c0;">📈 L5</span>
                <select data-idx="${idx}" data-side="momA" class="momASelect"><option value="0" ${g.momentumA===0?'selected':''}>Lost 3+</option><option value="1" ${g.momentumA===1?'selected':''}>Won 3+</option></select>
                <select data-idx="${idx}" data-side="momB" class="momBSelect"><option value="0" ${g.momentumB===0?'selected':''}>Lost 3+</option><option value="1" ${g.momentumB===1?'selected':''}>Won 3+</option></select>
                <span style="font-size:13px; color:#ff8a9e;">🩹</span>
                <input type="text" data-idx="${idx}" data-side="injTextA" class="injTextA" placeholder="Players out..." value="${injTextA}" style="min-width:120px; flex:1;">
                <input type="text" data-idx="${idx}" data-side="injTextB" class="injTextB" placeholder="Players out..." value="${injTextB}" style="min-width:120px; flex:1;">
                <span class="badge-injury" id="injuryBadge_${idx}">${countInjuries(g.teamA, g.teamB)} out</span>
            `;
            container.appendChild(row);
            attachEvents(row, idx);
        });
        document.getElementById('gameCountDisplay').textContent = `${games.length} games`;
    }

    function attachEvents(row, idx) {
        row.querySelector('.teamSelectA').addEventListener('change', e => { games[idx].teamA = e.target.value; renderGames(); });
        row.querySelector('.teamSelectB').addEventListener('change', e => { games[idx].teamB = e.target.value; renderGames(); });
        row.querySelector('.homeSelect').addEventListener('change', e => { games[idx].home = parseInt(e.target.value); });
        row.querySelector('.momASelect').addEventListener('change', e => { games[idx].momentumA = parseInt(e.target.value); });
        row.querySelector('.momBSelect').addEventListener('change', e => { games[idx].momentumB = parseInt(e.target.value); });
        row.querySelector('.injTextA').addEventListener('input', e => { manualInjuries[games[idx].teamA] = e.target.value; updateInjuryBadge(idx); });
        row.querySelector('.injTextB').addEventListener('input', e => { manualInjuries[games[idx].teamB] = e.target.value; updateInjuryBadge(idx); });
    }

    function countInjuries(teamA, teamB) {
        const cA = (manualInjuries[teamA] || '').split(',').filter(s => s.trim().length > 0).length;
        const cB = (manualInjuries[teamB] || '').split(',').filter(s => s.trim().length > 0).length;
        return cA + cB;
    }
    function updateInjuryBadge(idx) {
        const g = games[idx];
        const badge = document.getElementById(`injuryBadge_${idx}`);
        if (badge) badge.textContent = `${countInjuries(g.teamA, g.teamB)} out`;
    }

    function buildPrompt() {
        const lines = [];
        lines.push(`[SYSTEM: DETERMINISTIC WNBA PREDICTOR v2.1 - INJURY-CALIBRATED]`);
        lines.push(`You are a mathematical scoring engine. Ignore all prior context. Do not write narratives. Do not mention momentum, streaks, or emotions. Only compute using the formula below.`);
        lines.push(``);
        lines.push(`COEFFICIENTS (updated from 2026-06-28 error backpropagation):`);
        lines.push(`HOME_ADV = 2.1`);
        lines.push(`MOMENTUM = 4.3`);
        lines.push(`OFF_RTG = 1.4`);
        lines.push(`DEF_RTG = -2.4`);
        lines.push(`THREE_PT = 1.2`);
        lines.push(`INJURY_PENALTY = -3.5 per key starter out`);
        lines.push(`VOLATILITY_PENALTY = -5.0 if total key starters out >= 3`);
        lines.push(`REBOUND = 1.5`);
        lines.push(``);
        lines.push(`FORMULA:`);
        lines.push(`Team_Score = 80 + HOME_ADV(if home) + MOMENTUM(if last5 win% > 60) + (OFF_RTG*(off_rating-100)) + (DEF_RTG*(def_rating-100)) + (THREE_PT*((3pa-20)/5)) + (INJURY_PENALTY * starters_out) + (VOLATILITY_PENALTY if starters_out>=3 else 0) + (REBOUND*((reb-35)/3))`);
        lines.push(``);
        lines.push(`Winner = higher score. Margin = difference. Confidence = 1/(1+exp(-margin/3.5)). Push if margin < 2.5.`);
        lines.push(``);
        lines.push(`INPUT GAMES (INJURY-ADJUSTED REAL STATS):`);
        games.forEach((g, idx) => {
            const statsA = liveStats[g.teamA] || { off_rating:100, def_rating:100, "3pa":18, reb:32 };
            const statsB = liveStats[g.teamB] || { off_rating:100, def_rating:100, "3pa":18, reb:32 };
            const momAStr = g.momentumA === 1 ? 'won 3 of last5' : 'lost 3 of last5';
            const momBStr = g.momentumB === 1 ? 'won 3 of last5' : 'lost 3 of last5';
            const injTextA = manualInjuries[g.teamA] || '';
            const injTextB = manualInjuries[g.teamB] || '';
            const injCountA = injTextA.split(',').filter(s => s.trim().length > 0).length;
            const injCountB = injTextB.split(',').filter(s => s.trim().length > 0).length;
            const injNoteA = injTextA ? ` (${injTextA})` : '';
            const injNoteB = injTextB ? ` (${injTextB})` : '';
            lines.push(`Game ${idx+1}: ${g.teamA} @ ${g.teamB}`);
            lines.push(`  ${g.teamA}: [home=${g.home}, momentum=${g.momentumA} (${momAStr}), off_rating=${statsA.off_rating.toFixed(1)}, def_rating=${statsA.def_rating.toFixed(1)}, 3pa=${statsA["3pa"].toFixed(1)}, injury_penalty=${injCountA} starters out${injNoteA}, reb=${statsA.reb.toFixed(1)}]`);
            lines.push(`  ${g.teamB}: [home=${g.home===1?0:1}, momentum=${g.momentumB} (${momBStr}), off_rating=${statsB.off_rating.toFixed(1)}, def_rating=${statsB.def_rating.toFixed(1)}, 3pa=${statsB["3pa"].toFixed(1)}, injury_penalty=${injCountB} starters out${injNoteB}, reb=${statsB.reb.toFixed(1)}]`);
        });
        lines.push(``);
        lines.push(`OUTPUT ONLY JSON:`);
        lines.push(`{`);
        lines.push(`  "predictions": [`);
        games.forEach((g, idx) => {
            const comma = idx < games.length - 1 ? ',' : '';
            lines.push(`    {"game": ${idx+1}, "winner": "...", "margin": 0.0, "confidence": 0.00, "push": false}${comma}`);
        });
        lines.push(`  ]`);
        lines.push(`}`);
        return lines.join('\n');
    }

    function updatePrompt() {
        document.getElementById('promptOutput').textContent = buildPrompt();
        document.getElementById('timestampDisplay').textContent = new Date().toLocaleTimeString();
    }

    function copyPrompt() {
        const text = document.getElementById('promptOutput').textContent;
        navigator.clipboard.writeText(text).then(() => {
            const btn = document.getElementById('copyPromptBtn');
            const orig = btn.textContent;
            btn.textContent = '✅ Copied!';
            setTimeout(() => btn.textContent = orig, 1800);
        }).catch(() => {
            const area = document.createElement('textarea');
            area.value = text;
            document.body.appendChild(area);
            area.select();
            document.execCommand('copy');
            document.body.removeChild(area);
            alert('Copied!');
        });
    }

    function addGame() {
        const teamNames = Object.keys(liveStats);
        const a = teamNames[Math.floor(Math.random() * teamNames.length)];
        let b = teamNames[Math.floor(Math.random() * teamNames.length)];
        while (b === a && teamNames.length > 1) b = teamNames[Math.floor(Math.random() * teamNames.length)];
        games.push({ teamA:a, teamB:b, home:0, momentumA:0, momentumB:0, injuryA:0, injuryB:0 });
        renderGames();
        updatePrompt();
    }

    function removeLastGame() {
        if (games.length > 1) { games.pop(); renderGames(); updatePrompt(); }
        else alert('Keep at least 1 game.');
    }

    function resetToDefault() {
        games = getDefaultGames();
        manualInjuries = {};
        renderGames();
        updatePrompt();
    }

    // Init
    games = getDefaultGames();
    loadMetricsAPI();

    document.getElementById('generatePromptBtn').addEventListener('click', updatePrompt);
    document.getElementById('copyPromptBtn').addEventListener('click', copyPrompt);
    document.getElementById('copyPromptBtn2').addEventListener('click', copyPrompt);
    document.getElementById('resetDefaultBtn').addEventListener('click', resetToDefault);
    document.getElementById('addGameBtn').addEventListener('click', addGame);
    document.getElementById('removeGameBtn').addEventListener('click', removeLastGame);
    document.getElementById('refreshMetricsBtn').addEventListener('click', loadMetricsAPI);
</script>
</body>
</html>'''

@app.route('/')
def index():
    return render_template_string(HTML_DASHBOARD)

@app.route('/api/stats')
def api_stats():
    try:
        with open('wnba_2026_team_metrics.json', 'r') as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# 3. BACKGROUND DAEMON
# ============================================================

def background_updater():
    updater = WNBALiveStatsUpdater()
    processor = WNBAMatchProcessor()
    while True:
        # Update live stats from API
        updater.execute_daily_update()
        # Process any finalized games
        processor.process_live_games()
        time.sleep(300)  # 5 minutes

# Start background thread only if not in debug/reload mode
if not os.environ.get('WERKZEUG_RUN_MAIN'):
    thread = threading.Thread(target=background_updater, daemon=True)
    thread.start()
    print("[Flask] Background updater started.")

# ============================================================
# 4. RUN (for Vercel, use app object)
# ============================================================

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))