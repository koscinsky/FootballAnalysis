import json
import os
import re
from collections import Counter, defaultdict
from flask import Flask, abort, render_template_string, request, url_for

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(BASE_DIR, "baza.json")
DEFAULT_MATCH_MINUTES = 90

LIST_TEMPLATE = """
<!doctype html>
<html lang="pl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Ranking zawodników</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            margin: 24px;
            background: #f6f7f9;
            color: #222;
        }

        h1, h2, h3 {
            margin-bottom: 8px;
        }

        .card {
            background: white;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 16px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.08);
        }

        .filters {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            align-items: end;
            margin-bottom: 20px;
        }

        .filter-group {
            display: flex;
            flex-direction: column;
            gap: 6px;
        }

        .filter-group label {
            font-size: 13px;
            color: #555;
        }

        .filter-group input,
        .filter-group select,
        .filter-group button {
            padding: 10px 12px;
            border-radius: 8px;
            border: 1px solid #d0d7de;
            font-size: 14px;
            background: white;
        }

        .filter-group button {
            cursor: pointer;
            font-weight: bold;
        }

        .player-link {
            display: block;
            color: inherit;
            text-decoration: none;
        }

        .player-link:hover {
            text-decoration: none;
        }

        .player-row {
            display: grid;
            grid-template-columns: minmax(220px, 2fr) repeat(4, minmax(90px, 1fr));
            gap: 16px;
            align-items: center;
        }

        .player-name {
            font-weight: bold;
            font-size: 18px;
        }

        .stat-box {
            text-align: center;
        }

        .stat-label {
            font-size: 12px;
            color: #666;
            margin-bottom: 4px;
        }

        .stat-value {
            font-size: 20px;
            font-weight: bold;
        }

        .meta {
            color: #666;
            font-size: 14px;
            margin-top: 10px;
        }

        .empty {
            color: #888;
            font-style: italic;
        }

        .positive { color: #2b8a3e; }
        .negative { color: #c92a2a; }

        @media (max-width: 900px) {
            .player-row {
                grid-template-columns: 1fr 1fr;
            }
        }
    </style>
</head>
<body>
    <h1>Ranking zawodników</h1>
    <p>Liczenie: +1 gdy drużyna zawodnika strzeli gola podczas jego pobytu na boisku, -1 gdy straci. Wynik końcowy = punkty / rozegrane minuty.</p>

    <form method="get" class="filters">
        <div class="filter-group">
            <label for="min_minutes">Minimum minut</label>
            <input id="min_minutes" name="min_minutes" type="number" min="0" value="{{ min_minutes }}">
        </div>
        <div class="filter-group">
            <label for="sort_by">Sortowanie</label>
            <select id="sort_by" name="sort_by">
                <option value="points_per_minute" {% if sort_by == 'points_per_minute' %}selected{% endif %}>Pkt / min</option>
                <option value="points" {% if sort_by == 'points' %}selected{% endif %}>Punkty</option>
                <option value="minutes" {% if sort_by == 'minutes' %}selected{% endif %}>Minuty rozegrane</option>
                <option value="matches" {% if sort_by == 'matches' %}selected{% endif %}>Mecze</option>
                <option value="goal_balance" {% if sort_by == 'goal_balance' %}selected{% endif %}>Bilans goli</option>
            </select>
        </div>
        <div class="filter-group">
            <button type="submit">Zastosuj</button>
        </div>
    </form>

    {% if players %}
        {% for player in players %}
            <div class="card">
                <a class="player-link" href="{{ url_for('player_detail', player_name=player.name) }}">
                    <div class="player-row">
                        <div>
                            <div class="player-name">{{ player.name }}</div>
                            <div class="meta">{{ player.team_name }}</div>
                        </div>
                        <div class="stat-box">
                            <div class="stat-label">Goal Impact</div>
                            <div class="stat-value {% if player.points_per_minute > 0 %}positive{% elif player.points_per_minute < 0 %}negative{% endif %}">{{ '%.4f'|format(player.points_per_minute) }}</div>
                        </div>
                        <div class="stat-box">
                            <div class="stat-label">Bilans goli</div>
                            <div class="stat-value {% if player.goals_for - player.goals_against > 0 %}positive{% elif player.goals_for - player.goals_against < 0 %}negative{% endif %}">{{ player.goals_for }}:{{ player.goals_against }}</div>
                        </div>
                        <div class="stat-box">
                            <div class="stat-label">Minuty</div>
                            <div class="stat-value">{{ player.minutes }}</div>
                        </div>
                        <div class="stat-box">
                            <div class="stat-label">Mecze</div>
                            <div class="stat-value">{{ player.matches }}</div>
                        </div>
                    </div>
                </a>
            </div>
        {% endfor %}
    {% else %}
        <div class="card empty">Nie znaleziono zawodników w pliku baza.json</div>
    {% endif %}
</body>
</html>
"""

