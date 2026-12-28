# Architecture

## 1. Components
```mermaid
flowchart TB
  subgraph Browser
    CU["Customer screens<br/>app.js, map.js, emergency.js"]
    AD["Admin screens<br/>admin.js"]
  end
  subgraph Server["Python server, 127.0.0.1:8000"]
    API["server.py<br/>API, sessions, role checks"]
    AG["agents.py<br/>supervisor, 5 agents, confirmation"]
    BL["Business logic<br/>services, accounts, admin,<br/>emergency, nearby"]
  end
  LLM["Ollama<br/>qwen3.5:4b"]
  DB[("SQLite<br/>ev.db")]
  OSM["OpenStreetMap tiles"]
  CU -->|JSON| API
  AD -->|JSON| API
  CU -.->|map images| OSM
  API -->|chat| AG
  API -->|screen actions| BL
  AG <-->|messages and tool calls| LLM
  AG -->|tools| BL
  BL -->|parameterised SQL| DB
  AG -->|chat history| DB
```

Screens and agents call the same functions, so both follow the same rules.

| File | Responsibility |
|---|---|
| `app/server.py` | API routes, sessions, role checks, static files |
| `app/accounts.py` | Registration, sign-in, profile |
| `app/services.py` | Vehicle, battery, complaint and rule logic; prepare and confirm |
| `app/emergency.py` | Support tickets, community batteries, requests, audit log |
| `app/admin.py` | Admin create and update, counts and graphs |
| `app/nearby.py` | Distance and nearby places |
| `app/agents.py` | Supervisor, specialist agents, tools, chat rules |
| `app/db.py` | Schema, password hashing, sample data |

## 2. How one chat message is handled
```mermaid
flowchart TD
  M["User message"] --> Y{"Short 'yes' replying<br/>to a summary?"}
  Y -->|yes| C["Code confirms and saves"]
  Y -->|no| D{"Danger word?"}
  D -->|yes| S["Fixed safety reply, no model"]
  D -->|no| R["Supervisor: model picks an agent"]
  R --> A["Agent: model picks a tool"]
  A --> CHK{"Needed PIN, date, time<br/>given by the user?"}
  CHK -->|no| Q["Ask for the missing detail"]
  CHK -->|yes| T["Code runs the tool"]
  T -->|result| A
  T -->|handoff| R
  T -->|prepare tool| P["Show stored summary and ask to confirm"]
  A -->|no more tools| F["Reply"]
```

Limits: 3 handoffs, 6 tool steps per agent, last 12 messages of history, 180 second model timeout.
History restarts after sign-in, a confirmed save, or **New chat**.

## 3. Agents and tools
| Agent | Handles | Tools |
|---|---|---|
| Supervisor | Routing | `route` |
| vehicle | Vehicle booking | `search_vehicles`, `get_vehicle_details`, `prepare_vehicle`, `get_my_records`, `cancel_action`, `handoff` |
| battery | Providers and reservations | `search_providers`, `prepare_battery`, `get_my_records`, `cancel_action`, `handoff` |
| complaint | Problem reports | `prepare_complaint`, `get_my_records`, `cancel_action`, `handoff` |
| rules | Policy questions | `get_rules`, `handoff` |
| emergency | Stranded riders | `prepare_support`, `find_community_batteries`, `prepare_battery_request`, `get_my_support`, `cancel_action`, `handoff` |

The agents are written directly in Python with Ollama tool calling. No agent framework is used.

## 4. How the assistant reads and writes data
- **Read:** a tool calls a Python function, which runs a fixed, parameterised query. The result goes back to the model as JSON.
- **Write:** a `prepare_*` tool only validates and stores a row in `pending_actions`. Saving happens when the
  user presses Confirm or replies with a short "yes", which is checked by code.
- The user ID always comes from the session, never from the model or the request body.
- Rules are read from the database on every rules question, so an admin's edit applies at once.

```mermaid
sequenceDiagram
  actor U as User
  participant S as Server
  participant M as Model
  participant L as Business logic
  participant D as SQLite
  U->>S: Book a scooter, 641001, tomorrow 5 to 6 pm
  S->>M: message and tool definitions
  M-->>S: search_vehicles
  S->>L: check and search
  L->>D: SELECT free vehicles
  L-->>M: list of vehicles
  U->>S: The City Scooter
  S->>M: message and history
  M-->>S: prepare_vehicle
  S->>L: validate
  L->>D: INSERT pending_actions
  S-->>U: Summary. Nothing is saved yet
  U->>S: yes
  S->>L: confirm, without the model
  L->>D: BEGIN IMMEDIATE, check again, insert, COMMIT
  S-->>U: Confirmed, ID VB-....
```

## 5. Duplicate and conflict prevention
| Risk | Protection |
|---|---|
| Confirm pressed or "yes" sent twice | The pending action is marked done; the same ID is returned and no row is added |
| Two users take the same slot or last unit | `BEGIN IMMEDIATE` allows one writer, and availability is checked again inside it |
| Old or unrelated "yes" | It confirms only directly after the summary; a pending action expires after 10 minutes |
| New choice while one is pending | The older pending action is cancelled |
| Two requests hold one community battery | A partial unique index in the database |
| Model invents a date or time | Code asks for it if the user never typed one |

## 6. Security
- Passwords are hashed with scrypt and a random salt.
- Session cookie is HttpOnly and SameSite=Strict; sessions last 8 hours.
- Admin endpoints check the role on the server.
- The server listens only on 127.0.0.1. POST requests must be JSON and have a size limit.
- Users see only their own records. Support photos are visible to their owner and admins.
- Phone numbers in a community exchange are shown only after the customer confirms.

See the limitations in the [README](../README.md#limitations).

## 7. Time and money
Time zone Asia/Kolkata. Stored as 24-hour `HH:MM`, shown as 12-hour AM/PM. Bookings are between 8 AM and 8 PM
on one day. Currency is INR.
