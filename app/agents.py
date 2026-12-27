"""Supervisor plus four specialist agents. The LLM chooses every route and tool."""
import json, os, re, sqlite3, urllib.request
from datetime import datetime
from . import emergency as em, services as s

def ollama(messages, tools):
    body = {"model": os.getenv("OLLAMA_MODEL", "qwen3.5:4b"), "messages": messages, "tools": tools,
            "stream": False, "think": False, "keep_alive": "30m", "options": {"temperature": 0, "num_ctx": 8192}}
    req = urllib.request.Request(os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/chat",
                                 json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)["message"]

def tool(name, description, *params, optional=()):
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": {p: {"type": "string"} for p in (*params, *optional)}, "required": list(params)}}}

# Saving is decided by code, not by the model: only these exact replies confirm.
YES = {"yes", "y", "confirm", "yes confirm", "yes book it", "yes please", "yes submit", "yes reserve it"}

def is_yes(text):
    return " ".join(text.lower().replace(",", " ").strip(" .!").split()) in YES

COMMON = [tool("cancel_action", "Drop the pending action when the user says no."),
          tool("handoff", "The request belongs to another agent.")]
SLOT = ("date", "start", "end")
RECORDS = tool("get_my_records", "The signed-in user's bookings and complaints with their status.")
AGENTS = {
 "vehicle": ("You book electric vehicles. Need PIN code, date, start and end time. Search before preparing.",
   [tool("search_vehicles", "List free vehicles.", "pin_code", *SLOT),
    tool("get_vehicle_details", "Details of one vehicle.", "vehicle_id"),
    tool("prepare_vehicle", "Prepare a booking for the chosen vehicle id.", "item_id", *SLOT), RECORDS] + COMMON),
 "battery": ("You find and reserve batteries. Show provider name, address, contact, capacity with unit, voltage and price.",
   [tool("search_providers", "Providers for a PIN code. Pass date and times if known, to count free units.", "pin_code", optional=SLOT),
    tool("prepare_battery", "Prepare a reservation for a battery id.", "item_id", *SLOT), RECORDS] + COMMON),
 "complaint": ("You take problem reports. Ask for vehicle number, phone, PIN code and what went wrong.",
   [tool("prepare_complaint", "Verify details and prepare a complaint.", "vehicle_number", "phone", "pin_code", "description"), RECORDS] + COMMON),
 "rules": ("You answer policy questions. Call get_rules and answer ONLY from it, naming the rule. If no rule covers it, say so.",
   [tool("get_rules", "All stored rules."), COMMON[1]]),
 "emergency": ("You help a stranded rider. Offer official support first. To create a request you need vehicle number, PIN code, category "
   "(drained, breakdown, battery, tyre, accident or other) and what happened. Community batteries are only for a flat or drained scooter battery. "
   "Never invent providers, prices or distances. A request is submitted only after the user says yes.",
   [tool("prepare_support", "Prepare an official emergency support request.", "vehicle_number", "pin_code", "category", "description"),
    tool("find_community_batteries", "Verified compatible spare batteries from nearby users.", "vehicle_number", "pin_code"),
    tool("prepare_battery_request", "Prepare a request for one community battery id.", "item_id", "vehicle_number", "pin_code"),
    tool("get_my_support", "The user's support requests and battery requests with status.")] + COMMON),
}
ROUTE = [{"type": "function", "function": {"name": "route", "description": "Choose the agent.", "parameters": {
    "type": "object", "properties": {"agent": {"type": "string", "enum": list(AGENTS)}}, "required": ["agent"]}}}]

# A small model may guess a time the user never gave, so code checks for one.
TIME = re.compile(r"\b\d{1,2}(:\d{2})?\s*([ap]\.?m\b|(to|till|until)\s*\d{1,2}\b)|\b\d{1,2}:\d{2}\b|"
                  r"\bbetween\s+\d{1,2}\s+and\s+\d{1,2}\b|\b(noon|midday)\b", re.I)

PIN = re.compile(r"\b\d{6}\b")
MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATE = re.compile(rf"\b(today|tonight|tomorrow|(mon|tues|wednes|thurs|fri|satur|sun)day)\b|\b\d{{1,2}}(st|nd|rd|th)\b|"
                  rf"\b\d{{1,2}}\s+{MONTH}\b|\b{MONTH}\s+\d{{1,2}}\b|\b\d{{4}}-\d\d-\d\d\b|\b\d{{1,2}}/\d{{1,2}}\b", re.I)

def said(pattern, history):
    return any(m["role"] == "user" and pattern.search(m["content"]) for m in history)

def gave_time(history):
    return said(TIME, history)

