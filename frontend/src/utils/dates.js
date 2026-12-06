export function formatLongDate(date = new Date()) {
  return new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(date);
}

export function greeting(date = new Date()) {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function startOfDay(date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

export function startOfWeek(date = new Date()) {
  const copy = startOfDay(date);
  const day = copy.getDay();
  const distanceFromMonday = day === 0 ? -6 : 1 - day;
  copy.setDate(copy.getDate() + distanceFromMonday);
  return copy;
}

export function addDays(date, amount) {
  const copy = startOfDay(date);
  copy.setDate(copy.getDate() + amount);
  return copy;
}

export function currentWeekRange(date = new Date()) {
  const start = startOfWeek(date);
  const end = addDays(start, 6);
  const startOptions = { day: "numeric", month: "long" };
  if (start.getFullYear() !== end.getFullYear()) {
    startOptions.year = "numeric";
  }
  const startLabel = new Intl.DateTimeFormat("en-IN", startOptions).format(start);
  const endLabel = new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(end);
  return { start, end, label: `${startLabel} – ${endLabel}` };
}
