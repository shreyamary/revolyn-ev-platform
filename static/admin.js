// Admin pages. The server checks the admin role on every /api/admin call.
const yesNo = [["1", "active"], ["0", "inactive"]];
const options = list => list.map(x => [x, x]);
// entity: title, icon, [column, label, input type or choices]
const ADMIN_FORMS = {
  vehicles: ["Vehicles", "car", [["vehicle_number","Number"],["name","Name"],["type","Type",options(["scooter","car"])],["pin_code","PIN code"],["status","Status",options(["available","maintenance","inactive"])],["latitude","Latitude","number"],["longitude","Longitude","number"],["swap_voltage","Community swap voltage (scooter)","number"]]],
  slots: ["Vehicle slots", "clock", [["vehicle_id","Vehicle","vehicles"],["booking_date","Date","date"],["start_time","Start","time"],["end_time","End","time"],["status","Status",[["blocked","blocked (unavailable)"],["released","released (available)"]]]]],
  providers: ["Providers", "home", [["name","Name"],["contact_number","Contact"],["address","Address"],["pin_code","PIN code"],["is_active","State",yesNo],["latitude","Latitude","number"],["longitude","Longitude","number"]]],
  batteries: ["Batteries", "battery", [["provider_id","Provider","providers"],["name","Name"],["capacity","Capacity","number"],["capacity_unit","Unit",options(["Wh","mAh"])],["voltage","Voltage","number"],["price","Price (INR)","number"],["total_units","Units","number"],["status","Status",options(["available","unavailable"])]]],
  complaints: ["Complaints", "alert", [["status","Status",options(["open","in_progress","resolved"])],["resolution_notes","Resolution notes","textarea"]]],
  rules: ["Rules", "book", [["title","Title"],["description","Description","textarea"],["category","Category"],["is_active","State",yesNo]]],
};
const COMPLAINT_INFO = [["code","Tracking ID"],["username","Customer"],["phone","Phone"],["vehicle_number","Vehicle"],["pin_code","PIN"],["description","Problem"]];

