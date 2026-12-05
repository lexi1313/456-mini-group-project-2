# JABA Inventory Tracker — CS456 Mini Group Project 2

**Team JABA:** Alexa Tchakar, Adrian Mancinas Ponce, Braden Hollis, Jackson Reed

A small Flask web app with secure server-side sessions, role-based access control,
per-item ownership checks, and login rate limiting. Users track their own inventory
items; admins can view and manage any item and review the security audit log.

## Quick start

```bash
docker compose up --build
```

Open **http://localhost:8000** and sign in with a pre-seeded account:

| Username | Password        | Role |
|----------|-----------------|------|
| `user1`  | `Password123!`  | Standard user |
| `user2`  | `Password123!`  | Standard user |
| `admin`  | `AdminPass123!` | Administrator |

No Docker? Run `sh setup.sh` (macOS/Linux) or `powershell -ExecutionPolicy Bypass -File .\setup.ps1` (Windows). Full details below.

- **Local URL:** **http://localhost:8000**
- **Specifications document (Part 1 PDF):** [`docs/CS456mp2.1-JABA-Specifications.pdf`](docs/CS456mp2.1-JABA-Specifications.pdf)
- **Security design notes:** [`docs/security-contract.md`](docs/security-contract.md)

---

## Pre-seeded test accounts

The accounts above, plus sample inventory items, are created automatically the
first time the app starts with an empty database. No manual step is needed.

| Role              | Username | Password        | Seeded items |
|-------------------|----------|-----------------|--------------|
| Standard user     | `user1`  | `Password123!`  | 3 (item IDs 1–3) |
| Standard user     | `user2`  | `Password123!`  | 3 (item IDs 4–6) |
| Administrator     | `admin`  | `AdminPass123!` | 1 (item ID 7) |
| Anonymous visitor | (not signed in) | n/a      | n/a |

