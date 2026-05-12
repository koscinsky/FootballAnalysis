import json
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup, Tag

BASE_URL = "http://www.90minut.pl/mecz.php?id_mecz={match_id}"
HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_PATH = os.path.join(BASE_DIR, "baza.json")
IDS_OUTPUT_PATH = os.path.join(BASE_DIR, "ids_output.py")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def extract_player_from_link(a_tag: Tag) -> Optional[Dict]:
    if not a_tag:
        return None

    text = normalize_text(a_tag.get_text(" ", strip=True))
    href = a_tag.get("href", "")

    id_match = re.search(r"id=(\d+)", href)
    num_match = re.match(r"^\((\d+)\)\s*(.+)$", text)

    return {
        "player_id": int(id_match.group(1)) if id_match else None,
        "number": int(num_match.group(1)) if num_match else None,
        "name": num_match.group(2).strip() if num_match else text,
    }


def parse_td_player_cell(td: Tag) -> Optional[Dict]:
    if not td:
        return None

    links = td.find_all("a", class_="main")
    if not links:
        return None

    player_links = []
    for link in links:
        player = extract_player_from_link(link)
        if player and player.get("number") is not None and player.get("name"):
            player_links.append(player)

    if not player_links:
        return None

    starter = player_links[0]
    html = str(td)

    has_yellow = "yel.gif" in html
    has_red = "red.gif" in html or "red2.gif" in html

    sub_in = player_links[1] if len(player_links) > 1 else None
    sub_out = starter if sub_in else None

    sub_minute = None
    if "sub.gif" in html and sub_in:
        text = normalize_text(td.get_text(" ", strip=True))
        minute_match = re.search(
            r"\b(\d+)\b\s*\(" + re.escape(str(sub_in["number"])) + r"\)",
            text,
        )
        if minute_match:
            sub_minute = int(minute_match.group(1))

    return {
        "starter": starter,
        "sub_in": sub_in,
        "sub_out": sub_out,
        "sub_minute": sub_minute,
        "yellow_card": has_yellow,
        "red_card": has_red,
    }


def parse_team_names(soup: BeautifulSoup) -> Tuple[Optional[str], Optional[str]]:
    score_nobr = soup.find("nobr")
    if score_nobr:
        score_td = score_nobr.find_parent("td")
        if score_td:
            row = score_td.find_parent("tr")
            if row:
                tds = row.find_all("td", recursive=False)
                if len(tds) >= 3:
                    home_team = normalize_text(tds[0].get_text(" ", strip=True))
                    away_team = normalize_text(tds[2].get_text(" ", strip=True))
                    return home_team or None, away_team or None

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    title = normalize_text(title)

    match = re.search(r"(.+?)\s*-\s*(.+?)(?:,|\|| - 90minut|$)", title)
    if match:
        return match.group(1).strip(), match.group(2).strip()

    return None, None


def parse_match_score(soup: BeautifulSoup) -> Optional[str]:
    score_nobr = soup.find("nobr")
    if not score_nobr:
        return None

    score_text = normalize_text(score_nobr.get_text(" ", strip=True))
    score_match = re.search(r"(\d+)\s*-\s*(\d+)", score_text)
    if not score_match:
        return None

    return f"{score_match.group(1)}-{score_match.group(2)}"


def parse_lineups_from_table(soup: BeautifulSoup) -> Dict:
    home = []
    away = []
    lineup_started = False

    for tr in soup.find_all("tr"):
        if not isinstance(tr, Tag):
            continue

        tds = tr.find_all("td", recursive=False)
        if len(tds) < 3:
            continue

        left_link = tds[0].find("a", class_="main")
        right_link = tds[2].find("a", class_="main")

        left_text = normalize_text(left_link.get_text(" ", strip=True)) if left_link else ""
        right_text = normalize_text(right_link.get_text(" ", strip=True)) if right_link else ""

        left_is_player = bool(re.match(r"^\(\d+\)\s+", left_text))
        right_is_player = bool(re.match(r"^\(\d+\)\s+", right_text))

        if not lineup_started:
            if not (left_is_player or right_is_player):
                continue
            lineup_started = True

        home_data = parse_td_player_cell(tds[0]) if left_is_player or "sub.gif" in str(tds[0]) else None
        away_data = parse_td_player_cell(tds[2]) if right_is_player or "sub.gif" in str(tds[2]) else None

        if not home_data and not away_data:
            if lineup_started:
                break
            continue

        if home_data:
            home.append(home_data)
        if away_data:
            away.append(away_data)

    return {
        "home": home,
        "away": away,
    }


