# Revolyn: EV booking and battery provider platform

A local web app (customer and admin) with a multi-agent LLM assistant. Vehicle booking, battery search,
problem reports, rule questions and battery reservation work both on screen and in natural language.

## Technology
Python standard library web server, SQLite, plain HTML/CSS/JavaScript, Ollama (`qwen3.5:4b`), scrypt
password hashing, cookie sessions. No pip packages, no paid API, no CDN. Leaflet 1.9.4 is included in `static/vendor`; map images come from OpenStreetMap and need internet.

## Setup and run (PowerShell)
1. Install Python 3.10+ and [Ollama](https://ollama.com).
2. `ollama pull qwen3.5:4b` (Ollama runs in the background after installation; otherwise `ollama serve`).
3. `python -m app.server`
4. Open http://localhost:8000

The first run creates and seeds `ev.db`. To reset, or after upgrading from an older version, delete `ev.db`.
Another model: `$env:OLLAMA_MODEL="name"`. See `.env.example` for settings (set as environment variables).
If Ollama is not running, the assistant says so and every other page still works.

## Demo accounts (fictional)
| User | Password | Role |
|---|---|---|
| asha, ravi | demo123 | customer with no history |
| meena | demo123 | customer with bookings and complaints |
| admin | admin123 | administrator |

PINs: 641001 and 641002 served with providers, 638001 served without a provider, 600001 not served.

## Tests
    python -m unittest -v
22 tests. They do not need Ollama; agent tests use a scripted model.

## Architecture
![Architecture](docs/architecture.png)

The browser calls a JSON API. Screens and agents call the same functions in `app/services.py`.
The model never runs SQL and has no tool that saves.

| File | Responsibility |
|---|---|
| `app/server.py` | API, sessions, role checks, static files |
| `app/accounts.py` | Registration, sign-in, profile |
| `app/services.py` | Booking, battery, complaint and rule logic |
| `app/admin.py` | Admin management and counts |
| `app/agents.py` | Supervisor, four agents, tools, confirmation |
| `app/db.py` | Schema and sample data |
| `static/` | Customer pages (`app.js`), admin pages (`admin.js`), styles |

**Confirmation:** a prepare step stores a pending action. The Confirm button, or a short "yes" checked by
code, saves it inside `BEGIN IMMEDIATE` after rechecking availability. Repeating it returns the same ID.

**Tools:** `search_vehicles`, `get_vehicle_details`, `prepare_vehicle`, `search_providers` (also battery
inventory and free units), `prepare_battery`, `prepare_complaint` (verifies user and vehicle),
`get_rules`, `get_my_records`, `cancel_action`, `handoff`. Availability is checked inside prepare and
again at confirmation; creating a record is done by code, not by a model tool.

## Database
![ER diagram](docs/er-diagram.png)

Ten entities plus `pending_actions` and `chat_messages`. Time zone Asia/Kolkata; currency INR.
A battery row represents several identical units; free units = total minus overlapping reservations.
Vehicle slots are created when a booking is confirmed; an admin can add blocked slots.

## Time, suggestions and map
- Times are shown and picked in 12-hour AM/PM; the database keeps 24-hour `HH:MM` in IST.
- The assistant shows suggested prompts; **New chat** clears details and any unconfirmed action.
- **Nearby locations** uses browser location (only when you open or refresh the map) or a PIN code. `POST /api/nearby`
  returns records ordered by straight-line distance. `latitude` and `longitude` were added to vehicles and providers;
  an older `ev.db` is upgraded on start. All service coordinates are fictional. The public OpenStreetMap tile server
  is for light use only and has no guarantee; a production app needs its own tile provider.

## Emergency assistance and community batteries
- **Emergency support:** call link (set `$env:SUPPORT_PHONE`), breakdown report with location and photo, ticket messages (5 s polling), status set by admins.
- **Community batteries:** a user registers a spare scooter battery, an admin verifies it, riders within the radius can request it.
  Accept, confirm (`EBR-` ID), handover by both sides, return, payment mark, feedback, cancel and dispute.
  Only one request can hold a battery (database unique index). Phones appear only after the rider confirms.
- Support agents are admin accounts. There is no community sample data: register and verify a battery to demo it.
  Car batteries cannot be exchanged. Payments happen outside the app; there is no push or SMS notification.

## Walkthrough
1. Book a vehicle: search, select, review, confirm. In chat: "I need a scooter in 641001 tomorrow".
2. Find a battery: search 641001, then 638001 and 600001.
3. Report a problem: review, Edit or Confirm, then track under My complaints.
4. Rules: search the list, or ask "What is the speed limit?" and "Can I carry pets?".
5. Reserve a battery: set date and time, Reserve, confirm; free units drop.
6. Admin: update a complaint or a rule, block a slot, edit stock.

## Limitations
- Replies are slow on a laptop without a strong graphics card; a small model can misroute or word things oddly.
- The check that the user gave a PIN, date and time is a text pattern, so unusual wording may be asked again.
- Sessions are in memory. No password reset, rate limiting or HTTPS.
- Customers cannot cancel a saved booking. No payments or hosting. Laptop location can be inaccurate, and distances are straight-line, not road distance.
