// 12-hour display and picker. Values sent to the server stay in 24-hour HH:MM.
function t12(value) {
  if (!value) return "";
  const [h, m] = value.split(":").map(Number);
  return `${String(h % 12 || 12).padStart(2, "0")}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}
function t24(hour, minute, half) {
  return `${String(Number(hour) % 12 + (half === "PM" ? 12 : 0)).padStart(2, "0")}:${minute}`;
}
const stamp = s => s ? s.replace(/(\d\d:\d\d):\d\d$/, (_, t) => t12(t)) : "";
// Three dropdowns plus a hidden input that carries the HH:MM value in the form.
function timePicker(label, name, value = "", required = true) {
  const pad = n => String(n).padStart(2, "0");
  const list = (aria, values) => {
    const s = document.createElement("select");
    s.setAttribute("aria-label", `${label} ${aria}`); s.required = required;
    for (const v of ["", ...values]) s.add(new Option(v || "--", v));
    return s;
  };
  const hour = list("hour", Array.from({length: 12}, (_, i) => pad(i + 1)));
  const minute = list("minute", Array.from({length: 60}, (_, i) => pad(i)));
  const half = list("AM or PM", ["AM", "PM"]);
  const hidden = Object.assign(document.createElement("input"), {type: "hidden", name});
  const update = () => hidden.value = hour.value && minute.value && half.value ? t24(hour.value, minute.value, half.value) : "";
  if (value && value.includes(":")) [hour.value, minute.value, half.value] = t12(value).split(/[: ]/);
  hour.onchange = () => { if (hour.value && !minute.value) minute.value = "00"; update(); };
  minute.onchange = half.onchange = update; update();
  const box = document.createElement("div");
  box.className = "time"; box.append(Object.assign(document.createElement("span"), {textContent: label}));
  const row = document.createElement("div");
  row.append(hour, ":", minute, half); box.append(row, hidden);
  return box;
}
