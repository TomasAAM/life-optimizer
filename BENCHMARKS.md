# Benchmarks — hybrid endurance (Hyrox + 21k)

## Current protocol · December 20, 2026

Test only when a result changes training. Compare measured distances, surface,
weather, grade, travel and recovery. Keep official times and GPS segments separate.

- **Valdivia, February 21.** Garmin best 1:30:20. Use 4:15–4:16/km as a candidate
  pace, confirmed by sustained running and recovery. LT2 of 178 bpm at 4:10/km
  remains an estimate. Keep recorded lap peaks distinct from end HR.
- **Santiago, March 6–7.** Men's Open solo sub-70. Confirm the actual day.
  Use measured circuits 1–4 and 5–8 in separate weeks. Log station seconds,
  transition seconds, breaks, no-reps, following measured kilometre and symptoms.
  Match sled, turf and direction. Do not sum two fresh circuits as a race prediction.
- **Decision example.** 28 min stations, 4 min Roxzone and 8 × 4:40 gives 69:20.
  This is an arithmetic scenario. Treat doubles and PFT as separate formats.
- **Strength.** No automatic maximum tests. Require clean movement, comparable
  equipment, reps in reserve, symptom review and a recent check-out before progression.

## Results log

Append-only. One row per measurement.

| Date | Domain | Benchmark | Value | Unit | Context (RPE / conditions) | Notes |
|---|---|---|---|---|---|---|
| 2026-06-19 | Endurance | LT2 | 4:34 @ 163 | /km @ bpm | Lab lactate test | **SUPERSEDED 2026-09-06** — see the 08-30 re-anchor row. Wide method spread; LT1 not captured (started too fast) |
| 2026-07-21 | Endurance | 5k PB | <20:00 | min:s | Self-reported, not a controlled test | Establish a clean baseline in a controlled 5k TT |
| 2026-08-11 | Endurance | 30-min TT — LTHR | ~180 | bpm | Home treadmill, 06:09. **Not fresh**: 6 h hike Sun + gym & 8.9 km Mon. Garmin 23934675768 | **Protocol not met** — run as three progressive steps (5:33/km @ 171 · 5:02 @ 177 · 4:43 @ 182-183), not one even maximal effort. Treadmill auto-paused 75 s at 24:00; moving time still 29:39, so the stop cost ~20 s and is *not* why the test is compromised. HR half survives: 177 held steady 10 min with two step-ups above it, finishing at 191 (max 192). Naive Friel last-20 avg = 179.6. Corroborating: routine easy long runs sit at HR 150, impossible if LT2 HR were 163. |
| 2026-08-11 | Endurance | 30-min TT — threshold pace | VOID | /km | As above | Watch was **not paired to the treadmill** → wrist-estimated distance. Pace unusable at any confidence. Retest outdoors on a flat measured loop. |
| 2026-08-30 | Endurance | 10 km | 39:35 | min:s | Outdoor, 07:30. 10.565 km in 41:49 = 3:57.6/km, avg HR 183, max 194, 84 m gain, cadence 174. 2.4 km warm-up + 5.3 km cool-down. Garmin 24171757728 | Not tagged as a race but run as one. The strongest performance anchor on file — supersedes the self-reported 5k. |
| 2026-09-05 | Hyrox | Full station sim | 48:48 | min:s | Peñalolén, 32 laps, 5.98 km, max HR 194, TE 4.8 (VO2max), anaerobic TE 3.5, load 431. Garmin 24251406115 | Per-station splits not broken out. Log them next time — the sim is only a benchmark if the station times are recoverable. |
| 2026-09-06 | Endurance | LT2 (re-anchor) | 4:16 @ 175 | /km @ bpm | Derived, not tested. From the 08-30 10 km + the surviving HR half of the 08-11 TT | Fitting the measured pace–HR curve (6:02→133, 5:05→154, 3:58→183) and extrapolating to 175 bpm gives 4:18 from either end; Riegel on the 10 km gives 4:03. Took 4:16. `training_zones` reseeded. **Confirm with the outdoor 30-min TT in the week of 09-14** — this is an inference until then. |
| 2026-09-13 | Endurance | Official 10 km race | 40:40 | min:s | Las Condes Carrera; Garmin 9.994 km, 69 m gain, avg HR 181, max HR 195 | Replaces the scheduled outdoor 30-min TT as the current performance benchmark. Rolling course and no kilometre splits: it supports the working 4:16/km threshold prescription but does not precisely re-anchor LTHR. |
| 2026-09-22 | Body | Bodyweight | 84.4 | kg | Fitdays scale, mean of 15 fasted AM weigh-ins 2026-09-07..09-22 (range 83.8–85.4) | Replaces the self-reported 75 kg. `ATHLETE_BODYWEIGHT_KG` updated. |
| 2026-09-22 | Strength | Working loads (config refresh) | see notes | kg | Settled Garmin sets, Aug–Sep | Trap-bar 140×3 top (08-11), 130×3 back-offs · squat 100×5 (08-18) · hip thrust 110×8×3 (09-08) · pull-up bw+10×4–5 (since 08-31) · OHP 62.5×4–5 (09-21) · DB bench 2×34×8 (09-21). `ATHLETE_LOADS` updated. |
| 2026-09-22 | Endurance | LT2 (re-anchor) | 4:10 @ 178 | /km @ bpm | Derived, not tested. Pace–HR curve + 08-30 and 09-13 10 km races + 08-11 TT (HR half) + 09-22 3×8 min reps | The curve (6:02→133, 5:05→154, 3:58→183, ~2.3 s/km per bpm) gives 4:10 at 178 from either end. Two ~40 min races averaged HR 183 and 181 (≈1–2% above LTHR); the naive TT last-20 was 179.6. On 09-22, 4:12/km held steady at avg HR 174 while 4:09/km drifted 177→181 within the rep. Supersedes 4:16 @ 175, which assumed LTHR = 175. Keep confirming from steady threshold reps. |
| 2026-11-14 | Body | Bodyweight | 83.2 | kg | Fitdays scale, mean of 14 morning weigh-ins 2026-11-01..11-14 (range 82.05–84.45) | `ATHLETE_BODYWEIGHT_KG` 84.4 → 83.2. |
| 2026-11-14 | Strength | Working loads (config refresh) | see notes | kg | Settled Garmin sets, 10-21..11-06 | Trap-bar 150×3 top (10-21), 160×1 (10-27), 140×3 back-offs · squat 115×3×4 (11-03) · hip thrust 139×8 (11-03, as logged) · pull-up bw+20×3×5 (11-02) · OHP and DB bench unchanged (no settled sets since). A 25 kg × 12 pull-up set on 11-06 is a Garmin merge artefact and was ignored. `ATHLETE_LOADS` updated. |
| 2026-09-24 | Endurance | LT1 (estimate) | ~145 @ ~5:25 | bpm @ /km | Athlete's talk test on easy runs; no lab or HRV test | Above 145 full sentences stop and the athlete slows down. Easy runs had averaged 128-140 bpm (09-23: 10 km at 5:51/km, HR 136, 91% of time below 144), so the old 81-89% LTHR Endurance band (144-158) sat above the easy running. Zones now Z1 <130 · Z2 130-145 · Z3 145-166; Z4-Z5 unchanged. Pace is read off recorded runs and is only a guide. |
| 2026-11-27 | Hyrox | HYROX PFT (official, B race) | 21:36 | min:s | Fri 19:20, watch read 30 °C (wrist, reads warm). Readiness 50 AM after a full Mon-Thu. Garmin 25219908370 | Run 1 km ~3:50/km moving, HR 183-185 from minute 1. BBJ + lunges at HR 185-189 (peak 194). Row: HR fell to 175-180. Push-ups + wall balls (6 kg): HR 150-165, so local muscular failure, not cardio. Only 2 laps, so no station splits; official splits pending. Read: fast start + pushing endurance. |
| 2026-11-08 | Endurance | Official 5 km race | 19:05 | min:s | Watch 5.02 km in 19:15, avg HR 182. ~16-20 °C at race time (Open-Meteo, not Garmin weather) | Riegel puts it at a 39:20-39:27 10 km, in line with the 08-30 39:35 run at ~8 °C, so not a regression once heat is allowed for. |
| 2026-11-14 | Hyrox | Hybrid Monkey VI, mixed doubles Open | 1:06:53 | h:min:s | Hyrox simulator | **1st place.** Doubles: shared stations, so only the running half is an individual signal. |
| 2026-11-22 | Endurance | 10 km race (B race) | 39:38 for 9.64 km (watch) | min:s | Avg HR 182, 87 m gain, ~15-17 °C | **Official time and course distance pending.** The watch read 360 m short, so 39:38 is not a 10 km time; don't compare it with 08-30 or 09-13 until the official result is in. |
| 2026-12-14 | Strength | Working loads (config refresh) | see notes | kg | Settled Garmin sets, 11-24..12-09 | Squat 118×3×4 (11-24) · trap-bar 155×3 top, 145×3 back-offs (12-01) · hip thrust 139×8×3 (11-24, unchanged) · pull-up bw+22.5×3×5 (12-02) · OHP 65×4×4 (12-02), 65×4×3 (12-08) · DB bench 75 lb (34 kg)/hand 9/8/8 (12-02), the gym's heaviest dumbbell. `ATHLETE_LOADS` updated. |

| 2026-12-20 | Endurance | Garmin half record verified | 1:30:20 | h:min:s | April 26 Santiago, full activity 1:31:30 | Official chip time unconfirmed. |
| 2026-12-20 | HYROX | Mixed doubles simulation | 1:07:57 | h:min:s | Garmin multisport, mean HR 178 | Stairs at each run start. Uneven distance against nominal 1 km. Exclude parent distance from verified running. |

_Add new rows as you test. Keep dates ISO (YYYY-MM-DD)._
