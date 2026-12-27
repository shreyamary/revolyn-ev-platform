// Emergency support and community batteries. Loaded after app.js and admin.js; reuses their helpers.
let ticketId = null;
// After a saved request, keep the ID on screen and move on only when the dialog is closed.
const afterClose = hash => $("#dialog").addEventListener("close", () => location.hash = hash, {once: true});
// The database stores UTC; show India time.
const ist = s => new Date(s.replace(" ", "T") + "Z").toLocaleString("en-IN", {timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: true});
const emApi = (path, body) => api("/api/emergency/" + path, body);
async function act(url, body, done, question) {
  if (question && !window.confirm(question)) return;
  const r = await api(url, body);
  if (r.error) return toast(r.error);
  done && done(r);
}
// GPS with a PIN fallback. value() gives what the server needs.
function locator() {
  let at = null;
  const note = el("p", {className: "muted", role: "status"}, "Share your location, or enter a PIN code.");
  const pin = el("input", {...digits(6), name: "pin_code", value: me.pin_code, ariaLabel: "PIN code"});
  const gps = el("button", {type: "button", className: "alt", onclick: async () => {
    note.textContent = "Finding your location…";
    try { at = await getPosition(); note.textContent = `Location confirmed: ${at.latitude.toFixed(4)}, ${at.longitude.toFixed(4)}`; }
    catch (e) { at = null; note.textContent = (e.code === 1 ? "Location permission was not given." : "Location could not be found.") + " Enter your PIN code instead."; }
  }}, icon("pin"), "Use my location");
  return {node: el("div", {className: "where"}, el("label", {}, "PIN code", pin), gps, note),
          value: () => ({pin_code: pin.value, ...(at && {latitude: at.latitude, longitude: at.longitude})})};
}
const choose = (label, name, pairs, value) => selectField(label, name, pairs, value);
const readImage = file => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(file); });
async function upload(input, target) {
  const file = input.files[0];
  if (!file) return;
  if (file.size > 2000000) return toast("Image must be under 2 MB.");
  const r = await emApi("attach", {data: await readImage(file), ...target});
  if (r.error) toast(r.error);
}
const fileInput = label => { const i = el("input", {type: "file", accept: "image/png,image/jpeg"}); return [el("label", {}, label, i), i]; };
const photo = id => el("img", {className: "photo", src: "/api/emergency/image?id=" + id, alt: "Uploaded photo"});

