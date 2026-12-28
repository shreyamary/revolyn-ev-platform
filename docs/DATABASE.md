# Database

SQLite, one file (`ev.db`), created by `app/db.py` and `app/emergency.py`. Foreign keys are switched on.
In the diagrams a solid line is a declared foreign key and a dashed line is a link kept by application code.

## Core entities
The ten logical entities of the task.

```mermaid
erDiagram
  pin_codes ||--o{ users : "lives in"
  pin_codes ||--o{ vehicles : "located in"
  pin_codes ||--o{ battery_providers : "located in"
  users ||--o{ vehicle_bookings : makes
  vehicles ||--o{ vehicle_slots : has
  vehicles ||--o{ vehicle_bookings : "booked as"
  vehicle_slots ||--o| vehicle_bookings : reserved_by
  battery_providers ||--o{ batteries : stocks
  battery_providers ||..o{ battery_bookings : serves
  batteries ||--o{ battery_bookings : "reserved as"
  users ||--o{ battery_bookings : makes
  users ||--o{ complaints : raises
  vehicles ||--o{ complaints : about
  vehicle_rules {
    int id PK
    text title
    text description
    text category
    int is_active
  }
  users {
    integer id PK
    text username
    text email
    text phone
    text password_hash
    text pin_code FK
    text role
  }
  pin_codes {
    text pin_code PK
    text city
    text state
    int is_serviced
  }
  vehicles {
    integer id PK
    text vehicle_number
    text name
    text type
    text pin_code FK
    text status
    real latitude
    real longitude
    real swap_voltage
  }
  vehicle_slots {
    integer id PK
    int vehicle_id FK
    text booking_date
    text start_time
    text end_time
    text status
  }
  vehicle_bookings {
    integer id PK
    int user_id FK
    int vehicle_id FK
    int slot_id FK
    text status
  }
  battery_providers {
    integer id PK
    text name
    text contact_number
    text address
    text pin_code FK
    int is_active
    real latitude
    real longitude
  }
  batteries {
    integer id PK
    int provider_id FK
    text name
    int capacity
    text capacity_unit
    real voltage
    real price
    int total_units
    text status
  }
  battery_bookings {
    integer id PK
    int user_id FK
    int battery_id FK
    int provider_id
    text booking_date
    text start_time
    text end_time
    text status
  }
  complaints {
    integer id PK
    int user_id FK
    text username
    text phone
    int vehicle_id FK
    text vehicle_number
    text pin_code
    text description
    text status
    text resolution_notes
    text created_at
  }
```

Images: [core](er-diagram.png), [emergency and supporting](er-diagram-emergency.png).

## Emergency and supporting tables
```mermaid
erDiagram
  users ||--o{ support_tickets : files
  vehicles ||--o{ support_tickets : about
  support_tickets ||--o{ support_messages : has
  support_tickets ||--o{ attachments : has
  users ||--o{ community_batteries : offers
  community_batteries ||..o{ attachments : photo
  community_batteries ||--o{ emergency_requests : "requested in"
  users ||--o{ emergency_requests : makes
  vehicles ||--o{ emergency_requests : for
  users ||--o{ notifications : receives
  users ||..o{ audit_log : acts
  users ||..o{ pending_actions : prepares
  users ||..o{ chat_messages : sends
```

## Tables

### users
Customers and administrators.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| username | TEXT | unique |
| email | TEXT |  |
| phone | TEXT |  |
| password_hash | TEXT |  |
| pin_code | TEXT | references pin_codes |
| role | TEXT | not null, default 'customer' |

### pin_codes
Areas and whether they are served.

| Column | Type | Key / rule |
|---|---|---|
| pin_code | TEXT | primary key |
| city | TEXT |  |
| state | TEXT |  |
| is_serviced | INT |  |

### vehicles
Vehicles that can be booked.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| vehicle_number | TEXT | unique |
| name | TEXT |  |
| type | TEXT |  |
| pin_code | TEXT | references pin_codes |
| status | TEXT |  |
| latitude | REAL |  |
| longitude | REAL |  |
| swap_voltage | REAL |  |

### vehicle_slots
Booked or blocked time periods.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| vehicle_id | INT | references vehicles |
| booking_date | TEXT |  |
| start_time | TEXT |  |
| end_time | TEXT |  |
| status | TEXT |  |

### vehicle_bookings
A user's vehicle booking.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT | references users |
| vehicle_id | INT | references vehicles |
| slot_id | INT | references vehicle_slots |
| status | TEXT |  |

### battery_providers
Battery shops.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| name | TEXT |  |
| contact_number | TEXT |  |
| address | TEXT |  |
| pin_code | TEXT | references pin_codes |
| is_active | INT | not null, default 1 |
| latitude | REAL |  |
| longitude | REAL |  |

### batteries
Stock; one row is several identical units.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| provider_id | INT | references battery_providers |
| name | TEXT |  |
| capacity | INT |  |
| capacity_unit | TEXT |  |
| voltage | REAL |  |
| price | REAL |  |
| total_units | INT |  |
| status | TEXT |  |

### battery_bookings
A user's battery reservation.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT | references users |
| battery_id | INT | references batteries |
| provider_id | INT |  |
| booking_date | TEXT |  |
| start_time | TEXT |  |
| end_time | TEXT |  |
| status | TEXT |  |

