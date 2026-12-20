# Life Optimizer

Split is a React, TypeScript, Tailwind and ECharts training app hosted on GitHub Pages.
Public visitors can explore performance, compare blocks and model HYROX times.
Only the designated Supabase account can change the athlete log or approve a staged week.

## Run Split locally

Use the existing Python environment, Node 24 and the root environment file described below.
The build reads server credentials through Python. Put only the publishable browser key in
`web/.env.local` as `SUPABASE_PUBLISHABLE_KEY`. Without this key the app is read-only.
The public snapshot includes the project URL and publishable key. Never use a service key
in the frontend. The static snapshot and local credentials are ignored by Git.

```powershell
npm.cmd ci --prefix web
.venv/Scripts/python.exe -m dashboard.build
.venv/Scripts/python.exe -m dashboard.web_data
npm.cmd --prefix web run build
Copy-Item public/index.html web/dist/classic.html
.venv/Scripts/python.exe -m http.server 4187 --bind 127.0.0.1 --directory web/dist
```

Open the loopback address printed by Python. Vite development mode is available with
`npm run dev --prefix web` after generating the snapshot. The classic page is copied
only for production. Hash navigation and relative paths support project subdirectories.
The installed app caches static assets and its latest snapshot. Sign-in and saves require
connectivity. On supported browsers install from the browser menu or the install button.

The existing daily Actions workflow now builds both versions, uses repository variable
`SUPABASE_PUBLISHABLE_KEY`, and uploads only `web/dist`. The classic view is at
`classic.html`. The training snapshot refreshes at build time. Athlete entries are
queried separately on load and after saves. Neither user accounts nor owner drafts belong
in the public snapshot.

### Owner setup and access

For a fresh database apply migrations 0012 through 0014 in order, then bind exactly one verified
Supabase Auth UUID to `training_owner.account` using trusted administration. The configured
project already has these migrations and an owner. Tables containing raw Garmin records
remain restricted. The public log allows reads of all submitted notes, including feedback
and availability. Do not enter secrets or private travel details. The owner signs in with
email and password under Athlete. New sign-ups cannot self-assign ownership.

### Session preparation and private check-ins

In Training, select a date and expand a routine or the exercise library. The public
snapshot includes routine identifiers from `plan/routines.py` for Dec 21 through
March 7. Movement cues and video links live in `web/src/exercises.ts`. Rebuild
the snapshot after schedule changes. Check the dated accessory slots when moving
sessions. Preparation stays outside Garmin steps and workout adherence.

After signing in under Athlete, use **Save private check-in** under the session.
Return to that same date to log next-day symptoms. Only the owner can read or
edit these records in Split. The service role reads recent `routine_log` rows for
the private planning brief. Never share that brief in the public snapshot.
The separate **Save public entry** form still publishes its contents.

For browser tests, install Python Playwright in a test environment. Set `SPLIT_PREVIEW` to
the served app URL including its trailing slash and optionally set `CHROME_PATH` to a local
Chromium executable. Run `python web/tests/smoke.py` and `python web/tests/owner.py`.
The latter intercepts external calls and never signs into the real account.

## Architecture

- **Garmin Connect** -- source of all *training* data: daily wellness (HRV, sleep, stress,
  body battery, heart rate, respiration) and the training log (activities, duration,
  distance, HR, native training load, and the exercises, sets and loads behind
  every strength session)
- **Smart scale** -- bodyweight and body composition, via the Fitdays cloud
  (see below)
- **Supabase** -- raw data storage + the training plan (zones, plan weeks, sessions)
- **GitHub Actions** -- ingestion every day at 9am UTC
- **Training plan** -- lactate-anchored, generated on demand in multi-week blocks (see below)

## Training review and approval

Run `python -X utf8 -m plan.context` in the project environment. This reads activity,
scale, exercise, HRV, readiness and plan history from Supabase and reads the local
check-out export. Keep the brief private. Verify recent Garmin activities directly
when ingestion lags. Review travel, terrain, heat, availability and next-day feedback.

The planner proposes up to four weeks. Only the first week can be published in a
single review. Keep drafts in ignored data files. Use an explicit ISO Monday
`block_start`, `division`, and ordered `weeks`. Mark race sessions with `race_day`.
For stations supply `station_id` and the matching standard from `plan/config.py`.
Strength uses `lift_id`, `load_action` and the existing equipment fields.
Legacy files without dates and division must be reviewed again.

1. Preview with `python -m plan.persist data/draft.json`. This reads the existing week,
   validates the replacement and prints Garmin previews and a digest. No writes.
2. Review the exact dated week with Tomás. Check the prior weekend, current symptoms,
   actual equipment, race-day confirmation, working weights and scheduled steps.