// One battery request, with only the actions this person may take now.
function requestCard(r, reload) {
  const go = (action, data, question) => act("/api/emergency/act", {id: r.id, action, data}, reload, question);
  const btn = (text, fn, cls) => el("button", {type: "button", className: cls || "", onclick: fn}, text);
  const actions = [], s = r.status, customer = r.role === "customer", provider = r.role === "provider";
  if (provider && s === "requested") {
    const price = el("input", {type: "number", value: r.price, min: 1, ariaLabel: "Price in INR"}), eta = el("input", {type: "number", value: 20, min: 1, max: 240, ariaLabel: "Minutes to hand over"});
    const how = el("select", {ariaLabel: "Handover"}, ["pickup", "delivery"].filter(x => r.options.includes(x)).map(x => el("option", {value: x}, words(x))));
    actions.push(el("label", {}, "Price (INR)", price), el("label", {}, "Ready in (min)", eta), el("label", {}, "Handover", how),
      btn("Accept", () => go("accept", {price: price.value, eta_minutes: eta.value, handover: how.value}), "cta"), btn("Reject", () => go("reject"), "alt"));
  }
  if (customer && s === "accepted") actions.push(btn(`Confirm at ₹${r.price}`, () => go("confirm", {price: r.price}, `Reserve for ₹${r.price} plus ₹${r.deposit} deposit, paid directly to the provider?`), "cta"));
  if (s === "confirmed" && provider && !r.provider_handed) actions.push(btn("I handed over the battery", () => go("handed")));
  if (s === "confirmed" && customer && !r.customer_received) actions.push(btn("I checked and received it", () => go("received", null, "Have you checked the battery is undamaged and fits your vehicle?")));
  if (s === "handed_over" && customer && !r.customer_returned) actions.push(btn("I returned the battery", () => go("returned")));
  if (s === "handed_over" && provider && r.customer_returned) actions.push(btn("Confirm return", () => go("return_received")));
  if (provider && ["handed_over", "completed"].includes(s) && !r.paid) actions.push(btn("Mark as paid", () => go("paid"), "alt"));
  if (customer && s === "completed" && !r.rating) {
    const stars = el("select", {ariaLabel: "Rating"}, [5, 4, 3, 2, 1].map(n => el("option", {value: n}, n + " / 5"))), text = el("input", {placeholder: "Feedback", ariaLabel: "Feedback", maxLength: 500});
    actions.push(stars, text, btn("Send feedback", () => go("feedback", {rating: stars.value, feedback: text.value})));
  }
  if (r.role !== "admin" && ["requested", "accepted", "confirmed"].includes(s) && !r.provider_handed && !r.customer_received && !(provider && s === "requested"))
    actions.push(btn("Cancel", () => go("cancel", null, "Cancel this battery request?"), "alt"));
  if (r.role !== "admin" && ["confirmed", "handed_over", "completed"].includes(s) && !r.dispute)
    actions.push(btn("Report a problem", () => { const text = window.prompt("What went wrong?"); if (text) go("dispute", {text}); }, "alt"));
  const phone = provider ? r.customer_phone : r.provider_phone;
  return card(el("div", {className: "place-head"}, el("h3", {}, `${r.reservation_code || "REQ-" + r.id} · ${r.battery}`), badge(s)),
    el("p", {}, `Provider ${r.provider} · rider ${r.customer} · ${r.vehicle_number}`),
    el("p", {}, `₹${r.price} + ₹${r.deposit} deposit · ${r.handover ? words(r.handover) : r.options}${r.eta_minutes ? ` · about ${r.eta_minutes} min` : ""} · ${r.paid ? "Paid" : "Payment due"}`),
    phone && el("p", {}, "Phone: ", el("a", {href: "tel:" + phone}, phone)),
    r.status === "confirmed" && r.latitude && el("p", {className: "muted"}, `Rider location: ${r.latitude.toFixed(4)}, ${r.longitude.toFixed(4)}`),
    r.dispute && el("p", {className: "summary"}, `Dispute: ${r.dispute}${r.resolution ? " · Resolution: " + r.resolution : " (open)"}`),
    r.rating && el("p", {className: "muted"}, `Rated ${r.rating}/5 ${r.feedback}`), el("div", {className: "actions"}, actions));
}
// Refresh while the page is open, but never while someone is typing in it.
function poll(view, load) {
  clearInterval(window.poller);
  window.poller = setInterval(() => { if (!view.isConnected) return clearInterval(window.poller); if (!view.contains(document.activeElement) && !$("#dialog").open) load(); }, 5000);
}
const ticketRow = t => el("a", {className: "row", href: "#/ticket", onclick: () => ticketId = t.id}, tile("alert"),
  el("div", {className: "grow"}, el("h3", {}, `${t.code} · ${t.category_name}`), el("div", {className: "when"}, `${t.username} · ${t.vehicle_number} · ${ist(t.created_at)}`)),
  t.unread > 0 && el("span", {className: "distance"}, t.unread + " new"), t.priority === "high" && badge("maintenance"), badge(t.status));

