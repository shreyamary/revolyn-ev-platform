# API

Base address `http://localhost:8000`. JSON replies include `ok`, and `error` when a call fails.
Sign-in sets the `sid` cookie. POST calls need `Content-Type: application/json`.

Status codes: 400 bad input, 401 not signed in, 403 not an admin, 404 not found, 415 not JSON,
422 refused by a rule, 503 database or assistant unavailable.

## Accounts
| Method and path | Input | Purpose |
|---|---|---|
| POST `/api/register` | username, email, phone, password, confirm, pin_code | Create a customer |
| POST `/api/login` | username (or email), password | Start a session |
| POST `/api/logout` | | End the session |
| GET `/api/me` | | Signed-in user |
| POST `/api/profile` | email, phone, pin_code | Update profile |

All calls below need a session.

## Booking, providers, rules
| Method and path | Input | Purpose |
|---|---|---|
| GET `/api/vehicles` | pin_code, date, start, end | Free vehicles |
| GET `/api/vehicle` | id | Vehicle details |
| GET `/api/providers` | pin_code; optional date, start, end | Providers, batteries, free units |
| GET `/api/rules` | optional q | Active rules |
| GET `/api/records` | | Own bookings, reservations, complaints |
| POST `/api/nearby` | latitude, longitude, radius, category; or pin_code | Places on the map |

## Saving and chat
| Method and path | Input | Purpose |
|---|---|---|
| POST `/api/prepare` | kind (`vehicle`, `battery`, `complaint`, `support`, `battery_request`), data | Validate and store a pending action |
| POST `/api/confirm` | pending_id | Save it |
| POST `/api/cancel` | pending_id | Drop it |
| POST `/api/chat` | message | Talk to the assistant |
| POST `/api/chat/reset` | | New chat |

## Emergency and community batteries
| Method and path | Input | Purpose |
|---|---|---|
| GET `/api/emergency/mine` | | Own batteries, safety text, categories |
| GET `/api/emergency/tickets` | | Own tickets |
| GET `/api/emergency/ticket` | id | One ticket with messages |
| GET `/api/emergency/requests` | | Battery requests made or received |
| GET `/api/emergency/notifications` | | Unread notices |
| GET `/api/emergency/image` | id | A stored photo |
| POST `/api/emergency/search` | vehicle_number, pin_code or latitude and longitude, radius | Compatible spare batteries |
| POST `/api/emergency/message` | ticket_id, body | Send a message |
| POST `/api/emergency/cancel` | ticket_id | Cancel a ticket |
| POST `/api/emergency/attach` | data (base64 JPG or PNG under 2 MB), ticket_id or battery_id | Upload a photo |
| POST `/api/emergency/battery` | name, voltage, capacity_wh, vehicle_type, condition, charge_percent, price, deposit, handover, radius_km, location, safe | Register or edit a spare battery |
| POST `/api/emergency/available` | id, available | Switch a battery on or off |
| POST `/api/emergency/act` | id, action, data | `accept`, `reject`, `confirm`, `cancel`, `handed`, `received`, `returned`, `return_received`, `paid`, `feedback`, `dispute` |
| POST `/api/emergency/read` | | Mark notices read |

## Admin only
| Method and path | Input | Purpose |
|---|---|---|
| GET `/api/admin/stats` | | Counts, recent activity, conflicts |
| GET `/api/admin/trends` | period (`weekly`, `monthly`, `yearly`) | Graph data |
| GET `/api/admin/list` | name (`vehicles`, `slots`, `providers`, `batteries`, `complaints`, `rules`), optional q | List records |
| GET `/api/admin/reservations` | | All battery reservations |
| POST `/api/admin/save` | entity, values (with id to update) | Create or update |
| GET `/api/admin/emergency` | optional filter | Tickets, requests, batteries, audit log |
| POST `/api/admin/emergency/ticket` | id, status, agent_id | Update a ticket |
| POST `/api/admin/emergency/verify` | id, status (`verified`, `rejected`, `suspended`) | Check a battery |
| POST `/api/admin/emergency/dispute` | id, resolution | Resolve a dispute |
