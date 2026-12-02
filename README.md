# TutorMatch – Peer Tutoring Session Booking and Student Progress Tracking

IT317 Project Development 1: **Account Feature** (Django + PostgreSQL/Supabase).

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

Optional demo data for a local database (tutors, students, sessions, logs and reviews):
```bash
python manage.py seed_demo     # log in as student_demo or tutor_demo, password TestPass123!
```

Emails print to the console by default. To send real email, set the `EMAIL_*` values shown in `.env.example`.

### Supabase
Use the values from *Project Settings → Database → Connection info* in `.env` (`DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_PORT`) and set `DB_SSLMODE=require`.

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
