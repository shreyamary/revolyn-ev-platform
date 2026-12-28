# Revolyn: EV booking and battery provider platform

A local web app for customers and administrators, with a multi-agent LLM assistant. Every workflow works
both on screen and in natural language, using one SQLite database.

Runs locally and free: Python standard library, SQLite, plain HTML/CSS/JavaScript and Ollama
(`qwen3.5:4b`). No pip packages, no paid API, no API key.

## Features
| Workflow | On screen | In chat |
|---|---|---|
| Book a vehicle | Search by PIN, date and time | "I need a scooter in 641001 tomorrow from 5 to 6 pm" |
| Find a battery provider | Search by PIN code | "Find a battery provider in 638001" |
| Report a problem | Form, then My complaints | "Report a problem with TN38-EV-0007" |
| Ask about rules | Searchable rule list | "What is the speed limit?" |
| Reserve a battery | Pick time, review, confirm | "Reserve a battery in 641001 tomorrow 5 to 6 pm" |

Extras beyond the core task: admin app with weekly, monthly and yearly graphs, nearby-locations map,
emergency support, and community spare-battery exchange.

## Architecture
![Architecture](docs/architecture.png)

The model understands the request and chooses the agent and tool. Application code validates, checks
permissions and saves. **The model never runs SQL and has no tool that saves.**

## Quick start (Windows PowerShell)
1. Install Python 3.10+ and [Ollama](https://ollama.com).
2. `ollama pull qwen3.5:4b`
3. `python setup_db.py` creates `ev.db` with sample data (the server also does this on first run).
4. `python -m app.server`
5. Open http://localhost:8000

To start again with fresh data, stop the server and run `python setup_db.py --reset`.
If Ollama is not running, the assistant says so and every other page still works.

Settings are environment variables, listed in [.env.example](.env.example). The file is an example and is
not loaded automatically; set a value like this: `$env:OLLAMA_MODEL="name"`.

## Demo accounts (fictional)
| User | Password | Role | Phone | PIN |
|---|---|---|---|---|
| asha | demo123 | customer, no history | 9000000001 | 641001 |
| ravi | demo123 | customer, no history | 9000000002 | 641001 |
| meena | demo123 | customer with bookings and complaints | 9000000003 | 641002 |
| admin | admin123 | administrator and support agent | 9000000009 | 641001 |

PINs: 641001 and 641002 are served with providers, 638001 is served without a provider, 600001 is not served.
A complaint is accepted only if the phone and PIN code match the signed-in account.

## Documentation
| Document | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Components, agents, tools, confirmation, duplicate prevention, security |
| [Database](docs/DATABASE.md) | ER diagrams and every table and column |
| [API](docs/API.md) | All endpoints |
| [Walkthrough](docs/WALKTHROUGH.md) | The five workflows and the extras, step by step |
| [Testing](docs/TESTING.md) | Automated tests, manual checks and what is not covered |

## Project structure
    app/        server, agents, business logic, database
    static/     customer and admin screens (Leaflet is in static/vendor)
    tests/      30 automated tests
    docs/       documentation and diagrams
    setup_db.py creates or resets the database

## Tests
    python -m unittest -v

30 tests. They do not need Ollama, because agent tests use a scripted model.

## Limitations
- Replies are slow on a laptop without a strong graphics card. A small model can misroute or word things oddly.
- The check that the user gave a PIN code, date and time is a text pattern, so unusual wording may be asked again.
- The safety reply is triggered by keywords such as "accident" or "fire", even inside a general question.
- A user can make a second identical battery reservation (if units are free) or complaint as a new, separately confirmed action.
- Customers cannot cancel a saved vehicle booking or battery reservation.
- Sessions are kept in memory. No password reset, rate limiting or HTTPS. Not prepared for production hosting.
- No payments. Distances are straight-line, sample coordinates are fictional, and map images need internet.

## Credits
[Leaflet](https://leafletjs.com) 1.9.4 ([licence](static/vendor/LEAFLET-LICENSE)). Map data © OpenStreetMap contributors.
The public OpenStreetMap tile server is for light use only.
