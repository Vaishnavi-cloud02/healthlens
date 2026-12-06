import { Capacitor } from "@capacitor/core";

const inactive = JSON.stringify({ IsActive: false, AccessType: "READ" });

export const healthCategories = [
  { id: "steps", label: "Steps", variable: "STEPS" },
  { id: "heart_rate", label: "Heart rate", variable: "HEART_RATE" },
  { id: "sleep", label: "Sleep", variable: "SLEEP" },
  { id: "calories", label: "Calories burned", variable: "CALORIES_BURNED" },
];

export function healthConnectPlatform() {
  if (!Capacitor.isNativePlatform() || Capacitor.getPlatform() !== "android") return "web";
  return "android";
}

export async function readHealthConnect(selected, date) {
  if (healthConnectPlatform() !== "android") {
    return {
      availability: "unavailable",
      permissions: Object.fromEntries(healthCategories.map((item) => [item.id, "not_requested"])),
      records: [],
      message: "This browser cannot read Health Connect. No reading was stored.",
    };
  }
  const privacyUrl = import.meta.env.VITE_HEALTH_CONNECT_PRIVACY_URL || "";
  if (!privacyUrl.startsWith("https://")) {
    return {
      availability: "unavailable",
      permissions: Object.fromEntries(healthCategories.map((item) => [item.id, "not_requested"])),
      records: [],
      message: "Set VITE_HEALTH_CONNECT_PRIVACY_URL to a public https privacy page before requesting Health Connect permission. No reading was stored.",
    };
  }
  const { HealthFitness } = await import("@capacitor/health-fitness");
  const chosen = healthCategories.filter((item) => selected.includes(item.id));
  const permissions = {};
  const availability = "available";
  for (const item of healthCategories) permissions[item.id] = "not_requested";
  try {
    await HealthFitness.requestHealthPermissions({
      customPermissions: JSON.stringify(chosen.map((item) => ({ Variable: item.variable, AccessType: "READ" }))),
      allVariables: inactive,
      fitnessVariables: inactive,
      healthVariables: inactive,
      profileVariables: inactive,
      workoutVariables: inactive,
    });
    for (const item of chosen) permissions[item.id] = "granted";
  } catch {
    for (const item of chosen) permissions[item.id] = "denied";
    return { availability, permissions, records: [], message: "Health Connect permission was not granted. No reading was stored." };
  }
  const records = [];
  const start = new Date(`${date}T00:00:00`);
  const end = new Date(start.getTime() + 24 * 60 * 60 * 1000);
  for (const item of chosen) {
    try {
      const response = await HealthFitness.getData({
        parameters: JSON.stringify({
          Variable: item.variable,
          StartDate: isoDate(start),
          EndDate: isoDate(end),
          TimeUnit: "DAY",
          OperationType: item.id === "heart_rate" ? "AVERAGE" : "SUM",
          TimeUnitLength: 1,
          AdvancedQueryReturnType: "ALL_DATA",
          AdvancedQueryResultType: "RAW_DATA",
        }),
      });
      records.push(...blocksToRecords(item.id, response?.results, date));
    } catch {
      permissions[item.id] = "denied";
    }
  }
  return { availability, permissions, records, message: "" };
}

export function blocksToRecords(type, results, date) {
  let parsed = [];
  try {
    parsed = JSON.parse(results || "[]");
  } catch {
    return [];
  }
  const blocks = Array.isArray(parsed) ? parsed : parsed.values || parsed.Values || parsed.results || [];
  if (!Array.isArray(blocks)) return [];
  return blocks
    .map((block, index) => {
      const value = block.Value ?? block.value ?? block.Result ?? null;
      const started = block.StartDate ?? block.startDate ?? block.Start ?? null;
      const ended = block.EndDate ?? block.endDate ?? block.End ?? null;
      if (value == null && !started) return null;
      return {
        type,
        value,
        date,
        started_at: started,
        ended_at: ended,
        external_id: `health_connect:${type}:${date}:${started || index}:${ended || ""}`.slice(0, 160),
      };
    })
    .filter(Boolean);
}

export async function openHealthConnectApp() {
  if (healthConnectPlatform() !== "android") return { opened: false };
  const { HealthFitness } = await import("@capacitor/health-fitness");
  try {
    await HealthFitness.openHealthConnect();
    return { opened: true, availability: "available" };
  } catch {
    return { opened: false, availability: "not_installed" };
  }
}

export async function disconnectHealthConnect() {
  if (healthConnectPlatform() !== "android") return;
  const { HealthFitness } = await import("@capacitor/health-fitness");
  await HealthFitness.disconnectFromHealthConnect();
}

function isoDate(value) {
  return value.toISOString().split(".")[0] + "Z";
}
