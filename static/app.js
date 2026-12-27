// Shared helpers and the customer pages. All data is written with textContent, never innerHTML.
let me = null;
const $ = s => document.querySelector(s);
function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
  return node;
}
const PATHS = {scooter:"M6 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM18 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 18h8M16 18 13 5h-3", search:"M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3", send:"M4 12 20 4l-6 16-3-7z", menu:"M4 7h16M4 12h16M4 17h16", check:"M5 12l4 4L19 6", logout:"M10 5H5v14h5M15 8l4 4-4 4M19 12H9", pin:"M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11zM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4z", bolt:"M13 2 3 14h9l-1 8 10-12h-9l1-8z", home:"M3 11 12 3l9 8v10H3z", car:"M5 17h14M5 17v2M19 17v2M3 17v-5l2-6h14l2 6v5zM7 14h.01M17 14h.01",
  battery:"M2 7h16v10H2zM22 11v2M6 11v2M10 11v2", alert:"M12 3 2 21h20zM12 10v4M12 18h.01", list:"M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  book:"M4 19V5a2 2 0 0 1 2-2h14v18H6a2 2 0 0 1-2-2zm0 0a2 2 0 0 1 2-2h14", user:"M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 4-6 8-6s8 2 8 6",
  chat:"M4 4h16v12H9l-5 4z", clock:"M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2"};
