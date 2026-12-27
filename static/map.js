// Nearby map. Tiles come from OpenStreetMap: fine for a light local demo, not for heavy production use.
let prefill = null;   // PIN chosen on the map, used by the booking pages
let leaflet = null;   // the current Leaflet map
const takePrefill = () => { const pin = prefill || me.pin_code; prefill = null; return pin; };
const getPosition = () => new Promise((resolve, reject) => navigator.geolocation
  ? navigator.geolocation.getCurrentPosition(p => resolve(p.coords), reject, {timeout: 10000, maximumAge: 60000})
  : reject({code: 2}));
// Used by chat suggestions: never triggers a permission prompt.
async function nearestPin(category) {
  try {
    if ((await navigator.permissions.query({name: "geolocation"})).state !== "granted") return null;
    const at = await getPosition();
    const r = await api("/api/nearby", {latitude: at.latitude, longitude: at.longitude, radius: 10, category});
    return r.places && r.places.length ? r.places[0].pin_code : null;
  } catch { return null; }
}
function open_(page, pin) { prefill = pin; location.hash = "#/" + page; }
function placeInfo(p) {
  const away = p.distance_km !== undefined;
  const head = [el("div", {className: "place-head"}, el("h3", {}, p.name), away && el("span", {className: "distance"}, `${p.distance_km} km`)), p.kind === "provider" && el("p", {className: "muted"}, "PIN " + p.pin_code)].filter(Boolean);
  if (p.kind === "station") return el("div", {}, head, p.vehicles.map(v => el("p", {}, `${v.name} · ${v.vehicle_number}`)),
    el("button", {type: "button", onclick: () => open_("vehicles", p.pin_code)}, "Book a vehicle"));
  return el("div", {}, head, el("p", {}, `${p.address} · ${p.contact_number}`),
    p.batteries.length ? p.batteries.map(b => el("p", {}, `${b.name}: ${b.capacity} ${b.capacity_unit}, ${b.voltage} V, ₹${b.price}, ${b.units} units`)) : el("p", {}, "No stock available."),
    p.batteries.length > 0 && el("button", {type: "button", onclick: () => open_("batteries", p.pin_code)}, "Reserve a battery"));
}
function closeMap() { if (leaflet) { leaflet.remove(); leaflet = null; } }
function mapView(view) {
  closeMap();
  const canvas = el("div", {className: "map"}), list = el("div", {className: "places"}), note = el("p", {className: "muted", role: "status"}), tileNote = el("p", {className: "muted"});
  const radius = el("select", {}, [5, 10, 25, 50, 200, 500].map(k => el("option", {value: k}, k + " km"))); radius.value = 10;
  const category = el("select", {}, [["all", "All locations"], ["vehicles", "Vehicle stations"], ["batteries", "Battery providers"]].map(([v, t]) => el("option", {value: v}, t)));
  const pin = el("input", {...digits(6), placeholder: "6 digits"});
  let here = null, mode = "location", latest = 0;
  view.append(el("form", {className: "bar", onsubmit: e => { e.preventDefault(); if (!/^\d{6}$/.test(pin.value)) return toast("Enter a 6 digit PIN code."); mode = "pin"; search(); }},
      el("label", {}, "PIN code", pin), el("button", {}, "Search PIN"), el("label", {}, "Radius", radius), el("label", {}, "Show", category),
      el("button", {type: "button", className: "alt", onclick: () => locate()}, "Use / refresh my location")),
    note, tileNote, el("div", {className: "explore"}, canvas, list),
    el("div", {className: "legend"}, [["Vehicle station", "var(--pine)"], ["Battery provider", "var(--warn)"], ["You", "#1d6fd6"]].map(([t, c]) => el("span", {}, el("i", {style: "background:" + c}), t))));
  const map = leaflet = L.map(canvas, {zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false}).setView([11.0, 76.96], 12);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: "&copy; OpenStreetMap contributors"})
    .on("tileerror", () => tileNote.textContent = "Map images need an internet connection. Markers and the list still work.").addTo(map);
  const layer = L.layerGroup().addTo(map);
  const marker = (lat, lng, letter, kind) => L.marker([lat, lng], {icon: L.divIcon({className: "pin " + kind, html: letter, iconSize: kind === "you" ? [22, 22] : [32, 32]}), title: kind});
  async function search() {
    const ticket = ++latest;
    if (mode === "location" && !here) return list.replaceChildren(state("Share your location or search by PIN code."));
    list.replaceChildren(skeleton());
    const query = mode === "pin" ? {pin_code: pin.value, category: category.value} : {latitude: here.latitude, longitude: here.longitude, radius: radius.value, category: category.value};
    const r = await api("/api/nearby", query);
    if (ticket !== latest || map !== leaflet) return;  // a newer search or page replaced this one
    layer.clearLayers();
    const points = [];
    if (mode === "location") { points.push([here.latitude, here.longitude]); marker(here.latitude, here.longitude, "●", "you").bindPopup("Your current location").addTo(layer); }
    if (r.error) return list.replaceChildren(state(r.error, true));
    const cards = r.places.map(p => {
      const m = marker(p.latitude, p.longitude, p.kind === "station" ? "V" : "B", p.kind).bindPopup(placeInfo(p), {maxWidth: 260}).addTo(layer);
      points.push([p.latitude, p.longitude]);
      return el("div", {className: "card"}, placeInfo(p), el("button", {type: "button", className: "chip", onclick: () => { map.setView([p.latitude, p.longitude], 15, {animate: false}); m.openPopup(); }}, "Show on map"));
    });
    const wider = mode === "location" && Number(radius.value) < 500 && el("button", {type: "button", onclick: () => { radius.selectedIndex++; search(); }}, "Expand search radius");
    list.replaceChildren(...(cards.length ? cards : [state(mode === "pin" ? "No locations in this PIN code." : "No services within this radius. Expand it or search a PIN code."), wider || ""]));
    if (points.length) map.fitBounds(points, {padding: [30, 30], maxZoom: 14, animate: false});
  }
  async function locate() {
    note.textContent = "Finding your location…";
    try {
      const at = await getPosition();
      if (map !== leaflet) return;
      here = at; mode = "location"; note.textContent = "Showing services near your current location."; await search();
    } catch (e) {
      note.textContent = (e.code === 1 ? "Location access is unavailable because permission was not given." : "Your location could not be found.") + " Search by PIN code instead.";
      if (map === leaflet && !here && mode === "location") list.replaceChildren(state("Enter a PIN code to see nearby services."));
    }
  }
  radius.onchange = category.onchange = () => search();
  setTimeout(() => map === leaflet && map.invalidateSize(), 0);
  locate();   // once when the page opens; no background tracking
}
