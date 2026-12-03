# JABA Inventory Tracker — CS456 Mini Group Project 2

**Team JABA:** Alexa Tchakar, Adrian Mancinas Ponce, Braden Hollis, Jackson Reed

A small Flask web app with secure server-side sessions, role-based access control,
and per-item ownership checks. Users track their own inventory items. Admins can
view and manage any item.

- **Local URL:** **http://localhost:8000**
- **Specifications document (Part 1 PDF):** [`docs/CS456mp2.1-JABA-Specifications.pdf`](docs/CS456mp2.1-JABA-Specifications.pdf)
- **Security design notes:** [`docs/security-contract.md`](docs/security-contract.md)

---

## Pre-seeded test credentials

The app creates these accounts and some sample inventory items automatically the
first time it starts with an empty database. No manual step is needed.

| Role                     | Username | Password        | Seeded items |
|--------------------------|----------|-----------------|--------------|
| Standard user            | `user1`  | `Password123!`  | 3 |
| Standard user            | `user2`  | `Password123!`  | 3 |
| Administrator            | `admin`  | `AdminPass123!` | 1 |
| Anonymous visitor        | (not signed in) | n/a      | n/a |

The seeder is **idempotent**. It only runs when the `users` table is empty, so
restarting the app never duplicates accounts or overwrites changes you made while
testing. To start over with fresh seed data, reset the database (see
[Resetting the database](#resetting-the-database)).

---

## Option A: Docker (recommended, one command)

Works on Windows, macOS (Intel and Apple Silicon), and Linux. The image is built
from the official multi-arch `python:3.12-slim` image.

**Requires:** [Docker Desktop](https://www.docker.com/products/docker-desktop/)
(or Docker Engine with the Compose plugin) installed and running.

```bash
git clone https://github.com/lexi1313/456-mini-group-project-2.git
cd 456-mini-group-project-2
docker compose up --build
```

Then open **http://localhost:8000** and sign in with one of the accounts above.

- Stop: `Ctrl+C`, or `docker compose down` if you ran it with `-d`.
- Run in the background: `docker compose up --build -d`
- View logs, including denied-access security events: `docker compose logs -f`
- Older Docker installs use `docker-compose` (with a hyphen) instead of `docker compose`.

## Option B: No Docker (Python virtual environment + SQLite)

**Requires:** Python 3.10 or newer. No database server is needed; SQLite is built in.

**macOS / Linux:**

```bash
./setup.sh
```

**Windows (PowerShell):**

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Each script creates a `.venv`, installs `requirements.txt`, and starts the app
on **http://localhost:8000**. Run the same script again to start the app later.

<details>
<summary>Manual steps (if you'd rather not use the scripts)</summary>

```bash
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python run.py
```

</details>

---

## What to try

| As | Action | Expected |
|----|--------|----------|
| Anonymous | Visit http://localhost:8000/dashboard | Redirect to `/login` (attempt is logged) |
| `user1` | Open **Dashboard** | Only user1's items are listed |
| `user1` | Visit `/items/<id>` for one of user2's items (e.g. `/items/4`) | **HTTP 403**, logged with user ID and UTC timestamp |
| `user1` | Edit or delete your own item | Allowed |
| `admin` | Visit, edit, or delete any `/items/<id>` | Allowed |
| Any user | Log out, then reuse the old session cookie | Rejected, redirected to `/login` |
| Any user | Stay idle for 15 minutes, then make a request | Session cleared, redirected to `/login` |

Seed item IDs on a fresh database: `user1` owns items 1–3, `user2` owns 4–6, `admin` owns 7.

## Routes

| Method | Path | Access |
|--------|------|--------|
| GET | `/` | Everyone |
| GET/POST | `/login` | Everyone (session ID is regenerated on successful login) |
| POST | `/logout` | Authenticated |
| GET | `/dashboard` | Authenticated (own items only) |
| POST | `/items` | Authenticated (item is always owned by the session user) |
| GET | `/items/<id>` | Owner or admin |
| GET/POST | `/items/<id>/edit` | Owner or admin |
| POST | `/items/<id>/delete` | Owner or admin |

All state-changing forms require a CSRF token.

## Security requirements: where they are enforced

| Req | Summary | Enforced in |
|-----|---------|-------------|
| R1 | Non-admins can only view, modify, or delete their own records | `can_access_item` / `require_item_access` in `app/auth.py`, called by every route in `app/routes.py` |
| R2 | Admins can manage any record, but must still authenticate | `can_access_item` checks role only after `@login_required` has validated the session |
| R3 | Denied attempts are logged with user ID and timestamp | `log_denied_access` in `app/auth.py` (writes the `audit_logs` table and the app log) |
| R4 | Endpoints without an auth check are denied | `@login_required` / `@admin_required` decorators in `app/auth.py` |
| R5 | Session invalidated on logout or after 15 minutes idle | `logout` in `app/auth.py`; `enforce_idle_timeout` in `app/__init__.py`; `PERMANENT_SESSION_LIFETIME` in `app/config.py` |
| QAS 2 | Session fixation: new 256-bit session ID on login | `login` calls `session_interface.regenerate`; `SESSION_ID_LENGTH = 32` bytes, `HttpOnly`, `SameSite=Lax` in `app/config.py` |

Sessions are stored server-side in the SQLite database (`server_sessions` table) through Flask-Session.
The browser cookie (`jaba_session`) holds only the random session ID.

---

## Configuration (optional)

Everything works with the defaults. These environment variables are available:

| Variable | Default | Purpose |
|----------|---------|---------|
| `SECRET_KEY` | random per start | Signing key. If it's unset, a new random key is generated on each start, which signs everyone out on restart. |
| `DATABASE_URL` | `sqlite:///inventory.db` (stored in `instance/`) | SQLAlchemy database URL |
| `SEED_ON_STARTUP` | `1` | Set to `0` to turn off auto-seeding |
| `SEED_USER1_PASSWORD`, `SEED_USER2_PASSWORD`, `SEED_ADMIN_PASSWORD` | see table above | Override seed passwords (only applied when seeding an empty DB) |
| `SESSION_COOKIE_SECURE` | `0` | Set to `1` when serving over HTTPS |

For Docker, put overrides in a `.env` file next to `docker-compose.yml`. It's already in `.gitignore`.

You can also run the seeder by hand: `flask --app run seed`

## Resetting the database

- **Docker:** `docker compose down -v` (removes the data volume), then `docker compose up --build`
- **No Docker:** stop the app, delete `instance/inventory.db`, then start it again

## Running the tests

```bash
# inside the virtual environment from Option B
python -m unittest discover -s tests -v
```

The tests cover IDOR protection (403 + audit log), anonymous redirects, CSRF-protected
forms, input validation, XSS escaping, admin access, and the idempotent seeder.

## Project layout

```
app/
  __init__.py      app factory, idle-timeout middleware, startup seeding
  auth.py          login/logout, session regeneration, authz helpers, audit logging
  routes.py        inventory routes (all ownership-checked)
  models.py        User, InventoryItem, AuditLog
  seed.py          idempotent seeder + `flask seed` command
  config.py        session/cookie/security settings
  templates/
docs/
  CS456mp2.1-JABA-Specifications.pdf   Part 1 specifications (QAS + requirements)
  security-contract.md
tests/
Dockerfile, docker-compose.yml         one-command setup
setup.sh, setup.ps1                    no-Docker setup (macOS/Linux, Windows)
run.py                                 entry point (port 8000)
```