The seeder is **idempotent**: it only runs when the `users` table is empty, so
restarting never duplicates accounts or overwrites changes made while testing.
To start over with fresh seed data, see [Resetting the database](#resetting-the-database).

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

**Requires:** Python 3.9 or newer. No database server is needed; SQLite is built in.

**macOS / Linux:**

```bash
sh setup.sh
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
| `user1` | Visit `/items/4` (one of user2's items) | **HTTP 403**, logged with user ID and UTC timestamp |
| `user1` | Edit or delete your own item | Allowed |
| `user1` | Visit `/admin/` | **HTTP 403** |
| `admin` | Visit, edit, or delete any `/items/<id>` | Allowed |
| `admin` | Open **Admin Panel** (`/admin/`) | All users' items and the security audit log |
| Anyone | Enter a wrong password 5 times within 5 minutes | **HTTP 429** for further login attempts from that IP |
| Any user | Log out, then reuse the old session cookie | Rejected, redirected to `/login` |
| Any user | Stay idle for 15 minutes, then make a request | Session cleared, redirected to `/login` |

## Routes

| Method | Path | Access |
|--------|------|--------|
| GET | `/` | Everyone |
| GET/POST | `/login` | Everyone (session ID regenerated on login; rate limited per IP) |
| POST | `/logout` | Authenticated |
| GET | `/dashboard` | Authenticated (own items only) |
| POST | `/items` | Authenticated (item is always owned by the session user) |
| GET | `/items/<id>` | Owner or admin |
| GET/POST | `/items/<id>/edit` | Owner or admin |
| POST | `/items/<id>/delete` | Owner or admin |
| GET | `/admin/` | Admin only |
| POST | `/admin/items/<id>/delete` | Admin only |

All state-changing forms require a CSRF token.

## Security requirements: where they are enforced

| Req | Summary | Enforced in |
|-----|---------|-------------|
| R1 | Non-admins can only view, modify, or delete their own records | `can_access_item` / `require_item_access` in `app/auth.py`, called by every item route in `app/routes.py` |
| R2 | Admins can manage any record, but must still authenticate | `@admin_required` wraps `@login_required`; `can_access_item` checks role only after the session is validated |
| R3 | Denied attempts are logged with user ID and timestamp | `log_denied_access` in `app/auth.py` (writes the `audit_logs` table and the app log; visible in the Admin Panel) |
| R4 | Endpoints without an auth check are denied | `@login_required` / `@admin_required` decorators in `app/auth.py` |
| R5 | Session invalidated on logout or after 15 minutes idle | `logout` in `app/auth.py`; `enforce_idle_timeout` in `app/__init__.py`; `PERMANENT_SESSION_LIFETIME` in `app/config.py` |
| QAS 2 | Session fixation: new 256-bit session ID on login | `login` calls `session_interface.regenerate`; `SESSION_ID_LENGTH = 32` bytes, `HttpOnly`, `SameSite=Lax` in `app/config.py` |
| Rate limit | HTTP 429 after 5 failed logins in 5 minutes per IP | `_recent_failed_attempts` / `LoginAttempt` in `app/auth.py` and `app/models.py` |

Sessions are stored server-side in the SQLite database (`server_sessions` table) via
Flask-Session; the browser cookie (`jaba_session`) holds only the random session ID.

---

## Configuration (optional)

Everything works with the defaults. Available environment variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `SECRET_KEY` | random per start | Signing key. If unset, a new random key is generated on each start (signs everyone out on restart). |
| `DATABASE_URL` | `sqlite:///inventory.db` (in `instance/`) | SQLAlchemy database URL |
| `SEED_ON_STARTUP` | `1` | Set to `0` to turn off auto-seeding |
| `SEED_USER1_PASSWORD`, `SEED_USER2_PASSWORD`, `SEED_ADMIN_PASSWORD` | see table above | Override seed passwords (only applied when seeding an empty DB) |
| `SESSION_COOKIE_SECURE` | `0` | Set to `1` when serving over HTTPS |

For Docker, put overrides in a `.env` file next to `docker-compose.yml` (already in `.gitignore`).

You can also run the seeder by hand: `flask --app run seed`

## Resetting the database

- **Docker:** `docker compose down -v` (removes the data volume), then `docker compose up --build`
- **No Docker:** stop the app, delete `instance/inventory.db`, then start it again

## Running the tests

```bash
# inside the virtual environment from Option B
python -m unittest discover -s tests -v
```

Covers IDOR protection (403 + audit log), anonymous redirects, CSRF-protected forms,
input validation, XSS escaping, admin access, login rate limiting, and the idempotent seeder.

## Project layout

```
app/
  __init__.py      app factory, idle-timeout middleware, error pages, startup seeding
  auth.py          login/logout, session regeneration, rate limiting, authz helpers, audit logging
  routes.py        inventory + admin routes (all ownership/role checked)
  models.py        User, InventoryItem, AuditLog, LoginAttempt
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

---

## Application supports:
* A one-command or clearly scripted local setup (e.g., docker-compose up or setup.sh +
README.md) and pre-seeded credentials for your test accounts.
* Cross-Platform Portability (Important for Part 2): Your teammates and the Part 2 auditing team
may run Windows, macOS (including Apple Silicon/ARM), or Linux. Do not rely on OS-specific
paths, platform-locked binaries, or undocumented local database services. Ensure your setup
works across operating systems (e.g., using Docker with multi-arch images, a Python venv +
requirements.txt with SQLite, or Node.js) and clearly list the exact local URL/port (e.g.,
http://localhost:8000) and pre-seeded test credentials (user1, user2, and admin) in README.md.
* Server-Side Session Management: Issuing high-entropy session identifiers upon session
creation, maintaining server-side session state (e.g., database or in-memory store), and validating
session tokens on subsequent requests.
* Three Distinct User Roles/States:
  * An unauthenticated (anonymous) visitor.
  * An authenticated standard user authorized to access/modify only their own resources.
  * An authenticated administrator authorized to conduct protected operations.
* At least two protected operations (e.g., viewing private profile/records and updating/deleting a
resource) enforced via session-linked authorization.

## Reflection: How AI Was Used
* **Braden:** Used Gemini 4 Hydrogen to build inventory/IDOR features, fixed auth rate-limiting/logging, wrote security tests, review code. Also used Gemini 4 Neon to double-check our QAS and Requirements for grammar and comprehensiveness.
* **Alexa:** Used OpenAI Codex to integrate shared Flask implementation and build the initial app foundation/skeleton. This includes user and inventory models, server sessions, authentication helper methods, login/logout behaviour, all while sticking to our security requirements. Grammarly was used for the team PDF to check grammar. 
* **Jackson:** Used Claude (Anthropic) to build the idempotent database seeder that auto-creates user1, user2, and admin with sample inventory items, the cross-platform setup (Dockerfile, docker-compose.yml, setup.sh, setup.ps1), and the README run instructions with pre-seeded credentials. Also used it to integrate those changes with the team's latest admin and rate-limiting code without overwriting it, and to troubleshoot Git. I verified everything by running the unit tests and testing logins, access controls, and seeding manually.
* **Adrian:** Used Gemini Neon model to build the admin functionality and html file, implemented the failed log in counter checker, and fixed any mistakes that could have caused issues for other users.