async function editor(entity, row, lookups, done) {
  const box = $("#dialog"), message = el("p", {className: "error"});
  const [name, , columns] = ADMIN_FORMS[entity];
  const inputs = columns.map(([key, label, type]) => {
    const choices = lookups[type] || (Array.isArray(type) && type);
    const value = row[key] === undefined ? undefined : String(row[key]);
    const required = !["resolution_notes", "latitude", "longitude", "swap_voltage"].includes(key);
    if (choices) return selectField(label, key, choices, value);
    if (type === "time") return timePicker(label, key, value);
    if (type === "textarea") return field(label, {name: key, value, required}, "textarea");
    return field(label, {name: key, value: value === "null" ? "" : value, type: type || "text", required, ...(type === "number" && {step: "any"})});
  });
  const info = entity === "complaints" ? COMPLAINT_INFO.map(([k, l]) => el("p", {}, el("b", {}, l + ": "), String(row[k]))) : [];
  box.onclose = null;
  box.replaceChildren(el("h2", {id: "dialog-title"}, (row.id ? "Edit " : "Add ") + name.toLowerCase().replace(/ies$/, "y").replace(/s$/, "")), ...info, form(inputs, "Save changes", async values => {
    const r = await api("/api/admin/save", {entity, values: {...values, id: row.id}});
    if (r.error) return message.textContent = r.error;
    box.close(); toast("Saved."); done();
  }, "fields"), message, el("button", {type: "button", className: "alt cancel", onclick: () => box.close()}, "Cancel"));
  box.showModal();
}
function selectField(label, name, choices, value) {
  const select = el("select", {name}, choices.map(([v, text]) => el("option", {value: v}, text)));
  if (value !== undefined) select.value = value;
  return el("label", {}, label, select);
}
function table(headers, rows) {
  return rows.length ? el("div", {className: "table"}, el("table", {}, el("tr", {}, headers.map(h => el("th", {}, h))), rows.map(r => el("tr", {}, r.map((c, i) => { const td = el("td", {}, c); td.dataset.label = headers[i]; return td; })))))
    : state("No records found.");
}
function managePage(entity) {
  const [name, icon_, columns] = ADMIN_FORMS[entity];
  return [name, icon_, async view => {
    const list = el("div", {}, skeleton()), count = el("p", {className: "muted count"}); let q = "";
    const load = async () => {
      const [r, v, p] = await Promise.all([api(`/api/admin/list?name=${entity}&q=${encodeURIComponent(q)}`), api("/api/admin/list?name=vehicles"), api("/api/admin/list?name=providers")]);
      if (r.error) return list.replaceChildren(state(r.error, true));
      const lookups = {vehicles: v.items.map(x => [String(x.id), x.vehicle_number]), providers: p.items.map(x => [String(x.id), x.name])};
      const shown = entity === "complaints" ? [...COMPLAINT_INFO, ...columns] : columns.filter(c => !["latitude", "longitude", "swap_voltage"].includes(c[0]));
      const text = (row, [key, , type]) => {
        const choices = lookups[type] || (Array.isArray(type) && type);
        const found = choices && choices.find(c => c[0] === String(row[key]));
        if (type === "time") return t12(row[key]);
        if (type === "date") return day(row[key]);
        return ["status", "is_active"].includes(key) ? badge(found ? found[1] : row[key]) : key === "type" ? words(row[key]) : found ? found[1] : String(row[key] ?? "");
      };
      count.textContent = `${r.items.length} record${r.items.length === 1 ? "" : "s"}`;
      list.replaceChildren(table([...shown.map(c => c[1]), ""], r.items.map(row => [...shown.map(c => text(row, c)),
        row.status === "booked" ? "" : el("button", {className: "alt", onclick: () => editor(entity, row, lookups, load)}, "Edit")])));
      add.onclick = () => editor(entity, {}, lookups, load);
    };
    const add = el("button", {}, "Add new");
    view.append(...title(name, entity === "slots" ? "Slots are created by bookings. Add a blocked slot to take a vehicle out of service for a time." : "Records are deactivated, not deleted, so history stays correct."),
      el("form", {className: "toolbar", onsubmit: e => e.preventDefault()}, el("input", {type: "search", placeholder: "Search " + name.toLowerCase(), ariaLabel: "Search " + name, oninput: e => { q = e.target.value; load(); }}), count, entity !== "complaints" && add), list);
    await load();
    if (entity === "batteries") {
      const r = await api("/api/admin/reservations");
      view.append(el("h2", {}, "Reservation history"), r.error ? state(r.error, true) : table(["ID","Customer","Battery","Provider","Date","Time","Status"],
        r.items.map(x => [x.code, x.username, x.battery, x.provider, day(x.booking_date), `${t12(x.start_time)} – ${t12(x.end_time)}`, badge(x.status)])));
    }
  }];
}
// Bar charts drawn with plain HTML; every bar shows its number.
function trendSection() {
  const body = el("div", {}), tabs = el("div", {className: "segmented", role: "group", ariaLabel: "Graph period"});
  const load = async period => {
    [...tabs.children].forEach(b => b.ariaPressed = String(b.value === period));
    const r = await api("/api/admin/trends?period=" + period);
    if (r.error) return body.replaceChildren(state(r.error, true));
    body.replaceChildren(el("div", {className: "charts"}, r.series.map(s => {
      const top = Math.max(1, ...s.counts), total = s.counts.reduce((a, b) => a + b, 0);
      return card(el("div", {className: "place-head"}, el("h3", {}, s.name), el("span", {className: "muted"}, `${total} total`)),
        el("div", {className: "chart", role: "img", ariaLabel: `${s.name}: ` + r.labels.map((l, i) => `${l} ${s.counts[i]}`).join(", ")},
          s.counts.map((n, i) => el("div", {className: "col", title: `${r.labels[i]}: ${n}`}, el("span", {}, n ? String(n) : ""), el("i", {style: `height:${n / top * 100}px`}), el("small", {}, r.labels[i])))),
        el("div", {className: "chips"}, total ? Object.entries(s.statuses).map(([k, n]) => el("span", {}, badge(k), " " + n)) : el("span", {className: "muted"}, "No records in this period.")));
    })));
  };
  tabs.append(...["weekly", "monthly", "yearly"].map(p => el("button", {type: "button", value: p, onclick: () => load(p)}, words(p))));
  load("weekly");
  return el("section", {}, el("h2", {}, "Activity trends"), el("p", {className: "muted"}, "Bookings count on the date booked for; complaints and tickets on the date submitted."), tabs, body);
}
const ADMIN_PAGES = {
  overview: ["Overview", "home", async view => {
    const r = await api("/api/admin/stats");
    if (r.error) return view.append(state(r.error, true));
    view.append(...title("Admin overview", "Live counts from the database."), el("div", {className: "metrics"}, Object.entries(r.counts).map(([k, v]) => el("div", {}, el("span", {}, k), el("b", {}, String(v))))),
      trendSection(),
      el("h2", {}, "Recent activity"), table(["ID", "Customer", "Detail"], r.recent.map(x => [x.code, x.username, x.code.startsWith("CP") ? badge(x.detail) : `${day(x.detail.slice(0, 10))}, ${t12(x.detail.slice(11))}`])),
      el("h2", {}, "Vehicle booking conflicts"), r.conflicts.length ? table(["Vehicle", "Date", "Start", "End"], r.conflicts.map(x => [x.vehicle_id, x.booking_date, t12(x.start_time), t12(x.end_time)])) : state("No conflicts."));
  }],
  ...Object.fromEntries(Object.keys(ADMIN_FORMS).map(k => [k, managePage(k)])),
};