function icon(name) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  svg.setAttribute("class", "icon"); svg.setAttribute("viewBox", "0 0 24 24"); path.setAttribute("d", PATHS[name]); svg.append(path);
  return svg;
}
async function api(url, body) {
  try {
    const res = await fetch(url, body && {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    const data = await res.json();
    if (res.status === 401 && me) { me = null; authPage("login"); }
    return data;
  } catch { return {ok: false, error: "Cannot reach the server. Check that it is running, then retry."}; }
}
function toast(text) { const t = $("#toast"); t.textContent = text; t.style.display = "block"; clearTimeout(t.timer); t.timer = setTimeout(() => t.style.display = "none", 4000); }
function state(text, bad, {icon: name = "search", href, cta} = {}) {
  return el("div", {className: "state" + (bad ? " error" : ""), role: bad ? "alert" : "status"}, el("span", {className: "tile"}, icon(bad ? "alert" : name)), el("p", {}, text),
    bad ? el("button", {type: "button", className: "alt", onclick: () => route()}, "Try again") : href && el("a", {className: "button", href}, cta));
}
const words = s => String(s).replace("_", " ").replace(/^./, c => c.toUpperCase());
const skeleton = () => el("div", {className: "skeleton", ariaLabel: "Loading"}, el("i"), el("i"), el("i"));
const tile = name => el("span", {className: "tile"}, icon(name));
const brand = tag => el("div", {className: "brand"}, el("span", {className: "mark"}, icon("bolt")), el("span", {className: "name"}, "Revolyn"), tag && el("small", {}, tag));
const badge = value => el("span", {className: "badge" + (/progress/.test(value) ? " info" : /open|maintenance|blocked/.test(value) ? " warn" : /inactive|unavailable|released|past/.test(value) ? " off" : "")}, String(value).replace("_", " "));
const card = (...kids) => el("div", {className: "card"}, ...kids);
const title = (text, sub) => [el("h1", {tabIndex: -1}, text), sub && el("p", {className: "muted"}, sub)].filter(Boolean);
const today = () => new Date().toLocaleDateString("en-CA", {timeZone: "Asia/Kolkata"});
const digits = n => ({inputMode: "numeric", maxLength: n, pattern: `\\d{${n}}`, title: n + " digits", oninput: e => e.target.value = e.target.value.replace(/\D/g, "")});
function field(label, props, tag = "input") {
  const {value, ...rest} = props;
  const input = el(tag, {required: true, ...rest});
  if (value !== undefined) input.value = value;
  return el("label", {}, label, input);
}
// A form that collects values by input name and blocks double submits.
function form(fields, label, onsubmit, className = "bar") {
  const button = el("button", {type: "submit"}, label);
  const f = el("form", {className}, ...fields, button);
  f.onsubmit = async e => {
    e.preventDefault(); button.disabled = true; button.setAttribute("aria-busy", "true");
    try { await onsubmit(Object.fromEntries(new FormData(f))); } finally { button.disabled = false; button.removeAttribute("aria-busy"); }
  };
  return f;
}
const slotFields = (required = true) => [field("Date", {name: "date", type: "date", min: today(), required}),
  timePicker("Start time", "start", "17:00", required), timePicker("End time", "end", "18:00", required)];

// Review, then explicit confirmation. Nothing is saved until Confirm is pressed.
async function review(kind, data, done, extra = []) {
  const r = await api("/api/prepare", {kind, data});
  if (r.error) return toast(r.error);
  const box = $("#dialog"), result = el("p", {});
  const confirm = el("button", {className: "cta"}, kind === "complaint" ? "Confirm and submit" : kind === "support" ? "Submit request" : kind === "battery_request" ? "Send request" : "Confirm booking");
  const back = el("button", {className: "alt"}, kind === "complaint" ? "Edit" : "Cancel");
  box.replaceChildren(el("h2", {id: "dialog-title"}, "Review before confirming"), ...extra, el("p", {className: "summary"}, r.summary), el("p", {className: "muted"}, "Nothing is saved yet."), result, el("div", {className: "actions"}, confirm, back));
  let saved = false;
  back.onclick = () => box.close();
  box.onclose = () => { if (!saved) api("/api/cancel", {pending_id: r.pending_id}); };
  confirm.onclick = async () => {
    confirm.disabled = true;
    const x = await api("/api/confirm", {pending_id: r.pending_id});
    if (x.error) { result.textContent = x.error; result.className = "error"; confirm.disabled = false; return; }
    saved = true; confirm.remove(); back.textContent = "Close";
    box.querySelector("h2").textContent = kind === "complaint" ? "Complaint submitted" : kind === "support" ? "Request submitted" : kind === "battery_request" ? "Request sent to the provider" : "Booking confirmed";
    box.querySelectorAll("p.muted").forEach(p => p.remove()); result.className = "success";
    result.replaceChildren(tile("check"), el("b", {}, "Saved. Your ID is " + x.id + (x.status ? " · status " + x.status : "")));
    done && done(x);
  };
  box.showModal();
}

const PAGES = {
  dashboard: ["Dashboard", "home", async view => {
    view.append(skeleton());
    const r = await api("/api/records");
    if (r.error) return view.replaceChildren(state(r.error, true));
    const now = new Date().toLocaleTimeString("en-GB", {timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit"});
    const upcoming = [...r.vehicle_bookings, ...r.battery_bookings].filter(b => b.booking_date > today() || (b.booking_date === today() && b.end_time > now))
      .sort((a, b) => (a.booking_date + a.start_time).localeCompare(b.booking_date + b.start_time));
    const next = upcoming[0], active = r.complaints.filter(c => c.status !== "resolved").length;
    const greeting = now < "12:00" ? "Good morning" : now < "17:00" ? "Good afternoon" : "Good evening";
    view.replaceChildren(el("section", {className: "hero"},
        el("div", {}, el("p", {className: "eyebrow"}, greeting + " · Urban mobility intelligence"), el("h1", {}, `Welcome, ${me.username}`),
          el("p", {}, `${me.email} · ${me.phone} · Home PIN ${me.pin_code}`),
          el("div", {className: "actions"}, el("a", {className: "cta", href: "#/vehicles"}, icon("car"), "Book an EV"), el("a", {className: "sos", href: "#/emergency"}, icon("alert"), "Emergency"), el("a", {className: "ghost", href: "#/assistant"}, icon("chat"), "Ask the assistant"))),
        el("div", {className: "next"}, el("p", {className: "eyebrow"}, "Next up"),
          next ? [el("b", {}, next.name), el("p", {}, `${day(next.booking_date)} · ${t12(next.start_time)} – ${t12(next.end_time)}`), el("p", {}, `${next.code} · ${next.vehicle_number || next.provider}`)]
               : [el("b", {}, "No trips planned"), el("p", {}, "Your next booking will appear here.")])),
      el("div", {className: "quick"}, [["vehicles","car","Book a vehicle"],["batteries","battery","Find a battery"],["report","alert","Report a problem"],["rules","book","Rules and policies"]]
        .map(([p, i, t]) => el("a", {href: "#/" + p}, tile(i), t))),
      el("div", {className: "columns"},
        el("section", {}, el("h2", {}, "Upcoming bookings"), upcoming.length ? el("div", {className: "rows"}, upcoming.slice(0, 4).map(bookingRow)) : state("No upcoming bookings yet.", false, {icon: "car", href: "#/vehicles", cta: "Book a vehicle"})),
        el("section", {}, el("h2", {}, "Complaint status"), r.complaints.length ? el("div", {className: "rows"}, r.complaints.slice(0, 3).map(c => el("a", {className: "row", href: "#/complaints"}, tile("alert"),
              el("div", {className: "grow"}, el("h3", {}, c.code), el("div", {className: "when"}, c.vehicle_number)), badge(c.status)))) : state("No problems reported.", false, {icon: "check"}),
          el("h2", {}, "Activity"), el("div", {className: "card totals"}, [[r.vehicle_bookings.length, "Vehicle bookings"], [r.battery_bookings.length, "Battery reservations"], [active, "Open complaints"]]
            .map(([n, t]) => el("div", {}, el("b", {}, String(n)), el("span", {className: "muted"}, t)))))),
      el("h2", {}, "Explore Nearby"));
    mapView(view);
  }],
  nearby: ["Nearby locations", "pin", view => { view.append(...title("Explore nearby", "Station and provider locations are fictional demo points. Your position comes from your browser.")); mapView(view); }],
  vehicles: ["Book a vehicle", "car", view => {
    const results = el("div", {});
    const search = form([field("PIN code", {name: "pin_code", ...digits(6), value: takePrefill()}), ...slotFields()], "Search vehicles", async q => {
      results.replaceChildren(skeleton());
      const r = await api("/api/vehicles?" + new URLSearchParams(q));
      if (r.error) return results.replaceChildren(state(r.error, true));
      if (!r.vehicles.length) return results.replaceChildren(state("No vehicle is free for that time. Try another time or PIN code."));
      results.replaceChildren(el("h2", {}, `${r.vehicles.length} free · ${day(r.date)}, ${t12(r.start)} – ${t12(r.end)} IST`), el("div", {className: "grid"}, r.vehicles.map(v => el("article", {className: "card vehicle"},
        el("div", {className: "top"}, tile(v.type === "car" ? "car" : "scooter"), badge("available")), el("h3", {}, v.name),
        el("span", {className: "plate"}, v.vehicle_number), el("p", {className: "muted"}, `${v.type === "car" ? "Electric car" : "Electric scooter"} · PIN ${q.pin_code}`),
        el("button", {onclick: async () => {
          const d = await api("/api/vehicle?id=" + v.id);
          review("vehicle", {item_id: v.id, date: r.date, start: r.start, end: r.end}, () => search.requestSubmit(), [el("p", {className: "muted"}, `${words(d.type)} in ${d.city}, ${d.state}`)]);
        }}, "Select")))));
    });
    view.append(...title("Book a vehicle", "Search by PIN code, date and time (08:00 AM to 08:00 PM IST)."), el("p", {}, el("a", {className: "sos", href: "#/emergency"}, icon("alert"), "Stranded? Emergency support")), search, results);
  }],
  batteries: ["Batteries", "battery", view => {
    const results = el("div", {});
    const search = form([field("PIN code", {name: "pin_code", ...digits(6), value: takePrefill()}), ...slotFields(false)], "Search providers", async q => {
      results.replaceChildren(skeleton());
      const r = await api("/api/providers?" + new URLSearchParams(q));
      if (r.error) return results.replaceChildren(state(r.error, true));
      const spec = (label, value, cls) => el("div", {}, el("small", {}, label), el("span", {className: cls || ""}, value));
      results.replaceChildren(...(r.note ? [state(r.note)] : []), ...r.providers.map(p => el("section", {className: "provider"},
        el("header", {}, tile("battery"), el("div", {className: "grow"}, el("h3", {}, p.name), el("div", {className: "muted"}, `${p.address} · PIN ${p.pin_code} · ${p.contact_number}`)),
          badge(p.batteries.length ? "available" : "unavailable")),
        p.batteries.length ? p.batteries.map(b => el("div", {className: "battery"}, spec("Battery", el("b", {}, b.name)), spec("Capacity", `${b.capacity} ${b.capacity_unit}`), spec("Voltage", `${b.voltage} V`),
          spec("Price", `₹${b.price}`, "price"), spec(q.date ? "This slot" : "Inventory", badge(`${b.units_left} ${q.date ? "free" : "in stock"}`)),
          el("button", {onclick: () => {
            if (!(q.date && q.start && q.end)) return toast("Choose a date and time, search again, then reserve.");
            review("battery", {item_id: b.id, date: q.date, start: q.start, end: q.end}, () => search.requestSubmit());
          }}, "Reserve"))) : state("No stock available."))));
    });
    view.append(...title("Find and reserve a battery", "Set a date and time to see free units and reserve one."), search, results);
  }],
  report: ["Report a problem", "alert", view => {
    view.append(...title("Report a problem", "You review the complaint before it is submitted."),
      el("div", {className: "card narrow"}, form([field("Vehicle number", {name: "vehicle_number", placeholder: "TN38-EV-0007"}), field("Your registered phone", {name: "phone", ...digits(10), value: me.phone}),
        field("Your PIN code", {name: "pin_code", ...digits(6), value: me.pin_code}), field("What went wrong?", {name: "description", minLength: 5, maxLength: 500}, "textarea")],
        "Review complaint", d => review("complaint", d, () => toast("Complaint submitted.")), "stack")));
  }],
  complaints: ["My complaints", "clock", async view => {
    view.append(...title("Complaint tracking", "Follow each report from open to resolved."), skeleton());
    const r = await api("/api/records");
    view.lastChild.remove();
    view.append(r.error ? state(r.error, true) : r.complaints.length ? el("div", {className: "grid"}, r.complaints.map(complaintCard)) : state("You have not reported any problem.", false, {icon: "check", href: "#/report", cta: "Report a problem"}));
  }],
  rules: ["Rules and policies", "book", view => {
    const list = el("div", {className: "grid"});
    const load = async q => {
      const r = await api("/api/rules?q=" + encodeURIComponent(q));
      list.replaceChildren(...(r.error ? [state(r.error, true)] : r.rules.length ? r.rules.map(x => el("article", {className: "card rule"}, tile(/speed|safety/.test(x.category) ? "alert" : /charg/.test(x.category) ? "battery" : /cancel/.test(x.category) ? "clock" : "book"), el("div", {}, el("h3", {}, x.title), el("p", {}, x.description), el("small", {className: "muted"}, words(x.category))))) : [state("No stored rule matches.")]));
    };
    view.append(...title("Rules and policies", "Answers come only from the stored rules."),
      el("div", {className: "panel split"}, el("form", {onsubmit: e => e.preventDefault()}, field("Search rules", {type: "search", required: false, placeholder: "charging, helmet…", oninput: e => load(e.target.value)})),
        form([field("Ask a question", {name: "q", placeholder: "Can I cancel a booking?"})], "Ask", async d => { $("#chat").classList.add("open"); await send(d.q); }, "ask")),
      el("h2", {}, "Stored rules"), list);
    load("");
  }],
  bookings: ["My bookings", "list", async view => {
    const list = el("div", {}); view.append(...title("My bookings"), list); list.append(skeleton());
    const r = await api("/api/records");
    if (r.error) return list.replaceChildren(state(r.error, true));
    const show = when => list.replaceChildren(...[["Vehicle bookings", r.vehicle_bookings], ["Battery reservations", r.battery_bookings]].flatMap(([name, all]) => {
      const items = all.filter(b => when === "all" || (b.booking_date >= today()) === (when === "upcoming"));
      return [el("h2", {}, name), items.length ? el("div", {className: "rows"}, items.map(bookingRow)) : state("Nothing here.")];
    }));
    const tabs = el("div", {className: "segmented", role: "group", ariaLabel: "Filter bookings"});
    const pick = when => { [...tabs.children].forEach(b => b.ariaPressed = String(b.value === when)); show(when); };
    tabs.append(...["all", "upcoming", "past"].map(x => el("button", {type: "button", value: x, onclick: () => pick(x)}, words(x))));
    list.before(tabs); pick("all");
  }],
  profile: ["My profile", "user", view => {
    view.append(...title("My profile", `Signed in as ${me.username}. These details verify your complaints.`), el("div", {className: "card narrow"}, form([
      field("Email", {name: "email", type: "email", value: me.email}), field("Phone", {name: "phone", ...digits(10), value: me.phone}), field("PIN code", {name: "pin_code", ...digits(6), value: me.pin_code})],
      "Save changes", async d => { const r = await api("/api/profile", d); if (r.error) return toast(r.error); me = r; toast("Profile updated."); }, "stack")));
  }],
  assistant: ["Assistant", "chat", view => view.append(...title("AI assistant", "It can search and prepare. Saving needs your yes."), $("#chat"))],
};
const day = d => new Date(d + "T00:00:00").toLocaleDateString("en-IN", {weekday: "short", day: "numeric", month: "short", year: "numeric"});
const bookingRow = b => el("div", {className: "row"}, tile(b.vehicle_number ? "car" : "battery"),
  el("div", {className: "grow"}, el("h3", {}, `${b.code} · ${b.name}`), el("div", {className: "when"}, `${b.vehicle_number || b.provider} · ${day(b.booking_date)}, ${t12(b.start_time)} – ${t12(b.end_time)} IST`)), badge(b.status));
function progress(status) {
  const stages = ["open", "in_progress", "resolved"], at = stages.indexOf(status);
  return el("div", {className: "steps", ariaLabel: "Status: " + status.replace("_", " ")}, stages.map((s, i) => el("span", {className: i <= at ? "done" : ""}, s.replace("_", " "))));
}
const complaintCard = c => card(el("h3", {}, `${c.code} · ${c.vehicle_number}`), el("p", {}, c.description), progress(c.status), el("p", {className: "muted"}, "Submitted " + stamp(c.submitted) + " IST"),
  c.resolution_notes && el("p", {className: "summary"}, "Resolution notes: " + c.resolution_notes));

// ---- assistant: one panel, floating on every page and full size on its own page ----
const FIELDS = {pin: [["PIN code", digits(6), v => "PIN code " + v]], date: [["Date", {type: "date", min: today()}, v => "date " + v]],
  time: [["Pickup time", {time: true}, v => "from " + t12(v)], ["Return time", {time: true}, v => "to " + t12(v)]],
  vehicle_number: [["Vehicle number", {}, v => "vehicle number " + v]], phone: [["Phone", digits(10), v => "phone " + v]],
  description: [["What went wrong", {minLength: 5}, v => "problem: " + v]]};
let busy = false;
function say(text, mine, kind) { const m = el("div", {className: "msg" + (mine ? " me" : "") + (kind ? " " + kind : "")}, text); $("#messages").append(m); m.scrollIntoView({block: "nearest"}); return m; }
function askForm(names) {
  const items = names.flatMap(n => FIELDS[n]);
  const f = form(items.map(([label, props], i) => props.time ? timePicker(label, "f" + i) : field(label, {...props, name: "f" + i})), "Submit details",
    async d => { if (!busy) { f.remove(); await send(items.map(([, , text], i) => text(d["f" + i].trim())).join(", ")); } }, "");
  $("#messages").append(f); f.scrollIntoView({block: "nearest"});
}
async function send(text) {
  if (busy) return;
  busy = true; document.querySelectorAll("#messages form, #messages .suggest").forEach(f => f.remove()); say(text, true);
  const wait = say("");
  wait.className = "msg typing"; wait.append(el("i"), el("i"), el("i"), "Thinking. A local model can take a minute or two.");
  const r = await api("/api/chat", {message: text});
  wait.remove(); say(r.error || r.reply, false, r.error ? "error" : /^Confirmed/.test(r.reply) ? "done" : ""); busy = false;
  if (r.link) $("#messages").append(el("a", {className: "sos", href: r.link}, icon("alert"), "Open Emergency support"));
  if (r.fields && r.fields.length) askForm(r.fields);
}
const SUGGESTIONS = [
  ["alert", "Emergency", ["My battery is empty", "My vehicle stopped suddenly", "I need roadside assistance"]],
  ["car", "Vehicle booking", ["Find EV stations near me", "Book an electric scooter", "Book an EV for today", "Book a vehicle for tomorrow", "Show my upcoming bookings"]],
  ["battery", "Batteries", ["Check battery availability", "Find battery providers near me", "Reserve a battery for tomorrow", "Find battery providers in my PIN code"]],
  ["alert", "Report a problem", ["Report a vehicle issue", "Track my existing complaint"]],
  ["book", "Rules and policies", ["Explain Revolyn booking rules", "What is the speed limit?", "What are the charging rules?", "What is the cancellation policy?"]]];
// "near me" uses the location only if permission was already granted; otherwise the assistant asks for a PIN.
async function suggest(prompt) {
  if (busy) return;
  if (/near me/.test(prompt)) {
    const pin = await nearestPin(prompt.includes("batter") ? "batteries" : "vehicles");
    if (pin) prompt = prompt.replace("near me", "in PIN code " + pin);
  }
  send(prompt);
}
function welcome() {
  return [el("div", {className: "msg"}, "Hi! I'm your EV Mobility Assistant. I can help you book vehicles, find battery providers, reserve batteries, report vehicle issues, and understand vehicle policies. What would you like to do today?"),
    el("div", {className: "suggest"}, SUGGESTIONS.map(([i, group, prompts]) => el("details", {open: group === "Vehicle booking"}, el("summary", {}, icon(i), group),
      el("div", {className: "chips"}, prompts.map(p => el("button", {type: "button", className: "chip", onclick: () => suggest(p)}, p))))))];
}
function chatPanel() {
  const input = el("input", {placeholder: "Type your request…", ariaLabel: "Message"});
  const fresh = el("button", {type: "button", className: "chip", onclick: async () => {
    if (busy) return;
    const r = await api("/api/chat/reset", {});
    if (r.error) return toast(r.error);
    $("#messages").replaceChildren(...welcome());
  }}, "New chat");
  return el("div", {id: "chat", className: "card"}, el("div", {className: "chat-head"}, tile("bolt"), el("div", {className: "grow"}, el("b", {}, "Revolyn Copilot"), el("small", {}, "It prepares, you confirm")), fresh),
    el("div", {id: "messages", ariaLive: "polite"}, welcome()),
    el("form", {className: "send", onsubmit: e => { e.preventDefault(); const t = input.value.trim(); if (t && !busy) { input.value = ""; send(t); } }}, input, el("button", {ariaLabel: "Send message", title: "Send"}, icon("send"))));
}

// ---- layout, routing, sign-in ----
function shell() {
  const pages = me.role === "admin" ? ADMIN_PAGES : PAGES;
  const nav = el("nav", {ariaLabel: "Main"});
  const toggle = el("button", {type: "button", className: "menu", ariaLabel: "Menu", ariaExpanded: "false", onclick: () => toggle.ariaExpanded = String(nav.classList.toggle("open"))}, icon("menu"));
  nav.append(brand(me.role === "admin" && "Admin"), toggle, el("div", {className: "nav-links"},
    Object.entries(pages).filter(([, page]) => !page[3]).map(([key, [name, i]]) => el("a", {href: "#/" + key, title: name}, icon(i), el("span", {className: "label"}, name))),
    el("button", {className: "link", title: "Sign out", onclick: async () => { await api("/api/logout", {}); me = null; location.hash = ""; authPage("login"); }}, icon("logout"), el("span", {className: "label"}, "Sign out"))));
  $("#app").replaceChildren(el("button", {type: "button", className: "skip", onclick: () => $("main h1")?.focus()}, "Skip to content"), el("div", {className: "shell"}, nav, el("main", {})));
  if (me.role !== "admin") $("#app").append(chatPanel(), el("button", {id: "fab", ariaLabel: "Open assistant", onclick: () => $("#chat").classList.toggle("open")}, icon("chat"), el("span", {className: "label"}, "Assistant")));
  route();
}
async function route() {
  if (!me) return;
  const pages = me.role === "admin" ? ADMIN_PAGES : PAGES;
  const key = location.hash.slice(2) in pages ? location.hash.slice(2) : Object.keys(pages)[0];
  const chat = $("#chat");
  if (chat) { chat.classList.remove("full"); $("#app").append(chat); $("#fab").hidden = key === "assistant"; if (key === "assistant") chat.classList.add("full"); }
  if ($("#dialog").open) $("#dialog").close();
  $("nav").classList.remove("open"); window.scrollTo(0, 0);
  closeMap();
  clearInterval(window.poller);
  const view = el("div", {});
  $("main").replaceChildren(view);
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("active", a.hash === "#/" + key));
  document.title = pages[key][0] + " · Revolyn";
  document.body.dataset.page = key;
  await pages[key][2](view);
}
window.onhashchange = async () => { await route(); $("main h1")?.focus({preventScroll: true}); };
function authPage(mode) {
  const login = mode === "login", message = el("p", {className: "error", role: "alert"});
  const fields = login ? [field("Username or email", {name: "username", autocomplete: "username"}), field("Password", {name: "password", type: "password", autocomplete: "current-password"})]
    : [field("Username", {name: "username", pattern: "\\w{3,20}"}), field("Email", {name: "email", type: "email"}), field("Phone number", {name: "phone", ...digits(10)}),
       field("PIN code", {name: "pin_code", ...digits(6)}), field("Password", {name: "password", type: "password", minLength: 6}), field("Confirm password", {name: "confirm", type: "password"})];
  const f = form(fields, login ? "Sign in" : "Register", async d => {
    const r = await api(login ? "/api/login" : "/api/register", d);
    if (r.error) return message.textContent = r.error;
    if (!login) { authPage("login"); return toast("Registered. Please sign in."); }
    me = r; location.hash = ""; shell();
  }, "");
  $("#app").replaceChildren(el("div", {className: "auth"},
    el("aside", {}, brand(), el("div", {}, el("h2", {}, "Move through the city, ", el("em", {}, "on charge.")), el("p", {}, "Electric vehicles, batteries and support in one place.")),
      el("div", {className: "points"}, ["Book by PIN code, date and time", "Reserve a battery with live stock", "Nothing is saved until you confirm"].map(t => el("p", {}, "✓ " + t)))),
    el("section", {}, el("div", {className: "box"}, el("h1", {}, login ? "Welcome back" : "Create your account"), el("p", {className: "muted"}, login ? "Sign in to book EVs and batteries." : "It takes a minute."), f, message,
      el("button", {className: "alt", onclick: () => authPage(login ? "register" : "login")}, login ? "Create an account" : "Back to sign in")))));
}
async function start() {
  const r = await api("/api/me");
  if (r.ok) { me = r; shell(); } else authPage("login");
}