const EM_PAGES = {
  emergency: ["Emergency support", "alert", async view => {
    view.append(...title("Emergency assistance", "Stranded? Choose how you want help."), skeleton());
    const info = await emApi("mine");
    view.lastChild.remove();
    if (info.error) return view.append(state(info.error, true));
    const call = info.phone ? [el("a", {className: "button", href: "tel:" + info.phone}, "Call Support"), el("p", {className: "muted"}, `Support: ${info.phone}. On a computer, dial this from your phone.`)]
      : el("p", {className: "muted"}, "No support phone number is configured. Use a message or report below.");
    const lists = el("div", {});
    view.append(el("p", {className: "danger"}, info.safety),
      el("div", {className: "help"},
        card(tile("alert"), el("h3", {}, "Contact customer support"), el("p", {}, "Get immediate help from our roadside assistance team."), call,
          el("div", {className: "actions"}, el("a", {className: "button", href: "#/breakdown"}, "Report vehicle breakdown"),
            el("a", {className: "button", href: "#/breakdown"}, "Message support")),
          el("p", {className: "muted"}, "Messaging opens inside your report.")),
        card(tile("battery"), el("h3", {}, "Find nearby battery assistance"), el("p", {}, "Get an emergency battery from a nearby verified EV user."),
          el("div", {className: "actions"}, el("a", {className: "button", href: "#/community"}, "Find nearby batteries")))), lists);
    const load = async () => {
      const [t, r] = await Promise.all([emApi("tickets"), emApi("requests")]);
      if (t.error || r.error) return lists.replaceChildren(state(t.error || r.error, true));
      const asked = r.requests.filter(x => x.role === "customer");
      lists.replaceChildren(el("h2", {}, "My support requests"), t.tickets.length ? el("div", {className: "rows"}, t.tickets.map(ticketRow)) : state("No support requests.", false, {icon: "check"}),
        el("h2", {}, "My battery requests"), asked.length ? el("div", {className: "grid"}, asked.map(x => requestCard(x, load))) : state("No battery requests.", false, {icon: "battery"}));
    };
    await load(); poll(lists, load); emApi("read", {});
  }],
  breakdown: ["Report a breakdown", "alert", async view => {
    const info = await emApi("mine");
    if (info.error) return view.append(state(info.error, true));
    const where = locator(), [fileLabel, file] = fileInput("Photo (optional)");
    view.append(...title("Report a breakdown", `${info.profile.username} · registered phone ${info.profile.phone}`), el("p", {className: "danger"}, info.safety),
      el("div", {className: "card narrow"}, form([
        choose("Problem", "category", Object.entries(info.categories)), choose("Vehicle", "vehicle_number", info.vehicles.map(v => [v.vehicle_number, `${v.name} · ${v.vehicle_number}`])),
        field("Booking ID (optional)", {name: "booking_ref", placeholder: "VB-1001", required: false}), choose("Contact me by", "contact_preference", [["call", "Phone call"], ["message", "Message"]]),
        where.node, field("What happened?", {name: "description", minLength: 5, maxLength: 500}, "textarea"), fileLabel],
        "Review request", d => review("support", {...d, ...where.value()}, async x => {
          const t = await emApi("tickets");
          const made = t.tickets && t.tickets.find(y => y.code === x.id);
          if (made) { ticketId = made.id; await upload(file, {ticket_id: made.id}); }
          afterClose("#/ticket");
        }), "stack")));
  }, true],
  ticket: ["Support request", "chat", async view => {
    if (!ticketId) return view.append(state("Open a request from Emergency support.", false, {href: "#/emergency", cta: "Emergency support"}));
    const head = el("div", {}), thread = el("div", {className: "thread", ariaLive: "polite"}), input = el("input", {placeholder: "Write a message", ariaLabel: "Message", maxLength: 1000});
    const admin = me.role === "admin", id = ticketId;
    const load = async () => {
      const r = await emApi("ticket?id=" + id);
      if (r.error) return head.replaceChildren(state(r.error, true));
      const t = r.ticket;
      head.replaceChildren(...title(`${t.code} · ${t.category_name}`, `${t.username} · ${t.phone} · prefers ${t.contact_preference}`), card(
        el("div", {className: "place-head"}, el("p", {}, t.description), badge(t.status)),
        el("p", {className: "muted"}, `${t.vehicle_number}${t.booking_ref ? " · " + t.booking_ref : ""} · PIN ${t.pin_code || "not given"}${t.latitude ? ` · ${t.latitude.toFixed(4)}, ${t.longitude.toFixed(4)}` : ""}`),
        el("p", {className: "muted"}, `Submitted ${ist(t.created_at)} · Agent: ${t.agent || "not assigned yet"}`), r.images.map(photo),
        !admin && !["resolved", "cancelled"].includes(t.status) && el("div", {className: "actions"}, el("button", {type: "button", className: "alt", onclick: () => act("/api/emergency/cancel", {ticket_id: id}, load, "Cancel this request?")}, "Cancel request"))));
      thread.replaceChildren(...(r.messages.length ? r.messages.map(m => el("div", {className: "msg" + (Boolean(m.from_support) === admin ? " me" : "")}, m.body,
        el("small", {}, `${m.from_support ? "Support" : t.username} · ${ist(m.created_at)}`))) : [el("p", {className: "muted"}, "No messages yet.")]));
    };
    view.append(head, el("h2", {}, "Messages"), thread, el("form", {className: "toolbar", onsubmit: e => {
      e.preventDefault();
      if (input.value.trim()) act("/api/emergency/message", {ticket_id: id, body: input.value}, () => { input.value = ""; load(); });
    }}, input, el("button", {}, "Send")));
    await load(); poll(head, load);
  }, true],
  community: ["Nearby batteries", "battery", async view => {
    const info = await emApi("mine");
    if (info.error) return view.append(state(info.error, true));
    const where = locator(), results = el("div", {});
    view.append(...title("Find a community battery", "Only admin-verified batteries that fit your vehicle are shown."), el("p", {className: "danger"}, info.safety),
      el("div", {}, form([choose("Your vehicle", "vehicle_number", info.vehicles.map(v => [v.vehicle_number, `${v.name} · ${v.vehicle_number}`])), where.node,
        choose("Radius", "radius", [["5", "5 km"], ["10", "10 km"], ["20", "20 km"]], "10")], "Search", async d => {
        const query = {...d, ...where.value()};
        results.replaceChildren(skeleton()); closeMap();
        const r = await emApi("search", query);
        if (r.error) return results.replaceChildren(state(r.error, true));
        if (!r.results.length) return results.replaceChildren(state(r.note || "No compatible community battery was found. Try a wider radius, contact support, or visit a battery station.", false, {icon: "battery"}),
          el("div", {className: "actions"}, el("a", {className: "button", href: "#/breakdown"}, "Contact roadside assistance"), el("a", {className: "button", href: "#/batteries"}, "Battery stations")));
        const canvas = el("div", {className: "map"});
        const list = el("div", {className: "places"}, r.results.map(b => card(el("div", {className: "place-head"}, el("h3", {}, b.name), b.distance_km !== null && el("span", {className: "distance"}, `~${b.distance_km} km`)),
          el("p", {}, `${b.provider} · verified · fits ${b.compatible_with}`), b.image && photo(b.image),
          el("p", {}, `${b.voltage} V · ${b.capacity_wh} Wh · ${b.condition} · ${b.charge_percent}% charged`), el("p", {}, `₹${b.price} rental · ₹${b.deposit} deposit · ${b.handover}`),
          el("p", {className: "muted"}, "Terms: check fit and damage before use, return as agreed, pay the provider directly. Response time is given when the provider accepts."),
          el("button", {type: "button", onclick: () => review("battery_request", {item_id: b.id, ...query}, () => afterClose("#/emergency"))}, "Request emergency battery"))));
        results.replaceChildren(el("div", {className: "explore"}, canvas, list));
        if (!r.from) return;
        const map = leaflet = L.map(canvas, {zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false}).setView(r.from, 13);
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: "&copy; OpenStreetMap contributors"}).addTo(map);
        L.circleMarker(r.from, {radius: 8}).bindPopup("You").addTo(map);
        r.results.filter(b => b.area).forEach(b => L.circle(b.area, {radius: 600, color: "#E5A33D"}).bindPopup(el("b", {}, `${b.provider}: approximate area`)).addTo(map));
      }, "bar")), results);
  }, true],
  spares: ["My spare batteries", "bolt", async view => {
    const body = el("div", {}), requests = el("div", {});
    view.append(...title("My spare batteries", "Lend a spare scooter battery. An admin verifies it before riders can see it."), requests, body);
    const editor = b => {
      const where = locator(), [fileLabel, file] = fileInput("Battery photo (optional)"), box = $("#dialog"), message = el("p", {className: "error"});
      const safe = el("input", {type: "checkbox", name: "safe", required: true});
      const n = (label, name, extra) => field(label, {name, type: "number", step: "any", value: b[name], ...extra});
      box.onclose = null;
      box.replaceChildren(el("h2", {id: "dialog-title"}, b.id ? "Edit battery" : "Register a spare battery"), form([field("Battery model", {name: "name", value: b.name, placeholder: "48V lithium pack"}),
        n("Voltage (V)", "voltage"), n("Capacity (Wh)", "capacity_wh"), choose("Fits", "vehicle_type", [["scooter", "Electric scooters"]]), choose("Condition", "condition", [["good", "Good"], ["fair", "Fair"]], b.condition),
        n("Charge %", "charge_percent"), n("Rental price (INR)", "price"), n("Deposit (INR)", "deposit"), choose("Handover", "handover", ["pickup", "delivery", "pickup or delivery"].map(x => [x, words(x)]), b.handover),
        n("Service radius (km)", "radius_km"), where.node, fileLabel, el("label", {className: "check"}, safe, "I confirm this battery is safe, compatible, undamaged and available.")],
        "Save battery", async d => {
          const r = await emApi("battery", {...d, ...where.value(), safe: safe.checked, id: b.id});
          if (r.error) return message.textContent = r.error;
          await upload(file, {battery_id: r.battery_id}); box.close(); toast("Saved. Waiting for verification if details changed."); load();
        }, "fields"), message, el("button", {type: "button", className: "alt cancel", onclick: () => box.close()}, "Close"));
      box.showModal();
    };
    const load = async () => {
      const [m, r] = await Promise.all([emApi("mine"), emApi("requests")]);
      if (m.error || r.error) return body.replaceChildren(state(m.error || r.error, true));
      const incoming = r.requests.filter(x => x.role === "provider");
      requests.replaceChildren(el("h2", {}, "Requests for my batteries"), incoming.length ? el("div", {className: "grid"}, incoming.map(x => requestCard(x, load))) : state("No requests yet.", false, {icon: "battery"}));
      body.replaceChildren(el("h2", {}, "My batteries"), el("button", {type: "button", onclick: () => editor({})}, "Register a battery"),
        el("div", {className: "grid gap"}, m.batteries.map(b => card(el("div", {className: "place-head"}, el("h3", {}, b.name), badge(b.verification)),
          el("p", {}, `${b.voltage} V · ${b.capacity_wh} Wh · ${b.charge_percent}% · ₹${b.price}`), el("p", {className: "muted"}, b.available ? "Available to riders once verified" : "Hidden from riders"),
          el("div", {className: "actions"}, el("button", {type: "button", className: "alt", onclick: () => editor(b)}, "Edit"),
            el("button", {type: "button", className: "alt", onclick: () => act("/api/emergency/available", {id: b.id, available: !b.available}, load)}, b.available ? "Mark unavailable" : "Mark available"))))));
    };
    await load(); poll(requests, load); emApi("read", {});
  }],
};