def missing_details(name, history):
    """What a tool needs that the user has not said in this conversation."""
    need = {"search_vehicles": (PIN, DATE, TIME), "prepare_vehicle": (PIN, DATE, TIME),
            "prepare_battery": (DATE, TIME), "search_providers": (PIN,),
            "find_community_batteries": (PIN,), "prepare_support": (PIN,), "prepare_battery_request": (PIN,)}.get(name, ())
    labels = {PIN: "the PIN code", DATE: "the date", TIME: "the pickup and return time"}
    return [labels[p] for p in need if not said(p, history)]

PHONE = re.compile(r"\b\d{10}\b")
VEHICLE_NO = re.compile(r"\b[A-Z]{2}\d{2}-?[A-Z]{1,3}-?\d{4}\b", re.I)
ASKING = re.compile(r"\?|please|provide|need", re.I)

def form_fields(agent, reply, history):
    """Input boxes the screen should show for details still missing."""
    wanted = {"vehicle": (("pin", PIN), ("date", DATE), ("time", TIME)),
              "battery": (("pin", PIN), ("date", DATE), ("time", TIME)),
              "complaint": (("vehicle_number", VEHICLE_NO), ("phone", PHONE), ("pin", PIN))}.get(agent)
    if not wanted or not ASKING.search(reply):
        return []
    fields = [name for name, pattern in wanted if not said(pattern, history)]
    return fields + ["description"] if agent == "complaint" and fields else fields

def new_chat(user_id):
    """Forget earlier details after sign-in or a saved action. Records are kept."""
    s.connect().execute("INSERT INTO chat_messages(user_id,role,content) VALUES(?,'reset','')", (user_id,))

def run_tool(name, args, user_id, turn):
    try:
        if name == "get_my_records":
            return s.my_records(user_id)
        if name == "get_my_support":
            return {**em.tickets(user_id), **em.requests(user_id)}
        if name == "find_community_batteries":
            return em.search(user_id, args)
        if name == "prepare_support":
            return s.prepare(user_id, "support", args, turn)
        if name == "prepare_battery_request":
            return s.prepare(user_id, "battery_request", args, turn)
        if name in ("search_vehicles", "search_providers", "get_rules", "get_vehicle_details"):
            return getattr(s, name)(**args)
        if name.startswith("prepare_"):
            return s.prepare(user_id, name[8:], args, turn)
        pending = s.latest_pending(user_id)
        if not pending:
            return {"error": "There is no pending action."}
        if name == "cancel_action":
            return s.cancel(user_id, pending["id"])
        return {"error": "Unknown tool."}
    except (ValueError, TypeError) as e:
        return {"error": str(e)}

SAVE_FAILED = "The database had a problem, so I cannot confirm the save. Check My records before trying again."

def confirm_reply(user_id, turn):
    """Handle a plain yes without the model. Return None if there is nothing to answer."""
    last = s.one(s.connect(), "SELECT * FROM pending_actions WHERE user_id=? ORDER BY id DESC", user_id)
    if last and last["status"] == "done" and turn == last["turn"] + 2:
        return f"That was already confirmed. Your ID is {last['result_id']}."
    # The summary must be the message the user is replying to.
    if not last or last["status"] != "pending" or turn != last["turn"] + 1:
        return None
    try:
        saved = s.confirm(user_id, last['id'], turn)
    except ValueError as e:
        return f"Not saved: {e}"
    except sqlite3.Error:
        return SAVE_FAILED
    status = f" Status: {saved['status']}." if "status" in saved else ""
    return f"Confirmed and saved. Your ID is {saved['id']}.{status}"

DANGER = re.compile(r"\b(accident|crash(ed)?|collision|injur\w+|bleeding|hurt|fire|smoke|smoking|burning|explod\w+|electric shock)\b", re.I)

def reset_chat(user_id):
    """Start a fresh conversation: drop details and any unconfirmed action."""
    s.connect().execute("UPDATE pending_actions SET status='cancelled' WHERE user_id=? AND status='pending'", (user_id,))
    new_chat(user_id)
    return {}

def twelve_hour(reply):
    """Models often answer in 24-hour time. Convert when the reply has no AM or PM of its own."""
    if re.search(r"\d\s*[ap]\.?m\b", reply, re.I):
        return reply
    return re.sub(r"\b([01]?\d|2[0-3]):[0-5]\d\b", lambda m: s.to12(m.group()), reply)

def save_turn(c, user_id, text, reply):
    for role, content in (("user", text), ("assistant", reply)):
        c.execute("INSERT INTO chat_messages(user_id,role,content) VALUES(?,?,?)", (user_id, role, content))