### complaints
Problem reports.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT | references users |
| username | TEXT |  |
| phone | TEXT |  |
| vehicle_id | INT | references vehicles |
| vehicle_number | TEXT |  |
| pin_code | TEXT |  |
| description | TEXT |  |
| status | TEXT |  |
| resolution_notes | TEXT | not null, default '' |
| created_at | TEXT | not null, default CURRENT_TIMESTAMP |

### vehicle_rules
Policies the assistant answers from.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| title | TEXT |  |
| description | TEXT |  |
| category | TEXT |  |
| is_active | INT | not null, default 1 |

### pending_actions
Prepared actions waiting for confirmation.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT |  |
| action_type | TEXT |  |
| payload | TEXT |  |
| status | TEXT |  |
| result_id | TEXT |  |
| turn | INT |  |
| expires_at | REAL |  |

### chat_messages
Chat history.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT |  |
| role | TEXT |  |
| content | TEXT |  |

### support_tickets
Emergency support requests.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT | references users |
| vehicle_id | INT | references vehicles |
| vehicle_number | TEXT |  |
| booking_ref | TEXT |  |
| category | TEXT |  |
| description | TEXT |  |
| latitude | REAL |  |
| longitude | REAL |  |
| pin_code | TEXT |  |
| contact_preference | TEXT |  |
| phone | TEXT |  |
| priority | TEXT |  |
| status | TEXT |  |
| agent_id | INT | references users |
| created_at | TEXT | default CURRENT_TIMESTAMP |
| updated_at | TEXT | default CURRENT_TIMESTAMP |

### support_messages
Messages on a ticket.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| ticket_id | INT | references support_tickets |
| sender_id | INT | references users |
| from_support | INT |  |
| body | TEXT |  |
| seen | INT | default 0 |
| created_at | TEXT | default CURRENT_TIMESTAMP |

### attachments
Uploaded photos.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| owner_id | INT | references users |
| ticket_id | INT | references support_tickets |
| battery_id | INT |  |
| mime | TEXT |  |
| data | BLOB |  |
| created_at | TEXT | default CURRENT_TIMESTAMP |

### community_batteries
Spare batteries offered by users.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT | references users |
| name | TEXT |  |
| voltage | REAL |  |
| capacity_wh | REAL |  |
| vehicle_type | TEXT |  |
| condition | TEXT |  |
| charge_percent | INT |  |
| price | REAL |  |
| deposit | REAL |  |
| handover | TEXT |  |
| radius_km | REAL |  |
| latitude | REAL |  |
| longitude | REAL |  |
| pin_code | TEXT |  |
| available | INT |  |
| verification | TEXT |  |
| created_at | TEXT | default CURRENT_TIMESTAMP |
| updated_at | TEXT | default CURRENT_TIMESTAMP |

### emergency_requests
Requests for a community battery.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| requester_id | INT | references users |
| battery_id | INT | references community_batteries |
| vehicle_id | INT | references vehicles |
| latitude | REAL |  |
| longitude | REAL |  |
| pin_code | TEXT |  |
| status | TEXT |  |
| price | REAL |  |
| deposit | REAL |  |
| handover | TEXT |  |
| eta_minutes | INT |  |
| reservation_code | TEXT |  |
| paid | INT | default 0 |
| provider_handed | INT | default 0 |
| customer_received | INT | default 0 |
| customer_returned | INT | default 0 |
| rating | INT |  |
| feedback | TEXT |  |
| dispute | TEXT | default '' |
| resolution | TEXT | default '' |
| expires_at | REAL |  |
| created_at | TEXT | default CURRENT_TIMESTAMP |
| updated_at | TEXT | default CURRENT_TIMESTAMP |

### notifications
In-app notices.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INT | references users |
| body | TEXT |  |
| seen | INT | default 0 |
| created_at | TEXT | default CURRENT_TIMESTAMP |

### audit_log
Who changed what.

| Column | Type | Key / rule |
|---|---|---|
| id | INTEGER | primary key |
| actor_id | INT |  |
| entity | TEXT |  |
| entity_id | INT |  |
| action | TEXT |  |
| created_at | TEXT | default CURRENT_TIMESTAMP |

## Indexes and constraints
- `CREATE INDEX ix_battery_booking ON battery_bookings(battery_id, booking_date)`
- `CREATE INDEX ix_complaint_user ON complaints(user_id)`
- `CREATE INDEX ix_slot ON vehicle_slots(vehicle_id, booking_date)`
- `CREATE INDEX ix_vehicle_pin ON vehicles(pin_code)`
- `CREATE UNIQUE INDEX ux_battery_held ON emergency_requests(battery_id) WHERE status IN ('accepted','confirmed','handed_over')`
- `CREATE UNIQUE INDEX ux_email ON users(lower(email))`

## Stored values
- `users.role`: customer, admin
- `vehicles.status`: available, maintenance, inactive
- `vehicle_slots.status`: booked, blocked, released
- `complaints.status`: open, in_progress, resolved
- `pending_actions.status`: pending, done, cancelled
- `support_tickets.status`: submitted, acknowledged, agent_assigned, dispatched, in_progress, resolved, cancelled
- `emergency_requests.status`: requested, accepted, confirmed, handed_over, completed, rejected, cancelled, expired
- `community_batteries.verification`: pending, verified, rejected, suspended

Free battery units = `total_units` minus confirmed bookings that overlap the requested period.

## Looking inside
Open `ev.db` with [DB Browser for SQLite](https://sqlitebrowser.org), or run:

    python -c "import sqlite3; print(sqlite3.connect('ev.db').execute('select * from vehicle_bookings').fetchall())"