def parse_goals_from_html(soup: BeautifulSoup) -> List[Dict]:
    goals = []

    for tr in soup.find_all("tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < 3:
            continue

        left_html = str(tds[0])
        center_text = normalize_text(tds[1].get_text(" ", strip=True))
        right_html = str(tds[2])

        if "goal.gif" not in left_html and "goal.gif" not in right_html:
            continue

        score_match = re.search(r"^(\d+)\s*-\s*(\d+)$", center_text)
        if not score_match:
            continue

        score_after_goal = f"{score_match.group(1)}-{score_match.group(2)}"

        if "goal.gif" in left_html:
            raw_text = normalize_text(tds[0].get_text(" ", strip=True))
            team_side = "home"
        else:
            raw_text = normalize_text(tds[2].get_text(" ", strip=True))
            team_side = "away"

        scorer_match = re.match(r"^(.*?)\s+(\d+(?:\+\d+)?)(?:\s*\(([^)]+)\))?$", raw_text)
        if not scorer_match:
            continue

        scorer = normalize_text(scorer_match.group(1))
        minute = scorer_match.group(2)
        note = scorer_match.group(3)

        goals.append(
            {
                "minute": minute,
                "scorer": scorer,
                "team_side": team_side,
                "score_after_goal": score_after_goal,
                "note": note,
            }
        )

    return goals


def parse_cards_from_lineups(lineups: Dict) -> Tuple[List[Dict], List[Dict]]:
    yellow_cards = []
    red_cards = []

    for side in ("home", "away"):
        for row in lineups[side]:
            starter = row.get("starter")
            if not starter:
                continue

            if row.get("yellow_card"):
                yellow_cards.append(
                    {
                        "team_side": side,
                        "player": starter["name"],
                        "number": starter["number"],
                    }
                )

            if row.get("red_card"):
                red_cards.append(
                    {
                        "team_side": side,
                        "player": starter["name"],
                        "number": starter["number"],
                    }
                )

    return yellow_cards, red_cards


def load_database() -> List[Dict]:
    if not os.path.exists(JSON_PATH):
        return []

    try:
        with open(JSON_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, list):
            return data

        if isinstance(data, dict):
            return [data]

        return []
    except Exception:
        return []


def save_database(matches: List[Dict]) -> None:
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(matches, f, ensure_ascii=False, indent=2)


def upsert_match(database: List[Dict], new_match: Dict) -> List[Dict]:
    new_match_id = new_match.get("match_id")

    for i, match in enumerate(database):
        if match.get("match_id") == new_match_id:
            database[i] = new_match
            return database

    database.append(new_match)
    return database


def parse_match_ids_from_input(user_input: str) -> List[int]:
    parts = re.split(r"[,\s]+", user_input.strip())
    match_ids = []
    seen = set()

    for part in parts:
        if not part:
            continue
        if part.isdigit():
            value = int(part)
            if value not in seen:
                seen.add(value)
                match_ids.append(value)

    return match_ids


def parse_match_ids_from_file(file_path: str) -> List[int]:
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()

    return parse_match_ids_from_text(text)


def parse_match_ids_from_text(text: str) -> List[int]:
    explicit_ids = re.findall(r'href=["\"]/mecz\.php\?id_mecz=(\d+)["\"]', text)
    if not explicit_ids:
        explicit_ids = re.findall(r'id_mecz=(\d+)', text)

    if explicit_ids:
        ids = explicit_ids
    else:
        ids = re.findall(r"(?<!\d)(\d{6,})(?!\d)", text)

    match_ids = []
    seen = set()
    for item in ids:
        value = int(item)
        if value not in seen:
            seen.add(value)
            match_ids.append(value)

    return match_ids


def parse_match_ids_from_url(page_url: str) -> List[int]:
    response = requests.get(page_url, headers=HEADERS, timeout=20, allow_redirects=True)
    response.raise_for_status()
    response.encoding = response.apparent_encoding
    return parse_match_ids_from_text(response.text)


def get_match_ids() -> List[int]:
    cli_args = sys.argv[1:]
    if cli_args:
        if len(cli_args) >= 2 and cli_args[0] in {"--file", "-f"}:
            return parse_match_ids_from_file(cli_args[1])

        if len(cli_args) >= 2 and cli_args[0] in {"--url", "-u"}:
            return parse_match_ids_from_url(cli_args[1])

        if len(cli_args) == 1 and os.path.isfile(cli_args[0]):
            return parse_match_ids_from_file(cli_args[0])

        if len(cli_args) == 1 and cli_args[0].startswith(("http://", "https://")):
            return parse_match_ids_from_url(cli_args[0])

        return parse_match_ids_from_input(" ".join(cli_args))

    print("Wybierz źródło ID: wpisz URL strony, ścieżkę do pliku albo ID ręcznie.", flush=True)
    if os.path.isfile(IDS_OUTPUT_PATH):
        print(f"Naciśnij Enter, aby użyć domyślnego pliku: {os.path.basename(IDS_OUTPUT_PATH)}", flush=True)

    try:
        source_input = input("Źródło: ").strip()
    except EOFError:
        return []

    if not source_input:
        if os.path.isfile(IDS_OUTPUT_PATH):
            return parse_match_ids_from_file(IDS_OUTPUT_PATH)
        return []

    if source_input.startswith(("http://", "https://")):
        return parse_match_ids_from_url(source_input)

    if os.path.isfile(source_input):
        return parse_match_ids_from_file(source_input)

    return parse_match_ids_from_input(source_input)


def scrape_match(match_id: int) -> Dict:
    url = BASE_URL.format(match_id=match_id)
    response = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
    response.raise_for_status()
    response.encoding = response.apparent_encoding

    soup = BeautifulSoup(response.text, "html.parser")

    home_team, away_team = parse_team_names(soup)
    match_score = parse_match_score(soup)
    lineups = parse_lineups_from_table(soup)
    goals = parse_goals_from_html(soup)
    yellow_cards, red_cards = parse_cards_from_lineups(lineups)

    return {
        "match_id": match_id,
        "url": url,
        "home_team": home_team,
        "away_team": away_team,
        "score": match_score,
        "lineups": lineups,
        "events": {
            "goals": goals,
            "yellow_cards": yellow_cards,
            "red_cards": red_cards,
        },
    }


if __name__ == "__main__":
    match_ids = get_match_ids()

    if not match_ids:
        print("Nie podano poprawnych ID meczów. Możesz podać URL strony, plik, ids_output.py albo ID ręcznie, np. python3 app.py --url https://twoja-strona.pl")
        raise SystemExit(1)

    print(f"Znaleziono {len(match_ids)} ID do pobrania.")
    total = len(match_ids)

    database = load_database()
    updated_count = 0

    for idx, match_id in enumerate(match_ids, start=1):
        try:
            print(f"\n[{idx}/{total}] Pobieram mecz {match_id}...")
            data = scrape_match(match_id)

            print("HOME:", data.get("home_team"))
            print("AWAY:", data.get("away_team"))
            print("SCORE:", data.get("score"))
            print("GOALS:", data.get("events", {}).get("goals"))
            print("HOME PLAYERS:", len(data.get("lineups", {}).get("home", [])))
            print("AWAY PLAYERS:", len(data.get("lineups", {}).get("away", [])))

            database = upsert_match(database, data)
            updated_count += 1
            print(f"Dodano / zaktualizowano mecz {match_id}")
        except Exception as e:
            print(f"Błąd dla meczu {match_id}: {e}")

    save_database(database)
    print(f"\nPrzetworzono {updated_count} meczów z tej paczki.")
    print(f"Łącznie w baza.json jest teraz {len(database)} meczów.")
import json
import os
from collections import defaultdict
from typing import Any
from flask import Flask, abort, render_template_string

app = Flask(__name__)

FULL_MATCH_MINUTES = 90

LIST_TEMPLATE = """
<!doctype html>
<html lang="pl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Podgląd bazy meczów</title>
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

        .match-link {
            display: block;
            color: inherit;
            text-decoration: none;
        }

        .match-link:hover {
            text-decoration: none;
        }

        .match-row {
            display: grid;
            grid-template-columns: 1fr auto 1fr;
            align-items: center;
            gap: 16px;
        }

        .team-left {
            text-align: right;
            font-weight: bold;
        }

        .team-right {
            text-align: left;
            font-weight: bold;
        }

        .score {
            font-size: 28px;
            line-height: 1;
            white-space: nowrap;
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

        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 12px;
            font-size: 14px;
        }

        th, td {
            text-align: left;
            padding: 10px 8px;
            border-bottom: 1px solid #e8e8e8;
        }

        th {
            background: #fafafa;
        }

        .num {
            text-align: right;
            white-space: nowrap;
        }
    </style>
</head>
<body>
    <h1>Lista meczów</h1>

    {% if matches %}
        {% for match in matches %}
            <div class="card">
                <a class="match-link" href="/match/{{ match.match_id }}">
                    <div class="match-row">
                        <div class="team-left">{{ match.home_team or 'Nieznana drużyna' }}</div>
                        <div class="score">{{ match.score or '?' }}</div>
                        <div class="team-right">{{ match.away_team or 'Nieznana drużyna' }}</div>
                    </div>
                    <div class="meta">match_id: {{ match.match_id }}</div>
                </a>
            </div>
        {% endfor %}
    {% else %}
        <div class="card empty">Nie znaleziono danych w pliku baza.json</div>
    {% endif %}

    <h2>Statystyki zawodników</h2>
    <div class="card">
        {% if player_stats %}
            <table>
                <thead>
                    <tr>
                        <th>Zawodnik</th>
                        <th class="num">Mecze</th>
                        <th class="num">Minuty</th>
                        <th class="num">Gole</th>
                        <th class="num">ŻK</th>
                        <th class="num">Gole / mecz</th>
                        <th class="num">Gole / 90</th>
                    </tr>
                </thead>
                <tbody>
                    {% for player in player_stats %}
                        <tr>
                            <td>{{ player.name }}</td>
                            <td class="num">{{ player.matches }}</td>
                            <td class="num">{{ player.minutes }}</td>
                            <td class="num">{{ player.goals }}</td>
                            <td class="num">{{ player.yellow_cards }}</td>
                            <td class="num">{{ '%.2f'|format(player.goals_per_match) }}</td>
                            <td class="num">{{ '%.2f'|format(player.goals_per_90) }}</td>
                        </tr>
                    {% endfor %}
                </tbody>
            </table>
        {% else %}
            <div class="empty">Brak danych o zawodnikach.</div>
        {% endif %}
    </div>
</body>
</html>
"""

DETAIL_TEMPLATE = """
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

        h1, h2, h3 {
            margin-bottom: 8px;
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

        .team-left {
            text-align: right;
        }

        .team-right {
            text-align: left;
        }

        .score {
            font-size: 34px;
            line-height: 1;
            white-space: nowrap;
        }

        .meta {
            color: #666;
            font-size: 14px;
            margin-bottom: 12px;
        }

        .grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 16px;
        }

        .section-title {
            font-size: 18px;
            margin: 14px 0 8px;
        }

        ul {
            padding-left: 20px;
            margin-top: 8px;
        }

        li {
            margin-bottom: 8px;
        }

        .badge {
            display: inline-block;
            padding: 2px 8px;
            border-radius: 999px;
            font-size: 12px;
            margin-left: 6px;
            vertical-align: middle;
        }

        .yellow { background: #ffe066; }
        .red { background: #ff8787; }

        .empty {
            color: #888;
            font-style: italic;
        }

        small {
            color: #555;
        }

        a {
            color: #0b57d0;
            text-decoration: none;
        }

        a:hover {
            text-decoration: underline;
        }

        @media (max-width: 800px) {
            .grid {
                grid-template-columns: 1fr;
            }
        }
    </style>
</head>
<body>
    <a class="back-link" href="/">← wróć do listy meczów</a>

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

        <div class="grid">
            <div>
                <h2>Skład gospodarzy</h2>
                {% if match.lineups and match.lineups.home %}
                    <ul>
                        {% for row in match.lineups.home %}
                            <li>
                                {% if row.starter %}
                                    ({{ row.starter.number }}) {{ row.starter.name }}
                                {% else %}
                                    brak danych
                                {% endif %}

                                {% if row.yellow_card %}
                                    <span class="badge yellow">ŻK</span>
                                {% endif %}

                                {% if row.red_card %}
                                    <span class="badge red">CZK</span>
                                {% endif %}

                                {% if row.sub_in %}
                                    <br>
                                    <small>
                                        {{ row.sub_minute }}' zmiana: schodzi ({{ row.sub_out.number }}) {{ row.sub_out.name }}, wchodzi ({{ row.sub_in.number }}) {{ row.sub_in.name }}
                                    </small>
                                {% endif %}
                            </li>
                        {% endfor %}
                    </ul>
                {% else %}
                    <div class="empty">Brak danych o składzie gospodarzy.</div>
                {% endif %}
            </div>

            <div>
                <h2>Skład gości</h2>
                {% if match.lineups and match.lineups.away %}
                    <ul>
                        {% for row in match.lineups.away %}
                            <li>
                                {% if row.starter %}
                                    ({{ row.starter.number }}) {{ row.starter.name }}
                                {% else %}
                                    brak danych
                                {% endif %}

                                {% if row.yellow_card %}
                                    <span class="badge yellow">ŻK</span>
                                {% endif %}

                                {% if row.red_card %}
                                    <span class="badge red">CZK</span>
                                {% endif %}

                                {% if row.sub_in %}
                                    <br>
                                    <small>
                                        {{ row.sub_minute }}' zmiana: schodzi ({{ row.sub_out.number }}) {{ row.sub_out.name }}, wchodzi ({{ row.sub_in.number }}) {{ row.sub_in.name }}
                                    </small>
                                {% endif %}
                            </li>
                        {% endfor %}
                    </ul>
                {% else %}
                    <div class="empty">Brak danych o składzie gości.</div>
                {% endif %}
            </div>
        </div>

        <h3 class="section-title">Gole</h3>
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

        <h3 class="section-title">Żółte kartki</h3>
        {% if match.events and match.events.yellow_cards %}
            <ul>
                {% for card in match.events.yellow_cards %}
                    <li>{{ card.player }} ({{ card.team_side }})</li>
                {% endfor %}
            </ul>
        {% else %}
            <div class="empty">Brak wykrytych żółtych kartek.</div>
        {% endif %}

        <h3 class="section-title">Czerwone kartki</h3>
        {% if match.events and match.events.red_cards %}
            <ul>
                {% for card in match.events.red_cards %}
                    <li>{{ card.player }} ({{ card.team_side }})</li>
                {% endfor %}
            </ul>
        {% else %}
            <div class="empty">Brak wykrytych czerwonych kartek.</div>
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


def minutes_as_starter(row: dict[str, Any]) -> int:
    sub_in = row.get("sub_in")
    sub_minute = row.get("sub_minute")

    if sub_in and isinstance(sub_minute, int):
        return max(0, min(FULL_MATCH_MINUTES, sub_minute))

    return FULL_MATCH_MINUTES


def minutes_as_substitute(sub_minute: Any) -> int:
    if not isinstance(sub_minute, int):
        return 0

    if sub_minute >= FULL_MATCH_MINUTES:
        return 1

    return max(0, FULL_MATCH_MINUTES - sub_minute)


def get_player_stats():
    matches = load_matches()
    stats = defaultdict(
        lambda: {
            "matches": 0,
            "minutes": 0,
            "goals": 0,
            "yellow_cards": 0,
        }
    )

    for match in matches:
        lineups = match.get("lineups", {})

        for side in ("home", "away"):
            for row in lineups.get(side, []):
                starter = row.get("starter")
                sub_in = row.get("sub_in")
                sub_minute = row.get("sub_minute")

                if starter and starter.get("name"):
                    starter_name = starter["name"]
                    stats[starter_name]["matches"] += 1
                    stats[starter_name]["minutes"] += minutes_as_starter(row)

                    if row.get("yellow_card"):
                        stats[starter_name]["yellow_cards"] += 1

                if sub_in and sub_in.get("name"):
                    sub_name = sub_in["name"]
                    stats[sub_name]["matches"] += 1
                    stats[sub_name]["minutes"] += minutes_as_substitute(sub_minute)

        for goal in match.get("events", {}).get("goals", []):
            scorer = goal.get("scorer")
            if scorer:
                stats[scorer]["goals"] += 1

    finalized = []
    for name, values in stats.items():
        matches_count = values["matches"]
        minutes = values["minutes"]
        goals = values["goals"]
        yellow_cards = values["yellow_cards"]

        finalized.append(
            {
                "name": name,
                "matches": matches_count,
                "minutes": minutes,
                "goals": goals,
                "yellow_cards": yellow_cards,
                "goals_per_match": goals / matches_count if matches_count else 0.0,
                "goals_per_90": (goals * 90 / minutes) if minutes else 0.0,
            }
        )

    return sorted(
        finalized,
        key=lambda item: (item["goals"], item["goals_per_match"], item["minutes"]),
        reverse=True,
    )


def get_match_by_id(match_id: int):
    matches = load_matches()
    for match in matches:
        if match.get("match_id") == match_id:
            return match
    return None


@app.route("/")
def index():
    matches = load_matches()
    player_stats = get_player_stats()
    return render_template_string(LIST_TEMPLATE, matches=matches, player_stats=player_stats)


@app.route("/match/<int:match_id>")
def match_detail(match_id: int):
    match = get_match_by_id(match_id)
    if not match:
        abort(404)
    return render_template_string(DETAIL_TEMPLATE, match=match)


if __name__ == "__main__":
    app.run(debug=True, port=5001)