3. To request an in-app decision, use `python -m plan.persist data/draft.json --stage`.
   This replaces the pending draft for that Monday only. The owner can review every step
   and confirm in Athlete. This writes the reviewed week, with no Garmin action.
   Alternatively, after explicit approval, use `python -m plan.persist data/draft.json --approve DIGEST`.
   The service-role RPC requires migration `0012_reviewed_week.sql` on PostgreSQL 15+
   before first use. The database preserves the previous week and rejects a stale
   header version. The next review needs its own newly dated draft.
4. `python -m plan.export` saves consecutive approved weeks to `data/approved.json`.
   Garmin scheduling is a separate operation.

### Planned versus completed

Use recorded running time for timed sessions, otherwise standalone distance.
Flag less than 85% or over 120% for review. A multisport parent has uncertain
running distance. A strength log alone cannot confirm station work. A matching
activity type does not verify every rep. Historical loads are descriptive.
The public plan tab offers a local Open time calculator. Private station splits
and next-morning feedback enter the planning brief via the check-out export.

### Sync runs to the Garmin watch

`plan.garmin_sync` puts the running part of each persisted session on the Garmin
calendar as a structured workout, so the watch guides the warm-up, reps,
recoveries, stations and cool-down. It reads Supabase, not the JSON, so only
persisted (reviewed) weeks reach the watch.

```bash
# Show what would be sent for the next 14 days (dry run, nothing is sent)
python -m plan.garmin_sync

# Upload and schedule
python -m plan.garmin_sync --apply

# After revising persisted sessions: replace their synced workouts
python -m plan.garmin_sync --apply --replace
```

- **What goes on the watch:** run steps, plus stations and recoveries that sit
  between runs (a sim). Strength steps, and stations before or after the running
  (a gym finisher), stay off it. A double day is named and described after its run
  only (`LOD 10-19 Run: 8 km easy (PM)`), so no gym text reaches the watch.
- **Targets:** easy steps alert on the `hr_max` ceiling, and fixed-pace work alerts
  on pace. A step can set `watch_target: "hr"` for a treadmill session.
- **Structured fields:** each run step needs `duration_s` or `distance_m`; see
  the watch fields on `Step` in `plan/models.py`. A run step with only prose is
  reported as `unstructured` and not uploaded.
- **Safety:** synced workouts are named `LOD MM-DD <title>` and carry a hash of
  their content. Re-running skips unchanged workouts. Changed sessions, and synced
  workouts whose session is gone, are only reported until `--replace` is passed.
  Workouts without the `LOD` prefix are never touched, and past dates are refused.

### Integrated workout check-out

Select a date under Training, open Log workout and sign in as the owner.
Report actual work, technique, reps left, symptoms and next-day response.
Record individual station metrics under the workout or enter a complete test under
Race or simulation. A Solo Open estimate requires measured running, transitions and
eight station splits. Comparisons are descriptive and omit penalties.

The planner reads phone check-outs before calculating progression eligibility.
Older local `data/checkouts.json` entries remain available without automatic publication.
An app record takes precedence on the same date. Upcoming availability, objectives and
adjustments inform the next review. Editing an entry does not change an approved
workout. The old check-out source remains available for historical use.

## Recap: monthly stories and the yearly Wrapped

The **Recap** tab shows each month as Instagram-style story cards, styled as a
printed race poster (paper, black ink, one orange). They're built from the same
data and rules as the other tabs (`dashboard/recap_metrics.py` for the numbers,
`dashboard/recap_tab.py` for the cards):

1. **Cover:** km, hours, active days and sessions, with a calendar where every
   session type is visible. A run is an ink square with its km, Hyrox is orange,
   gym is hatched, and a ride or hike is outlined and labelled. A run day that
   also had gym or Hyrox gets a labelled band. The legend counts sessions by type.
2. **Running:** week-by-week km against the plan, intensity split by average
   HR, longest run and outdoor easy pace.
3. **Strength:** sessions, tonnage, and the heaviest settled lifts with PRs
   (heavier than any earlier month).
4. **Body:** weight trend, overnight HRV against Garmin's baseline, and
   training load.
5. **In short:** up to four lines from fixed rules, plus the countdown to the
   next race.

