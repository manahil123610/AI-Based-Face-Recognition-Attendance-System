# FaceTrack — AI Face Recognition Attendance System

A local attendance system: Flask + SQLite + OpenCV + `face_recognition` (dlib).
The webcam runs on the server, frames are streamed as MJPEG, and only
128-number face encodings are stored — never raw photos.

---

## 1. Requirements

- Windows 10/11 (tested on Windows 11, Python 3.12.10)
- Python 3.10 or newer, 64-bit
- A webcam (tested at index 0, 640×480)
- No GPU, no internet connection at runtime, no cloud account

---

## 2. Install (exact commands)

`dlib` has no official Windows wheel on PyPI, so a plain
`pip install face-recognition` tries to compile dlib and fails unless CMake and
Visual Studio Build Tools are installed. Use the prebuilt `dlib-bin` wheel:

```powershell
cd "C:\path\to\AI powered face detection attendance system"

python -m pip install -r requirements.txt
python -m pip install dlib-bin==20.0.1.post1
python -m pip install face-recognition==1.3.0 --no-deps
python -m pip install "setuptools<81"
```

| Package | Why it is needed |
|---|---|
| `dlib-bin` | Prebuilt `dlib` module (cp312-win_amd64 wheel). Replaces compiling dlib. |
| `face-recognition --no-deps` | Skips its `dlib` dependency, which cannot be built here. |
| `face_recognition_models`, `Click`, `numpy`, `Pillow` | Dependencies skipped by `--no-deps`; already listed in `requirements.txt`. |
| `setuptools<81` | `face_recognition_models` imports `pkg_resources`; setuptools 81+ removed it (`ModuleNotFoundError: No module named 'pkg_resources'`). |

Verify the imports:

```powershell
python -c "import dlib, face_recognition, cv2, flask, numpy; print('dlib', dlib.__version__); print('cv2', cv2.__version__); print('flask', flask.__version__)"
```

Expected (versions may be slightly newer):

```
dlib 20.0.1
cv2 5.1.0
flask 3.1.3
```

A harmless `pkg_resources is deprecated` warning appears on import.

---

## 3. Run

```powershell
python seed_admin.py     # creates instance/attendance.db and the admin user
python app.py            # serves http://127.0.0.1:5000
```

`seed_admin.py` is idempotent: running it again prints
`Admin 'admin' already exists - no change.` and changes nothing.

### Default admin login

| Field | Value |
|---|---|
| URL | <http://127.0.0.1:5000/login> |
| Username | `admin` |
| Password | `admin123` |

`admin123` is a development fallback and `seed_admin.py` prints a warning when
it is used. For real use, set a strong password **before the first seed**:

```powershell
$env:ADMIN_PASSWORD = "choose-a-long-password"
Remove-Item instance\attendance.db -ErrorAction SilentlyContinue
python seed_admin.py
```

Only the Werkzeug hash (`scrypt:...`) is stored; the plaintext is never saved.

---
<img width="932" height="419" alt="image" src="https://github.com/user-attachments/assets/3479d324-d22d-464f-a1a7-6eb3ab23b9bf" />
<img width="629" height="409" alt="image" src="https://github.com/user-attachments/assets/0dc71bb6-84e3-45da-b97d-38b0be31df72" />
<img width="904" height="419" alt="image" src="https://github.com/user-attachments/assets/859c0bcb-c686-4506-b815-9a6c1ae71454" />



## 4. What each page does

| Page | Purpose |
|---|---|
| `/login` | Session login. Every other admin page and API redirects here when signed out. |
| `/dashboard` | Stat cards (total users, present today, absent today, consent on file), users table with add/edit/delete, attendance table with a date filter. |
| `/users` | Full user management: add a profile, edit name/ID/department/active, delete a user. |
| `/register` | Consent + webcam capture of 5–10 encodings. Exactly one face per frame. |
| `/live` | MJPEG preview, green boxes for known faces and red `Unknown`, blink liveness, automatic attendance, on-page notifications. |
| `/attendance` | One row per user per day, date filter, manual mark/correction (method `manual`), audit trail. |
| `/reports` | Daily and monthly reports, present/absent per active user, CSV export. |