def chat(user_id, text, llm=ollama):
    c = s.connect()
    history = s.rows(c, "SELECT role, content FROM chat_messages WHERE user_id=? AND id > COALESCE("
                     "(SELECT MAX(id) FROM chat_messages WHERE user_id=? AND role='reset'), 0) ORDER BY id DESC LIMIT 12",
                     user_id, user_id)[::-1]
    turn = s.one(c, "SELECT COUNT(*) n FROM chat_messages WHERE user_id=? AND role='user'", user_id)["n"] + 1
    if is_yes(text):
        reply = confirm_reply(user_id, turn)
        if reply:
            save_turn(c, user_id, text, reply)
            if reply.startswith("Confirmed"):
                new_chat(user_id)
            return {"reply": reply, "agent": "confirmation"}
    if DANGER.search(text):   # fixed safety answer: no model, no delay
        reply = em.SAFETY + " Open Emergency support to call, message or file a report."
        save_turn(c, user_id, text, reply)
        return {"reply": reply, "agent": "emergency", "fields": [], "link": "#/emergency"}
    history.append({"role": "user", "content": text})
    reply, agent, tried = "Sorry, I could not finish that. Please rephrase.", None, []
    for _ in range(3):  # handoff limit
        p = s.latest_pending(user_id)
        note = f"Pending action awaiting confirmation: {p['action_type']} {p['payload']}" if p else "No pending action."
        msg = llm([{"role": "system", "content": "Route the latest message to one agent: vehicle (book a vehicle), "
            "battery (providers, reservations), complaint (problems), rules (policies), emergency (stranded, breakdown, empty battery on the road, roadside help, support). A yes or no goes to the pending action's agent. "
            f"{note} Already declined: {tried}"}] + history, ROUTE)
        calls = msg.get("tool_calls")
        agent = calls[0]["function"]["arguments"].get("agent") if calls else None
        if agent not in AGENTS:
            reply = msg.get("content") or "I can book vehicles, find or reserve batteries, report problems and explain rules."
            break
        prompt, tools = AGENTS[agent]
        system = (f"{prompt} Today is {datetime.now(s.IST):%A %Y-%m-%d %H:%M} IST. Ask only for missing details. Never guess a date or time. Write times to the user in 12-hour AM/PM form, but pass 24-hour HH:MM to tools. Reply in plain text without markdown. Offer only the vehicle type the user asked for. "
                  "Never invent options or IDs. Include item ids in your replies. Do not ask to confirm before calling a prepare tool. After preparing, show the summary "
                  f"and ask to confirm. {note}")
        if agent == "rules":  # read the latest rules from the database every time
            system += " Stored rules: " + json.dumps(s.get_rules()["rules"])
        messages, handed, summary = [{"role": "system", "content": system}] + history, False, None
        missing = []
        for _ in range(6):  # tool step limit
            msg = llm(messages, tools)
            messages.append(msg)
            calls = msg.get("tool_calls")
            if not calls:
                reply = msg.get("content") or reply
                break
            for call in calls:
                name, args = call["function"]["name"], call["function"].get("arguments") or {}
                if name == "handoff":
                    handed = True
                    result = {}
                else:
                    if name == "search_providers" and not (said(DATE, history) and said(TIME, history)):
                        args = {"pin_code": args.get("pin_code")}
                    missing = missing_details(name, history)
                    if missing:
                        result = {"error": "The user has not given " + ", ".join(missing) + ". Ask for it."}
                    else:
                        result = run_tool(name, args, user_id, turn)
                    if name.startswith("prepare_") and "summary" in result:
                        summary = result["summary"]
                    elif name == "cancel_action" or name.startswith("prepare_"):
                        summary = None
                messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result)})
            if handed or missing:
                break
        if missing:  # fixed question, so a second slow model call is not needed
            if missing == ["the pickup and return time"]:
                reply = "What time would you like to pick it up and return it? For example: 5 to 6 pm."
            else:
                reply = "Please tell me " + ", ".join(missing) + "."
        if summary:  # show exactly what will be saved, not the model's wording
            reply = f"{summary}\n\nNothing is saved yet. Reply yes to confirm, or tell me what to change."
        if not handed:
            break
        tried.append(agent)
    reply = twelve_hour(reply.replace("**", ""))
    tracking = re.search(r"\b(track|status|my (upcoming )?bookings)\b", text, re.I)
    fields = [] if "Nothing is saved yet" in reply or tracking else form_fields(agent, reply, history)
    if "pin" in fields:
        reply = "Please fill in these details."
    save_turn(c, user_id, text, reply)
    return {"reply": reply, "agent": agent, "fields": fields, **({"link": "#/emergency"} if agent == "emergency" else {})}