PLAYER_TEMPLATE = """
<!doctype html>
<html lang="pl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Podgląd zawodnika</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            margin: 24px;
            background: #f6f7f9;
            color: #222;
        }

        .back-link {
            display: inline-block;
            margin-bottom: 16px;
            color: #0b57d0;
            text-decoration: none;
        }

        .back-link:hover {
            text-decoration: underline;
        }

        .card {
            background: white;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.08);
        }

        .summary-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(120px, 1fr));
            gap: 16px;
            margin-top: 16px;
        }

        .stat-box {
            background: #f8f9fa;
            border-radius: 10px;
            padding: 12px;
        }

        .stat-label {
            font-size: 12px;
            color: #666;
            margin-bottom: 4px;
        }

        .stat-value {
            font-size: 22px;
            font-weight: bold;
        }

        .positive { color: #2b8a3e; }
        .negative { color: #c92a2a; }

        ul {
            padding-left: 20px;
            margin-top: 8px;
        }

        li {
            margin-bottom: 10px;
        }

        .meta {
            color: #666;
            font-size: 14px;
        }

        .empty {
            color: #888;
            font-style: italic;
        }

        a {
            color: #0b57d0;
            text-decoration: none;
        }

        a:hover {
            text-decoration: underline;
        }

        @media (max-width: 900px) {
            .summary-grid {
                grid-template-columns: 1fr 1fr;
            }
        }
    </style>
</head>
<body>
    <a class="back-link" href="{{ url_for('index') }}">← wróć do rankingu zawodników</a>

    <div class="card">
        <h1>{{ player.name }}</h1>
        <div class="meta">{{ player.team_name }} | Mecze: {{ player.matches }}</div>

        <div class="summary-grid">
            <div class="stat-box">
                <div class="stat-label">Goal Impact</div>
                <div class="stat-value {% if player.points_per_minute > 0 %}positive{% elif player.points_per_minute < 0 %}negative{% endif %}">{{ '%.4f'|format(player.points_per_minute) }}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Bilans goli</div>
                <div class="stat-value {% if player.goals_for - player.goals_against > 0 %}positive{% elif player.goals_for - player.goals_against < 0 %}negative{% endif %}">{{ player.goals_for }}:{{ player.goals_against }}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Minuty</div>
                <div class="stat-value">{{ player.minutes }}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Mecze</div>
                <div class="stat-value">{{ player.matches }}</div>
            </div>
        </div>
    </div>

    <div class="card">
        <h2>Mecze zawodnika</h2>
        {% if player.matches_breakdown %}
            <ul>
                {% for item in player.matches_breakdown %}
                    <li>
                        <strong>
                            <a href="{{ url_for('match_detail', match_id=item.match_id) }}">{{ item.home_team }} {{ item.score }} {{ item.away_team }}</a>
                        </strong>
                        <br>
                        <span class="meta">
                            Drużyna: {{ item.team_name }} | minuty: {{ item.minutes }} | punkty: {{ '%+d' % item.points }} | gole podczas gry: {{ item.goals_for }}:{{ item.goals_against }}
                        </span>
                    </li>
                {% endfor %}
            </ul>
        {% else %}
            <div class="empty">Brak rozpiski meczów dla tego zawodnika.</div>
        {% endif %}
    </div>
</body>
</html>
"""