---

## 5. How recognition and liveness work

- Detection runs on the frame resized to **1/4**; recognition runs on every
  **3rd** captured frame.
- Encodings are compared with tolerance **0.5** (lower distance = better match).
  A distance above 0.5 is `Unknown` and is never written to the database.
- Liveness uses the Eye Aspect Ratio (EAR) from the **68-point** landmark model.
  The 5-point model exposes only two points per eye, so EAR is `None`.
- A blink is confirmed when EAR falls below **72%** of that face's rolling
  open-eye baseline for 2 consecutive processed frames and then recovers above
  **86%**. A per-face baseline is needed because open-eye EAR varies from ~0.18
  to ~0.32 between people.
- Attendance is inserted only after that blink: `Present`, method `auto`, with
  date and time. `UNIQUE(user_id, date)` plus a pre-insert check prevents
  duplicates. A second sighting the same day shows
  “Already marked today”.

---

## 6. Database (`instance/attendance.db`)

| Table | Contents |
|---|---|
| `admins` | username + Werkzeug password hash |
| `users` | name, employee_id (unique), department, active |
| `face_encodings` | 128-float64 blobs, 5–10 per user, `ON DELETE CASCADE` |
| `consent` | one timestamped consent row per user, `ON DELETE CASCADE` |
| `attendance` | `UNIQUE(user_id, date)`, status, method auto/manual, confidence |
| `audit_log` | logins, user add/edit/delete, registrations, manual attendance |

Deleting a user removes their encodings, consent **and** attendance in one
cascade, and writes `user_deleted` to the audit log.

### Report rules

- **Daily** covers every active user. A user with no row that day is shown as
  `Absent`. A future date shows `—`.
- **Monthly** counts `Present` and `Late` rows. `Absent` is calculated as
  *weekdays (Mon–Fri) elapsed in the month* minus present days. This is stated
  on the page. If your organisation works other days, adjust
  `weekdays_elapsed()` in `routes/reports.py`.
- CSVs are UTF-8 with a BOM so Excel opens them cleanly.

---

## 7. Configuration

Everything lives in `config.py` and can be overridden with environment
variables:

`SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ATTENDANCE_DB`,
`CAMERA_INDEX`, `CAMERA_WIDTH`, `CAMERA_HEIGHT`, `SESSION_COOKIE_SECURE`.

Recognition/liveness values: `FACE_TOLERANCE=0.5`, `DETECTION_SCALE=0.25`,
`PROCESS_EVERY_N_FRAMES=3`, `EAR_DROP_RATIO=0.72`, `EAR_RECOVER_RATIO=0.86`.

---

## 8. Project layout

```
app.py                    app factory, CSRF, security headers, error pages
config.py                 all tunables
database.py               schema, connections, seeding, attendance, audit, delete
queries.py                read models for admin pages, user add/update
face_engine.py            encodings, matching, EAR, blink state machine
camera.py                 threaded webcam, recognition loop, events
overlay.py                green/red box and label drawing
registration_capture.py   5–10 frame capture, exactly one face per frame
routes/
  auth.py                 login/logout, login_required
  main.py                 dashboard
  users.py                add, edit, delete users
  register.py             registration page + API
  live.py                 live page, MJPEG feed, status API
  attendance.py           attendance list + manual correction
  reports.py              daily/monthly reports + CSV
templates/                base + pages + _add_user/_users_table partials
static/                   css, js, favicon
seed_admin.py             creates the database and admin
```

---

## 9. Security notes

- Every admin page, API and CSV export requires a session (`login_required`).
- Every POST requires the session CSRF token; missing/foreign tokens return 400.
- Passwords are Werkzeug hashes; the session stores only `admin_id` and username.
- Raw frames are never persisted; only encodings and consent timestamps are.
- Delete cascades all biometric and attendance data for a user.
- Defaults (`SECRET_KEY`, `admin123`) are for local development only. Set both
  before real use and do not expose the development server to a network.

