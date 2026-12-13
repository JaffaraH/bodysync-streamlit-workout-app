<h1 align="center">BodySync</h1>

<p align="center">
A free, phone-first workout app. Pick a workout or build your own, follow it set by set, and see your progress add up.<br>
Health tips in the app cite their sources.
</p>

<p align="center">
  <a href="https://bodysync-workout.streamlit.app"><b>Open the live app</b></a> ·
  <a href="PRIVACY.md">Privacy</a> ·
  <a href="https://github.com/JaffaraH/bodysync-workout-app/issues">Report a problem</a>
</p>

<p align="center">
  <img src="docs/demo.gif" width="300" alt="Demo: workouts, what each move works, a set with a moving demo, the rest timer, building a playlist, a skill ladder, and progress">
</p>

**Try it:** open the [live app](https://bodysync-workout.streamlit.app) and tap **Continue with Google**. Any Google account works.
There is nothing to install. Your workouts are saved in a hidden folder in *your own* Google Drive, and the people who run
BodySync can't see them. The free host sleeps when idle, so the first visit can take about 30 seconds.

## What makes it different

- **Backed by research.** Health advice cites the study or guideline it comes from.
- **Explains the why.** Each move says what it works and how it fits your goal.
- **Honest goals.** For example, the flat-stomach plan says ab moves alone don't burn belly fat, and pairs strength with walking.
- **Gets harder with you.** It suggests your next weight and reps from what you did last time.
- **Yours to build.** Make playlists from 870+ exercises, add your own with photos, or turn a workout video or link into a playlist.
- **Your data stays yours.** With Google sign-in, everything is saved to your own Google account, not to a database we run.

## For reviewers: how it is built

- **Stack:** Python and [Streamlit](https://streamlit.io); Google sign-in (OpenID Connect) and Google Drive; Gemini for the optional AI features; SQLite for local use.
- **No server-side database for users.** Each person's data is one JSON file in their Drive's private app-data folder
  (`drive.appdata`, a non-sensitive scope), so the host never holds workout data. See [db_drive.py](bodysync/storage/db_drive.py) and [PRIVACY.md](PRIVACY.md).
- **One storage interface, four backends** (SQLite, Drive, Postgres, BigQuery) behind [db.py](bodysync/storage/db.py), so pages never know where data lives.
- **Logic kept apart from screens.** Training rules (progressive overload, skill ladders) live in `bodysync/core/`, have no
  Streamlit imports (a test checks this) and are unit-tested. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- **Tests:** 29 test files plus a compile and lint pass, run with one command (`python tests/run_all.py`, must say ALL CLEAN).
  They include a hostile-input test and a simulated Drive (saving, expired sign-in, full storage, refused access).
- **Evidence over claims:** health advice cites sources in [research.json](bodysync/content/research.json); the audit is in [docs/RESEARCH_AUDIT.md](docs/RESEARCH_AUDIT.md).
- **Status:** live on Streamlit Community Cloud.

## Project layout

```text
homepage.py        entry point (streamlit run homepage.py)
run.py             local launcher: downloads the exercise database, asks for optional keys, starts the app
bodysync/
  screens/         every page and shared flow (Streamlit)
  core/            training rules, no Streamlit, unit-tested
  storage/         one storage interface, four backends
  content/         exercise catalog, curated workouts, skill ladders, research (.json)
  services/        Gemini, GIPHY, exercise database download, links and videos
tests/             python tests/run_all.py
docs/              architecture, design rules, deployment, research audit
experiments/       prototypes behind the video import (splitting a workout video into moves); not part of the app
site/              plain homepage and privacy page
```

## Features

- **Workouts:** curated workouts for home and the gym, each showing what it targets and why.
- **Guided sets:** moving demos, a rest timer, pause, and changes mid-workout.
- **Progressive overload:** suggests your next weight and reps from last time.
- **Playlists:** build your own workouts, including your own exercises with photos.
- **Skills:** step-by-step ladders (push-up, pull-up, pistol squat, handstand, splits).
- **Plan my week:** pick your days and goals, plus an optional walking habit.
- **Progress:** weekly streak, totals, and history.
- **Nutrition:** a daily protein target and tally (no calorie counting).
- **FitBuddy AI (optional):** weekly plans and meal ideas with Gemini.

## Run it locally

You need Python 3.10 or newer.

```bash
git clone https://github.com/JaffaraH/bodysync-workout-app.git
cd bodysync-workout-app
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

The app opens at <http://localhost:8501>. There's no sign-in on your own computer, and your data stays in the
`data/` folder. On first run, `run.py` downloads the open exercise database and asks for optional API keys (press
Enter to skip).

| Optional key | Turns on | Get it |
|---|---|---|
| `GEMINI_API_KEY` | FitBuddy AI and meal ideas | [Google AI Studio](https://aistudio.google.com/apikey) (free) |
| `GIPHY_API_KEY` | GIFs between sets | [GIPHY Developers](https://developers.giphy.com/) (free) |
| `EDAMAM_APP_ID`, `EDAMAM_APP_KEY` | Recipe search | [Edamam](https://developer.edamam.com/) |

## Run the tests

```bash
python tests/run_all.py   # compiles everything, runs pyflakes and every tests/test_*.py; must say ALL CLEAN
```

## Details

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the code is organised, and how to add workouts, exercises and skills.
- [docs/DEPLOY.md](docs/DEPLOY.md): host your own copy with Google sign-in.
- [site/](site/): the plain homepage and policy page, in case a custom domain is ever needed.
- [PRIVACY.md](PRIVACY.md): what is stored and where.
- [docs/RESEARCH_AUDIT.md](docs/RESEARCH_AUDIT.md) and [research.json](bodysync/content/research.json): the research behind each recommendation.

## Credits

- Exercises and photos: [Free Exercise DB](https://github.com/yuhonas/free-exercise-db) (public domain).
- Pike Push-Up drawing: [wger.de](https://wger.de/en/exercise/454/view/) contributors, CC BY-SA 4.0.
- Celebration flame: [Noto Emoji](https://github.com/googlefonts/noto-emoji) by Google, CC BY 4.0.

## Contributors

- [JaffaraH](https://github.com/JaffaraH)
- [alishuhh](https://github.com/alishuhh)
- [ba-00001](https://github.com/ba-00001)