MATCH_TEMPLATE = """
<!doctype html>
<html lang="pl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Podgląd meczu</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            margin: 24px;
            background: #f6f7f9;
            color: #222;
        }

        .back-link {
            display: inline-block;
            margin-bottom: 16px;
            color: #0b57d0;
            text-decoration: none;
        }

        .back-link:hover {
            text-decoration: underline;
        }

        .card {
            background: white;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.08);
        }

        .teams {
            display: grid;
            grid-template-columns: 1fr auto 1fr;
            align-items: center;
            gap: 16px;
            font-size: 22px;
            font-weight: bold;
            margin-bottom: 8px;
        }

        .team-left { text-align: right; }
        .team-right { text-align: left; }
        .score { font-size: 34px; line-height: 1; white-space: nowrap; }

        .meta {
            color: #666;
            font-size: 14px;
            margin-bottom: 12px;
        }

        ul {
            padding-left: 20px;
            margin-top: 8px;
        }

        li {
            margin-bottom: 8px;
        }

        .empty {
            color: #888;
            font-style: italic;
        }

        a {
            color: #0b57d0;
            text-decoration: none;
        }

        a:hover {
            text-decoration: underline;
        }
    </style>
</head>
<body>
    <a class="back-link" href="{{ url_for('index') }}">← wróć do rankingu zawodników</a>

    <div class="card">
        <div class="teams">
            <div class="team-left">{{ match.home_team or 'Nieznana drużyna' }}</div>
            <div class="score">{{ match.score or '?' }}</div>
            <div class="team-right">{{ match.away_team or 'Nieznana drużyna' }}</div>
        </div>

        <div class="meta">
            match_id: {{ match.match_id }}
            {% if match.url %}
                | <a href="{{ match.url }}" target="_blank">otwórz źródło</a>
            {% endif %}
        </div>

        <h3>Gole</h3>
        {% if match.events and match.events.goals %}
            <ul>
                {% for goal in match.events.goals %}
                    <li>
                        {{ goal.minute }}' — {{ goal.scorer }}
                        {% if goal.note %} ({{ goal.note }}){% endif %}
                        {% if goal.score_after_goal %} — stan: {{ goal.score_after_goal }}{% endif %}
                    </li>
                {% endfor %}
            </ul>
        {% else %}
            <div class="empty">Brak wykrytych goli.</div>
        {% endif %}
    </div>
</body>
</html>
"""


