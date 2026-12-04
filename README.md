# TutorMatch – Peer Tutoring Session Booking and Student Progress Tracking

IT317 project (Django + PostgreSQL/Supabase), deployed on Render.

## Live demo
- **Deployment link:** https://tutormatch-jfak.onrender.com *(free hosting sleeps when idle; the first load can take up to a minute)*
- **Repository:** https://github.com/Zarczx/TutorMatch-Arcenal-JohnMichael-G1
- **Final SRS:** [docs/TutorMatch-Arcenal-JohnMichael-G1-SRS.pdf](docs/TutorMatch-Arcenal-JohnMichael-G1-SRS.pdf)

### Test accounts (test passwords only)
| Role | Username | Password |
|------|----------|----------|
| Student | `student_demo` | `TestPass123!` |
| Tutor | `tutor_demo` | `TestPass123!` |

You can log in with the username or the email. Other sample users (`ana_lim`, `ben_tan`, `lea_cruz`, `juan_dc`, `rina_g`) use the same password. The demo data includes tutors with subjects and weekly availability, pending, confirmed and completed bookings, session logs, reviews and notifications.

## Features
- Registration with validation (required fields, valid and unique email, unique username, matching passwords) and hashed passwords
- Login (username or email) and logout (POST), with clear success and error messages
- `@login_required` protection; logged-out users are sent to the login page
- Two roles, **Student** and **Tutor**, each with its own dashboard; opening the other role's URL returns a 403 page
- Profile view and edit (name, email, contact number, bio, photo; tutors also set subjects and rate). Users can only see and edit their own profile
- Landing page with a 3D hero, a pinned horizontal "how it works" section and scroll reveals, linking to registration by role (`/register/?role=tutor`)
- Tutor search by subject, keyword, day, maximum rate and minimum rating, sorted by rating, rate, sessions or name (F-04)
- Public tutor profiles with subjects, weekly availability, rating breakdown and reviews
- Weekly availability slots for tutors; booking requests must fit inside a slot when the tutor has set any (F-03)
- Booking workflow: request, confirm or decline, cancel, complete (F-05)
- Session logs: topics covered and understanding before and after, 1 to 10 (F-06)
- Ratings and reviews from 1 to 5 for completed sessions, one per booking (F-07)
- Dashboards and reports: student progress report, tutor performance, sessions per subject (F-08)
- Notifications in the app and by email for requests, replies, cancellations, completions, logs and reviews (F-09)

## Setup
```bash
python -m venv venv
venv\Scripts\activate          # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env         # macOS/Linux: cp .env.example .env  – then edit the values
```
Create the database (local PostgreSQL), then:
```bash
createdb tutormatch            # or create it in pgAdmin
python manage.py migrate
python manage.py createsuperuser   # optional, for /admin/
python manage.py runserver
```
Open http://127.0.0.1:8000/

Optional demo data (tutors, students, sessions, logs and reviews; the deployed site runs this in `build.sh`):
```bash
python manage.py seed_demo     # log in as student_demo or tutor_demo, password TestPass123!
```

Emails print to the console by default. To send real email, set the `EMAIL_*` values shown in `.env.example`.

### Supabase
Use the values from *Project Settings → Database → Connection info* in `.env` (`DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_PORT`) and set `DB_SSLMODE=require`.

## Deployment (Render + Supabase)
Production setup:
- **App server:** gunicorn (`gunicorn tutormatch.wsgi:application`), not `runserver`
- **Database:** Supabase PostgreSQL, given to Django as one `DATABASE_URL` environment variable (read with `dj-database-url`, SSL required)
- **Static files:** WhiteNoise serves the output of `collectstatic` (compressed, hashed file names)
- **Settings:** `DEBUG=False`; `SECRET_KEY` and `DATABASE_URL` are environment variables on Render, never in the code. `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` include the Render domain automatically (from `RENDER_EXTERNAL_HOSTNAME`); extra domains can be added with the `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` variables
- **HTTPS:** HTTP redirects to HTTPS, secure session and CSRF cookies, HSTS. `python manage.py check --deploy` reports no issues
- **Errors:** with `DEBUG=False` invalid URLs show the custom `404.html` page
- **Build:** `build.sh` installs requirements, runs `collectstatic`, applies all migrations to Supabase and runs `seed_demo` (safe to repeat) so the test accounts always exist
- **Blueprint:** `render.yaml` describes the web service (Python 3.13, free plan, deploys from `main`)

Steps followed:
1. **Supabase:** create a project → *Connect* → copy the **Session pooler** connection string (port 5432; it works over IPv4, which Render's free plan needs) and put the database password in it.
2. **Render:** *New → Web Service* → connect the GitHub repository → branch `main`, runtime **Python 3**, build command `./build.sh`, start command `gunicorn tutormatch.wsgi:application`, instance type **Free**. (Or *New → Blueprint* and pick this repository to use `render.yaml`.)
3. **Environment variables** on Render: `SECRET_KEY` (a long random value), `DATABASE_URL` (the Supabase string), `DEBUG=False`, `PYTHON_VERSION=3.13.5`.
4. Deploy. The build log shows `collectstatic`, the migrations and "Demo data ready".
5. Check in a private window: the site opens over HTTPS, static files load, `/some-bad-url/` shows the custom 404 page, and both test accounts can log in and use the booking feature.
6. Later changes: merge into `develop`, then open a pull request from `develop` into `main`. Render redeploys automatically when `main` changes.

## Tests
```bash
python manage.py test            # run all tests
python manage.py test bookings   # booking core feature only
python manage.py test accounts   # accounts/standard features only
python manage.py test directory  # availability, search filters, tutor profiles
```
(Tests create their own temporary database, so your PostgreSQL user needs permission to create databases.)

## Structure
```
tutormatch/   settings, urls
accounts/     custom User (role, phone, bio, photo...), forms, views, role decorator, tests
directory/    subjects, availability slots, tutor search and public profiles
bookings/     bookings, session logs, reviews, notifications, reports
templates/    landing, auth pages, dashboards, directory, bookings
static/       css (app.css, landing.css), js (app.js, landing.js), owl mascot images
```

## Git checklist
- Repo name: `TutorMatch-Lastname-Firstname-Section`, set to **Public**
- `.env`, `venv/` and `__pycache__/` are already in `.gitignore`; only `.env.example` is committed
- Commit in small steps, e.g. project setup, User model, register, login/logout, role dashboards, profile, landing page, tests
