export function serviceLines(health) {
  if (health.status === "loading") {
    return { service: "Checking service…", database: null };
  }
  if (health.status !== "ready") {
    return { service: "Service not running", database: null };
  }

  const state = health.data?.database?.state;
  let database = "Database not configured";
  if (state === "connected") database = "Database connected";
  if (state === "unavailable") database = "Database unreachable";
  return { service: "Service running", database };
}

export function serviceExplanation(health) {
  if (health.status === "loading") {
    return "Checking whether the HealthLens service on this computer is running.";
  }
  if (health.status !== "ready") {
    return "The HealthLens service is not running. These pages still open, but nothing can be saved until the service is started.";
  }

  const state = health.data?.database?.state;
  if (state === "connected") {
    return "The HealthLens service is running and the database accepted a connection. No health records have been stored yet.";
  }
  if (state === "unavailable") {
    return "The HealthLens service is running, but the database could not be reached. Records are not being stored.";
  }
  return "The HealthLens service is running. A database is not configured, so records are not stored yet.";
}