const adminEmergency = ["Emergency assistance", "alert", async view => {
  const body = el("div", {});
  let filter = "";
  const tabs = el("div", {className: "segmented", role: "group", ariaLabel: "Filter tickets"});
  tabs.append(...[["", "All"], ["pending", "Pending"], ["in_progress", "In progress"], ["resolved", "Resolved"], ["cancelled", "Cancelled"], ["high", "High priority"]]
    .map(([v, t]) => el("button", {type: "button", value: v, ariaPressed: String(v === ""), onclick: () => { filter = v; [...tabs.children].forEach(b => b.ariaPressed = String(b.value === v)); load(); }}, t)));
  view.append(...title("Emergency assistance", "Tickets, provider verification, requests and disputes."), tabs, body);
  const load = async () => {
    const r = await api("/api/admin/emergency?filter=" + filter);
    if (r.error) return body.replaceChildren(state(r.error, true));
    const post = (path, data) => act("/api/admin/emergency/" + path, data, load);
    body.replaceChildren(el("h2", {}, "Support tickets"), r.tickets.length ? el("div", {className: "grid"}, r.tickets.map(t => {
        const status = el("select", {ariaLabel: "Status"}, r.statuses.map(x => el("option", {value: x}, words(x))));
        const agent = el("select", {ariaLabel: "Agent"}, el("option", {value: ""}, "No agent"), r.agents.map(a => el("option", {value: a.id}, a.username)));
        status.value = t.status; agent.value = t.agent_id || "";
        return card(el("div", {className: "place-head"}, el("h3", {}, t.code), badge(t.status)), el("p", {}, `${t.category_name}${t.priority === "high" ? " · HIGH PRIORITY" : ""}`),
          el("p", {}, t.description), el("p", {className: "muted"}, `${t.username} · ${t.phone} · ${t.vehicle_number}`),
          el("p", {}, t.latitude ? el("a", {href: `https://www.openstreetmap.org/?mlat=${t.latitude}&mlon=${t.longitude}&zoom=16`, target: "_blank", rel: "noopener noreferrer"}, `Location ${t.latitude.toFixed(4)}, ${t.longitude.toFixed(4)}`) : "PIN " + t.pin_code),
          el("div", {className: "actions"}, status, agent, el("button", {type: "button", onclick: () => post("ticket", {id: t.id, status: status.value, agent_id: agent.value})}, "Update"),
            el("a", {className: "button", href: "#/ticket", onclick: () => ticketId = t.id}, t.unread ? `Reply (${t.unread} new)` : "Reply")));
      })) : state("No tickets in this filter.", false, {icon: "check"}),
      el("h2", {}, "Community batteries"), table(["Owner", "Battery", "Specification", "Charge", "Status", "Action"], r.batteries.map(b => [b.username, b.name, `${b.voltage} V · ${b.capacity_wh} Wh · ${b.condition}`, b.charge_percent + "%", badge(b.verification),
        el("div", {className: "chips"}, [["verified", "Verify"], ["rejected", "Reject"], ["suspended", "Suspend"]].filter(([v]) => v !== b.verification).map(([v, t]) => el("button", {type: "button", className: "chip", onclick: () => post("verify", {id: b.id, status: v})}, t)))])),
      el("h2", {}, "Battery requests and disputes"), r.requests.length ? el("div", {className: "grid"}, r.requests.map(x => {
        const c = requestCard(x, load);
        if (x.dispute && !x.resolution) c.append(el("button", {type: "button", onclick: () => { const text = window.prompt("Resolution"); if (text) post("dispute", {id: x.id, resolution: text}); }}, "Resolve dispute"));
        return c;
      })) : state("No battery requests.", false, {icon: "battery"}),
      el("h2", {}, "Audit history"), table(["Time (IST)", "Who", "Record", "Change"], r.audit.map(a => [ist(a.created_at), a.username, `${a.entity} ${a.entity_id}`, a.action])));
  };
  await load(); poll(body, load); emApi("read", {});
}];

{ // place Emergency support right after the dashboard, and add the admin page
  const rest = {...PAGES};
  Object.keys(PAGES).forEach(k => delete PAGES[k]);
  Object.assign(PAGES, {dashboard: rest.dashboard, ...EM_PAGES, ...rest});
  Object.assign(ADMIN_PAGES, {emergency: adminEmergency, ticket: [...EM_PAGES.ticket]});
}
// In-app notifications: checked every 10 seconds while signed in.
let lastNotice = 0;
setInterval(async () => {
  if (!me) return;
  const r = await emApi("notifications");
  if (!r.items) return;
  const link = $('nav a[href="#/emergency"]');
  if (link) link.dataset.count = r.items.length || "";
  if (r.items.length && r.items[0].id > lastNotice) { lastNotice = r.items[0].id; toast(r.items[0].body); }
}, 10000);