def load_matches():
    if not os.path.exists(JSON_PATH):
        return []

    with open(JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        matches = data
    elif isinstance(data, dict):
        matches = [data]
    else:
        matches = []

    return sorted(matches, key=lambda match: match.get("match_id", 0), reverse=True)


def get_match_by_id(match_id: int):
    matches = load_matches()
    for match in matches:
        if match.get("match_id") == match_id:
            return match
    return None


def normalize_name(value):
    if value is None:
        return ""
    return " ".join(str(value).split()).strip()


def parse_minute(value):
    if value is None:
        return None

    text = str(value).strip()
    if not text:
        return None

    parts = [int(x) for x in re.findall(r"\d+", text)]
    if not parts:
        return None

    if len(parts) >= 2 and "+" in text:
        return parts[0] + parts[1]

    return parts[0]


def get_match_length(match):
    max_minute = DEFAULT_MATCH_MINUTES
    for goal in (match.get("events") or {}).get("goals", []) or []:
        minute = parse_minute(goal.get("minute"))
        if minute is not None:
            max_minute = max(max_minute, minute)
    return max_minute


def get_lineup_members(match, side):
    names = set()
    rows = ((match.get("lineups") or {}).get(side) or [])
    for row in rows:
        starter = row.get("starter") or {}
        sub_in = row.get("sub_in") or {}

        starter_name = normalize_name(starter.get("name"))
        sub_in_name = normalize_name(sub_in.get("name"))

        if starter_name:
            names.add(starter_name)
        if sub_in_name:
            names.add(sub_in_name)
    return names


def build_player_entries(match, side):
    rows = ((match.get("lineups") or {}).get(side) or [])
    match_length = get_match_length(match)
    entries = []

    for row in rows:
        starter = row.get("starter") or {}
        sub_in = row.get("sub_in") or {}
        sub_out = row.get("sub_out") or {}
        sub_minute = parse_minute(row.get("sub_minute"))

        starter_name = normalize_name(starter.get("name"))
        sub_in_name = normalize_name(sub_in.get("name"))

        if starter_name:
            end_minute = sub_minute if sub_minute is not None else match_length
            minutes = max(0, end_minute)
            entries.append({
                "name": starter_name,
                "team_side": side,
                "team_name": match.get("home_team") if side == "home" else match.get("away_team"),
                "start": 0,
                "end": end_minute,
                "minutes": minutes,
                "entered_this_minute": False,
                "left_this_minute": sub_minute is not None,
                "finished_match": sub_minute is None,
})

        if sub_in_name:
            start_minute = sub_minute if sub_minute is not None else 0
            minutes = max(0, match_length - start_minute)
            entries.append({
                "name": sub_in_name,
                "team_side": side,
                "team_name": match.get("home_team") if side == "home" else match.get("away_team"),
                "start": start_minute,
                "end": match_length,
                "minutes": minutes,
                "entered_this_minute": True,
                "left_this_minute": False,
                "finished_match": True,
})

    return entries


def infer_goal_side(goal, home_names, away_names, current_home, current_away):
    scorer = normalize_name(goal.get("scorer"))
    note = normalize_name(goal.get("note")).lower()
    score_after_goal = normalize_name(goal.get("score_after_goal"))

    if scorer in home_names:
        return "away" if "samob" in note else "home"
    if scorer in away_names:
        return "home" if "samob" in note else "away"

    if score_after_goal and ":" in score_after_goal:
        try:
            new_home_str, new_away_str = score_after_goal.split(":", 1)
            new_home = int(re.findall(r"\d+", new_home_str)[0])
            new_away = int(re.findall(r"\d+", new_away_str)[0])
            if new_home > current_home:
                return "home"
            if new_away > current_away:
                return "away"
        except (IndexError, ValueError):
            pass

    return None


def build_goal_timeline(match):
    home_names = get_lineup_members(match, "home")
    away_names = get_lineup_members(match, "away")
    timeline = []
    current_home = 0
    current_away = 0

    for goal in ((match.get("events") or {}).get("goals") or []):
        minute = parse_minute(goal.get("minute"))
        if minute is None:
            continue

        side = infer_goal_side(goal, home_names, away_names, current_home, current_away)
        score_after_goal = normalize_name(goal.get("score_after_goal"))

        if side == "home":
            current_home += 1
        elif side == "away":
            current_away += 1
        elif score_after_goal and ":" in score_after_goal:
            try:
                new_home_str, new_away_str = score_after_goal.split(":", 1)
                current_home = int(re.findall(r"\d+", new_home_str)[0])
                current_away = int(re.findall(r"\d+", new_away_str)[0])
            except (IndexError, ValueError):
                pass

        timeline.append({
            "minute": minute,
            "side": side,
            "scorer": normalize_name(goal.get("scorer")),
            "score_after_goal": score_after_goal,
        })

    return timeline


def is_player_on_pitch(player_entry, minute):
    start = player_entry["start"]
    end = player_entry["end"]
    entered_this_minute = player_entry.get("entered_this_minute", False)
    left_this_minute = player_entry.get("left_this_minute", False)
    finished_match = player_entry.get("finished_match", False)

    if minute < start:
        return False

    if entered_this_minute and minute == start:
        return False

    if minute < end:
        return True

    if minute == end and (left_this_minute or finished_match):
        return True

    return False


def build_player_stats(matches):
    players = defaultdict(lambda: {
        "name": "",
        "team_name": "Nieznana drużyna",
        "points": 0,
        "minutes": 0,
        "matches": 0,
        "goals_for": 0,
        "goals_against": 0,
        "matches_breakdown": [],
        "team_counter": Counter(),
    })

    for match in matches:
        player_entries = build_player_entries(match, "home") + build_player_entries(match, "away")
        if not player_entries:
            continue

        timeline = build_goal_timeline(match)
        seen_in_match = set()

        for entry in player_entries:
            points = 0
            goals_for = 0
            goals_against = 0

            for goal in timeline:
                if goal["side"] not in {"home", "away"}:
                    continue
                if not is_player_on_pitch(entry, goal["minute"]):
                    continue

                if goal["side"] == entry["team_side"]:
                    points += 1
                    goals_for += 1
                else:
                    points -= 1
                    goals_against += 1

            name = entry["name"]
            if not name:
                continue

            player = players[name]
            player["name"] = name
            if entry["team_name"]:
                player["team_counter"][entry["team_name"]] += 1
            player["points"] += points
            player["minutes"] += entry["minutes"]
            player["goals_for"] += goals_for
            player["goals_against"] += goals_against

            if name not in seen_in_match:
                player["matches"] += 1
                seen_in_match.add(name)

            player["matches_breakdown"].append({
                "match_id": match.get("match_id"),
                "home_team": match.get("home_team") or "Nieznana drużyna",
                "away_team": match.get("away_team") or "Nieznana drużyna",
                "score": match.get("score") or "?",
                "team_name": entry["team_name"] or "Nieznana drużyna",
                "minutes": entry["minutes"],
                "points": points,
                "goals_for": goals_for,
                "goals_against": goals_against,
            })

    result = []
    for player in players.values():
        minutes = player["minutes"]
        player["points_per_minute"] = (player["points"] / minutes) if minutes else 0.0
        if player["team_counter"]:
            player["team_name"] = player["team_counter"].most_common(1)[0][0]
        else:
            player["team_name"] = "Nieznana drużyna"
        player.pop("team_counter", None)
        player["matches_breakdown"].sort(key=lambda item: item["match_id"], reverse=True)
        result.append(player)

    result.sort(
        key=lambda item: (item["points_per_minute"], item["points"], item["minutes"]),
        reverse=True,
    )
    return result


def apply_player_filters_and_sort(players, min_minutes=0, sort_by="points_per_minute"):
    filtered = [player for player in players if player["minutes"] >= min_minutes]

    sort_map = {
        "points_per_minute": lambda item: (item["points_per_minute"], item["points"], item["minutes"]),
        "points": lambda item: (item["points"], item["points_per_minute"], item["minutes"]),
        "minutes": lambda item: (item["minutes"], item["points"], item["points_per_minute"]),
        "matches": lambda item: (item["matches"], item["points"], item["points_per_minute"]),
        "goal_balance": lambda item: ((item["goals_for"] - item["goals_against"]), item["points"], item["points_per_minute"]),
    }

    sort_key = sort_map.get(sort_by, sort_map["points_per_minute"])
    filtered.sort(key=sort_key, reverse=True)
    return filtered


def get_player_by_name(player_name: str):
    players = build_player_stats(load_matches())
    for player in players:
        if player["name"] == player_name:
            return player
    return None


@app.route("/")
def index():
    players = build_player_stats(load_matches())

    try:
        min_minutes = max(0, int(request.args.get("min_minutes", 0)))
    except ValueError:
        min_minutes = 0

    sort_by = request.args.get("sort_by", "points_per_minute")
    players = apply_player_filters_and_sort(players, min_minutes=min_minutes, sort_by=sort_by)

    return render_template_string(
        LIST_TEMPLATE,
        players=players,
        min_minutes=min_minutes,
        sort_by=sort_by,
    )


@app.route("/player/<path:player_name>")
def player_detail(player_name: str):
    player = get_player_by_name(player_name)
    if not player:
        abort(404)
    return render_template_string(PLAYER_TEMPLATE, player=player)


@app.route("/match/<int:match_id>")
def match_detail(match_id: int):
    match = get_match_by_id(match_id)
    if not match:
        abort(404)
    return render_template_string(MATCH_TEMPLATE, match=match)


if __name__ == "__main__":
    app.run(debug=True, port=5001)