---

## 10. Test checklist — the 14 requirements

Run `python app.py`, sign in as `admin` / `admin123`, and work through this list.

| # | Requirement | How to test | Pass criteria |
|---|---|---|---|
| 1 | Windows install works | Run the four install commands from §2, then the import check | Prints `dlib 20.0.1` / `cv2 …` / `flask …` |
| 2 | Hashed admin + seeded DB | Run `python seed_admin.py`, then `python seed_admin.py` again | First run creates admin with warning; second says “already exists” |
| 3 | Login required on every admin route | Sign out, open `/dashboard`, `/users`, `/reports`, `/users/1/edit` | Each redirects to `/login`; CSV URLs redirect too |
| 4 | CSRF on POSTs | Submit the add-user form after deleting the `csrf_token` field (DevTools), or POST with curl | Request rejected with 400, user not created |
| 5 | Dashboard stat cards | Sign in, open **Dashboard** | Cards show total users, present today, absent today, consent count |
| 6 | Users table add/edit/delete | **Users** → add “Test User”; **Edit** → rename; **Delete** | Row appears, changes persist, row disappears after delete |
| 7 | Delete removes encodings + consent | Register a face, then delete that user; inspect with `python -c "import sqlite3;c=sqlite3.connect(r'instance/attendance.db');print(c.execute('select count(*) from face_encodings').fetchone(),c.execute('select count(*) from consent').fetchone())"` | Both counts are 0 for that user; audit has `user_deleted` |
| 8 | Registration, consent, encodings only | **Register** → name + consent + 5–10 frames, one person in frame | Green panel: “registered with N face encodings. No photos were saved.” No image files in the project |
| 9 | Live recognition boxes | **Live camera** → your face | Green box with your name and confidence; an unregistered face is a red `Unknown` box |
| 10 | Blink liveness required | Look at the camera **without** blinking | No attendance row is written until you blink |
| 11 | Auto Present + duplicates + notices | Blink once, then blink again / reload | First blink: “marked Present at …”. Second: “Already marked today”; still exactly one row |
| 12 | Manual mark/correct + audit | **Attendance** → manual form, choose user/date/time/status, save; change it and save again | Row method becomes `manual`; audit shows `attendance_manually_marked` then `attendance_corrected` |
| 13 | Daily/monthly reports + CSV | **Reports** → pick a date and a month | Absent users appear as `Absent`; both **Export CSV** buttons download files with correct rows |
| 14 | Responsive CSS | Resize the window below ~1000 px and below ~600 px | Nav wraps and stays usable; cards stack; tables scroll horizontally; no console errors |

---

## 11. Troubleshooting

| Symptom | Fix |
|---|---|
| `No module named 'pkg_resources'` | `python -m pip install "setuptools<81"` |
| `dlib` build errors | Do not install `face-recognition` normally; use the commands in §2 |
| Camera could not be opened | Close Teams/Zoom/browser camera tabs, or set `CAMERA_INDEX=1` |
| Blink never registers | Better lighting, face the camera, keep eyes open before blinking; check the EAR value on the Live page |
| `database is locked` on OneDrive | Exclude this folder from OneDrive sync or move `instance/` to a local path |
| Forgot the admin password | Delete `instance/attendance.db` **only if you accept losing data**, or insert a new admin hash manually |

---

## 12. Phase status

- **Phase 1** — structure, database, seeded admin, login, dashboard ✔
- **Phase 2** — webcam registration, live recognition, blink liveness, automatic attendance ✔
- **Phase 3** — users add/edit/delete, dashboard tables, manual attendance, daily/monthly reports, CSV export, responsive UI ✔

Automated checks that ship with this build (kept outside the project folder):
a 46-check audit covering all 14 requirements, 38 Phase 3 checks, 17 engine
checks, 13 camera/HTTP checks, 9 registration-route checks and 8 auth checks —
all pass on this machine. The 14-row table above is the manual pass.
