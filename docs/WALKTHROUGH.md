# Walkthrough

Start the server, open http://localhost:8000 and sign in as `asha` / `demo123`.
Chat wording can differ from run to run because the model writes it.

## 1. Book a vehicle
**Screen:** Vehicles → enter 641001, a date and times → Search → choose → review → Confirm.
**Chat:** "I need a scooter in 641001 tomorrow from 5 to 6 pm" → choose a vehicle → check the summary → "yes".
**Result:** an ID such as `VB-1002`. Searching the same slot again no longer offers that vehicle.

## 2. Find a battery provider
**Screen or chat:** search PIN 641001 (providers with capacity, voltage, price and stock), then 638001
(served, no provider) and 600001 (not served).

## 3. Report a problem
**Chat:** "Report a problem with TN38-EV-0007. Phone 9000000001, PIN 641001. The brake is loose." → "yes".
**Result:** an ID such as `CP-1003` with status open. It appears under My complaints.
Phone and PIN code must match the account.

## 4. Ask about rules
**Chat:** "What is the speed limit?" (answered from the stored rule), then "Can I carry pets?"
(no rule covers it, and the assistant should say so).

## 5. Reserve a battery
**Chat:** "Reserve a battery in 641001 tomorrow 5 to 6 pm" → choose one → check the summary → "yes".
**Result:** an ID such as `BB-1002`. Free units for that time drop by one.

## Admin
Sign in as `admin` / `admin123`: view counts and graphs, set a complaint to resolved, block a vehicle slot,
edit battery stock, edit a rule and ask the assistant about it again.

## Extra: emergency support
1. As `asha`, open Emergency support, file a breakdown report, confirm it.
2. As `admin`, assign it, change its status and reply.
3. As `asha`, read the reply.

In chat, a message with "accident" or "fire" gets a fixed safety reply immediately.

## Extra: community battery
There is no sample data, so create it:
1. As `ravi`, register a 48 V scooter battery (PIN 641001).
2. As `admin`, verify it.
3. As `asha`, search for vehicle `TN38-EV-0007`, request the battery and confirm the request.
4. As `ravi`, accept it. As `asha`, confirm the reservation (`EBR-...`).
5. Both mark the handover; `asha` marks the return and `ravi` confirms it.

Use a second browser or a private window to stay signed in as two users.
