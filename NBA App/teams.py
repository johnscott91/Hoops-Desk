"""The 30 NBA teams and the words used to spot them in headlines."""
import re

# (abbr, full name, words that identify the team in a headline or summary)
TEAMS = [
    ("ATL", "Atlanta Hawks", ["Hawks", "Atlanta"]),
    ("BOS", "Boston Celtics", ["Celtics", "Boston"]),
    ("BKN", "Brooklyn Nets", ["Nets", "Brooklyn"]),
    ("CHA", "Charlotte Hornets", ["Hornets", "Charlotte"]),
    ("CHI", "Chicago Bulls", ["Bulls", "Chicago"]),
    ("CLE", "Cleveland Cavaliers", ["Cavaliers", "Cavs", "Cleveland"]),
    ("DAL", "Dallas Mavericks", ["Mavericks", "Mavs", "Dallas"]),
    ("DEN", "Denver Nuggets", ["Nuggets", "Denver"]),
    ("DET", "Detroit Pistons", ["Pistons", "Detroit"]),
    ("GSW", "Golden State Warriors", ["Warriors", "Golden State"]),
    ("HOU", "Houston Rockets", ["Rockets", "Houston"]),
    ("IND", "Indiana Pacers", ["Pacers", "Indiana"]),
    ("LAC", "LA Clippers", ["Clippers"]),
    ("LAL", "Los Angeles Lakers", ["Lakers"]),
    ("MEM", "Memphis Grizzlies", ["Grizzlies", "Memphis"]),
    ("MIA", "Miami Heat", ["Heat", "Miami"]),
    ("MIL", "Milwaukee Bucks", ["Bucks", "Milwaukee"]),
    ("MIN", "Minnesota Timberwolves", ["Timberwolves", "Wolves", "Minnesota"]),
    ("NOP", "New Orleans Pelicans", ["Pelicans", "New Orleans"]),
    ("NYK", "New York Knicks", ["Knicks", "New York"]),
    ("OKC", "Oklahoma City Thunder", ["Thunder", "Oklahoma City"]),
    ("ORL", "Orlando Magic", ["Magic", "Orlando"]),
    ("PHI", "Philadelphia 76ers", ["76ers", "Sixers", "Philadelphia"]),
    ("PHX", "Phoenix Suns", ["Suns", "Phoenix"]),
    ("POR", "Portland Trail Blazers", ["Trail Blazers", "Blazers", "Portland"]),
    ("SAC", "Sacramento Kings", ["Kings", "Sacramento"]),
    ("SAS", "San Antonio Spurs", ["Spurs", "San Antonio"]),
    ("TOR", "Toronto Raptors", ["Raptors", "Toronto"]),
    ("UTA", "Utah Jazz", ["Jazz", "Utah"]),
    ("WAS", "Washington Wizards", ["Wizards", "Washington"]),
]

# Case-sensitive whole-word match, so "heat" in a sentence doesn't tag Miami.
_PATTERNS = [(abbr, re.compile(r"\b(?:" + "|".join(map(re.escape, words)) + r")\b"))
             for abbr, _, words in TEAMS]


def tag_teams(text):
    """Return the abbreviations of every team mentioned in text."""
    return [abbr for abbr, pat in _PATTERNS if pat.search(text or "")]


def team_list():
    return [{"abbr": a, "name": n} for a, n, _ in TEAMS]