How each number is derived is listed under the viewer ("How these numbers are
made"), not printed on the images.

Cards with no data for a month are skipped. The tab opens on the last finished
month, and the month in progress appears as "so far". It is compared with the
same number of days of the month before, not the whole month.

### Year in review ("Wrapped")

Each calendar year also gets a **Wrapped** story, listed first in the picker
(`build_year_recap` in `recap_metrics.py`, `year_story_cards` in
`recap_tab.py`). It uses the same viewer and export as the months, but each
card carries one idea, one big figure and one chart, on a background that
rotates between ink, paper and orange. Its five cards:

1. **Cover:** run km, with active days, hours and sessions; run km per month
   fills the back of the card.
2. **Days trained:** active days, and a grid of every day (one row per month),
   coloured by its main session, with the longest streak underlined.
3. **Running:** runs, cumulative km, and outdoor vs treadmill km.
4. **Early riser / Your hour:** the most common starting hour on a 24-hour
   dial, and the share of sessions before 8 a.m.
5. **The mix:** hours by session type as one column. An indoor-cardio class and
   a multisport simulation both count as "Hyrox and classes".

A card with nothing to show is skipped. Each card exports on its own
background colour.

### Wrapped as an Instagram post

`python -m dashboard.wrapped_post` renders the same five cards as a 3:4
carousel (1080 × 1440, the tallest size the feed shows uncropped), with your
photos as the slides themselves: each photo fills its card edge to edge, and the
figures and charts sit on it. Ink cards keep the photo in colour under dark
fades; the orange and paper cards print it in black and white through their own
colour. The days grid fills its card, so it takes no photo. The post opens on a
title slide (the year and "Wrapped" over a photo), so the cards drop the
"2026 Wrapped · so far" header line. Photos are personal, so this never
touches the public dashboard: the slide list, the photos and the output all live
under `data/`, which git ignores.

1. Put the photos and a slide list in `data/wrapped_photos/post.json`:

   ```json
   {
     "year": 2026,
     "slides": [
       {"card": "title", "photo": "portrait.jpg", "focus": "50% 40%"},
       {"card": "cover", "photo": "rope.jpg", "focus": "50% 18%"},
       {"card": "days"},
       {"card": "running", "photo": "race.jpg", "focus": "75% 30%", "credit": "Photographer"},
       {"card": "hours", "photo": "gym.jpg", "focus": "50% 30%"},
       {"card": "mix", "photo": "carry.jpg", "focus": "60% 40%"}
     ]
   }
   ```

   `card` is `title`, `cover`, `days`, `running`, `hours` or `mix`; `photo` is
   optional (not on `days`).
   `focus` is a CSS `object-position`: the part of the photo kept when it is
   cropped. `credit` prints "Photo: …" small on the slide.
2. Run `python -m dashboard.wrapped_post` (it reads Supabase like the build).
3. Open `data/wrapped_post/index.html` and press **Download all**: one PNG per
   slide, numbered in carousel order.

A year in progress is counted up to the build date and marked "so far". In
December and January the tab opens on the Wrapped (the current year in
December, the year just finished in January).

`Race` has two display-only fields that the plan generator never reads:
`event` (the event's own name) and `result` (the official result). Past races
are kept in the calendar as B races, so they change no block.

Tap the right side of a card for the next one, tap the left side to go back, and
hold to pause. Cards auto-advance every 6 seconds, except when the browser asks
for reduced motion. **Share card** renders the card on screen as a 1080 × 1920
PNG and opens the phone's share sheet. Where the browser can't share files, it
downloads the image instead. **Save all** downloads every card of the month.
The image is rendered in the browser by
[html-to-image](https://github.com/bubkoo/html-to-image), loaded from jsDelivr
and pinned to 1.11.13.

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/TomasAAM/life-optimizer.git
cd life-optimizer
```

### 2. Create a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

For development and CI checks, install the test dependencies instead:

```bash
pip install -r requirements-dev.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
# Fill in your credentials in .env
```

### 4. Run ingestion locally

```bash
python -m ingest.run
```

The command exits with a nonzero status when Garmin authentication, wellness,
or activity ingestion fails, or when either Garmin data stream has not completed
successfully within `GARMIN_MAX_STALENESS_HOURS` (36 hours by default). Every
Garmin stream resumes from its own stored watermark and re-reads two days by
default, controlled by `GARMIN_SYNC_OVERLAP_DAYS`.

### 5. Backfill the strength history (once)

The daily pipeline only looks at its sync window, so the exercise tables start
empty. The per-exercise summary rides along in the activity payload and costs
nothing extra; the per-set detail costs one Garmin call per strength or HIIT
session, so the history is loaded in one pass:

```bash
python -m scripts.backfill_exercise_sets
```

Safe to re-run — every session is rewritten wholesale rather than upserted, so a
movement renamed in Garmin Connect corrects itself on the next pass. Pass a date
to start later, e.g. `python -m scripts.backfill_exercise_sets 2026-07-01`.

## GitHub Actions

The workflow runs every day at 9am UTC. You can also trigger it manually from the
Actions tab. It runs the Python and Fitdays bridge tests before ingestion. A failed
or stale critical Garmin source stops the job before the dashboard artifact is built,
so GitHub Pages keeps serving the last successful deployment.

Required secrets:
- `GARMIN_EMAIL`
- `GARMIN_PASSWORD`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `FITDAYS_EMAIL` and `FITDAYS_PASSWORD` -- required together for automatic
  smart-scale ingestion from the Fitdays cloud.

Optional:
- `BODY_SHEET_CSV_URL` -- Health Connect relay fallback if the Fitdays request fails.

## Body composition (smart scale)

Weight and body composition come from the Fitdays cloud through the unofficial,
pinned `fitdays-api` SDK. The scheduled job reads the complete account history,
keeps the active profile's non-deleted measurements, converts each timestamp to
the Santiago wall clock, and upserts the result into Supabase:

```
Vitalia scale -> Fitdays app -> Fitdays cloud
  -> scripts/fitdays_export.mjs
  -> ingest/body_composition.py -> Supabase
```

Set `FITDAYS_EMAIL` and `FITDAYS_PASSWORD` as encrypted repository secrets. The
account is hosted in the `us` Fitdays region, which the workflow supplies explicitly.
The credentials are inherited by the Node bridge and never written to its JSON output.

The previous Health Connect-to-Sheet route remains available through
`BODY_SHEET_CSV_URL`. It runs automatically only when the Fitdays source is unavailable.
Both routes upsert the available history, so repeated runs are idempotent.

Two things worth knowing about the data:

- **Only weight is measured.** The scale reports body fat, muscle, water, bone,
  visceral fat and metabolic age from a *single* bioimpedance reading pushed through
  the vendor's undisclosed regression, so those are one estimate shown many ways
  rather than independent metrics. The dashboard draws the derived split dashed.
- **The Fitdays API returns the complete vendor record**, including visceral fat,
  metabolic age, BMI, protein, skeletal muscle and impedance. The current table keeps
  weight, body fat, lean mass, bone mass and body-water mass because those are the
  fields used by the dashboard. The bridge can expose the others later without
  changing the source.

Timestamps are stored as **local wall clock** (`measured_at_local`), not UTC, because
`BENCHMARKS.md` prescribes weighing fasted in the morning and the dashboard flags
readings taken off that protocol -- normalising to UTC would shift a Santiago 07:12
weigh-in to 10:12 and mislabel it.

## Database schema

| Table | Rows | Description |
|---|---|---|
| `garmin_activities` | 1 per session | Summary + native training load |
| `garmin_activity_exercises` | 1 per exercise per session | What was lifted: sets, reps, tonnage, heaviest load |
| `garmin_exercise_sets` | 1 per set (rests included) | The individual set, with Garmin's confidence that it named the movement |
| `garmin_daily_wellness` | 1 per day | Daily biometric summary |
| `garmin_hrv_readings` | ~73 per night | 5-min HRV during sleep |
| `garmin_heart_rate_readings` | ~300 per day | 2-min HR all day |
| `garmin_stress_readings` | ~200 per day | 3-min stress all day |
| `garmin_training_readiness` | 2-4 per day | Readiness snapshots |
| `body_composition` | 1 per weigh-in | Weight + body-fat estimate from the smart scale |
| `ingestion_source_status` | 1 per source | Last attempt, last success, result counts, and safe reason code |

## Database security

Apply migrations `0010_enforce_rls_on_health_data.sql` and
`0011_ingestion_source_status.sql` in order before running the updated pipeline.
They enable row-level security on every health, training-plan, archive, and status
table and revoke all table privileges from Supabase's `anon` and `authenticated`
roles. No client policies are created, so Data API calls from those roles are
denied by default.

Ingestion and dashboard generation run only in trusted backend jobs with
`SUPABASE_SERVICE_ROLE_KEY`. The generated Pages site is static and contains
neither Supabase credentials nor browser-side database requests. Keep the service
role key only in `.env` locally and in encrypted GitHub Actions secrets; never add
it to repository files or client code.

Each migration ends with a catalog check and raises an exception if RLS or the
client-role revocations are missing. After the status-table migration is applied,
the public dashboard shows the latest success time and outcome for each source;
it never renders exception messages or provider responses.

### Retired: Strava (frozen archive)

Strava was the original activity source. API access was lost and the tables stopped
receiving rows on **2026-06-27**; ingestion was removed on 2026-09-01. The historical
data is **kept in Supabase, read-only, and is not read by any code**:

| Table | Rows | Notes |
|---|---|---|
| `strava_activities` | 172 (2026-03-08 → 2026-06-27) | Superseded by `garmin_activities`, which covers the same window from 2026-03-09 |
| `strava_activity_streams` | ~344k | Per-second HR/pace/power streams. No Garmin equivalent exists -- irreplaceable |

The rows were deliberately **not** migrated into `garmin_activities`: Garmin already
recorded the same sessions, so a migration would have duplicated them and corrupted the
training-load signal the dashboard depends on. Query these tables directly if you ever
need the pre-July history.
