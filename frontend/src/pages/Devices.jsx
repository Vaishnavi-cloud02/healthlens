import { useEffect, useState } from "react";
import PageHeader from "../components/PageHeader";
import { api, errorMessage, localDateISO } from "../services/api";
import { disconnectHealthConnect, healthCategories, healthConnectPlatform, openHealthConnectApp, readHealthConnect } from "../services/healthConnect";
import { buttonClass, inputClass, quietButtonClass } from "../utils/ui";

const emptySettings = { enabled: false, notify_time: "21:00", quiet_start: "", quiet_end: "" };

export default function Devices({ embedded = false }) {
  const [device, setDevice] = useState(null);
  const [activity, setActivity] = useState(null);
  const [date, setDate] = useState(localDateISO());
  const [steps, setSteps] = useState("");
  const [sleepStart, setSleepStart] = useState("");
  const [sleepEnd, setSleepEnd] = useState("");
  const [exerciseStart, setExerciseStart] = useState("");
  const [exerciseEnd, setExerciseEnd] = useState("");
  const [heartAt, setHeartAt] = useState("");
  const [bpm, setBpm] = useState("");
  const [note, setNote] = useState("");
  const [selected, setSelected] = useState(healthCategories.map((item) => item.id));
  const [syncing, setSyncing] = useState(false);
  const [settings, setSettings] = useState(emptySettings);
  const [delivery, setDelivery] = useState("");

  function loadActivity(nextDate = date) {
    return api.get("/api/activity", { params: { date: nextDate } }).then((response) => {
      setActivity(response.data);
      setSteps(response.data.steps_manual == null ? "" : String(response.data.steps_manual));
    });
  }

  useEffect(() => {
    api.get("/api/devices").then((response) => setDevice(response.data)).catch((error) => setNote(errorMessage(error, "Device status could not be loaded.")));
    api.get("/api/notifications").then((response) => {
      setSettings(response.data);
      setDelivery(response.data.delivery);
    });
    loadActivity().catch((error) => setNote(errorMessage(error, "Activity could not be loaded.")));
  }, []);

  async function syncHealth() {
    setSyncing(true);
    setNote("");
    try {
      const reading = await readHealthConnect(selected, date);
      const response = await api.post("/api/activity/health-connect/sync", {
        date,
        availability: reading.availability,
        permissions: reading.permissions,
        records: reading.records,
      });
      const devices = await api.get("/api/devices");
      setDevice(devices.data);
      if (response.data.activity) {
        setActivity(response.data.activity);
        setSteps(response.data.activity.steps_manual == null ? "" : String(response.data.activity.steps_manual));
      }
      setNote(reading.message || response.data.message);
    } catch (error) {
      setNote(errorMessage(error, "Health Connect could not be read."));
    } finally {
      setSyncing(false);
    }
  }

  async function openConnect() {
    const result = await openHealthConnectApp();
    if (!result.opened) {
      setNote(healthConnectPlatform() === "android"
        ? "Health Connect did not open. It may not be installed. No reading was stored."
        : "Health Connect can be opened only in the Android app. This browser cannot read it.");
    }
  }

  async function revokeAccess() {
    setNote("");
    if (healthConnectPlatform() !== "android") {
      setNote("This browser cannot revoke Health Connect. In the Android app, use Disconnect, or turn HealthLens off under Health Connect app permissions. Saved readings stay until you delete them.");
      return;
    }
    try {
      await disconnectHealthConnect();
      const permissions = Object.fromEntries(healthCategories.map((item) => [item.id, "denied"]));
      const response = await api.post("/api/activity/health-connect/sync", {
        date,
        availability: healthConnectPlatform() === "android" ? "available" : "unavailable",
        permissions,
        records: [],
      });
      const devices = await api.get("/api/devices");
      setDevice(devices.data);
      setNote(response.data.message + " Turn access off in the Health Connect app as well. Saved readings stay until you delete them.");
    } catch (error) {
      setNote(errorMessage(error, "Access could not be updated."));
    }
  }

  async function saveSteps(event) {
    event.preventDefault();
    setNote("");
    try {
      const response = await api.put("/api/activity/steps", { date, steps: Number(steps) });
      setActivity(response.data);
    } catch (error) {
      setNote(errorMessage(error, "Steps could not be saved."));
    }
  }

  async function clearSteps() {
    const response = await api.delete("/api/activity/steps", { params: { date } });
    setActivity(response.data);
    setSteps("");
  }

  async function saveInterval(path, started, ended) {
    setNote("");
    try {
      const response = await api.post(path, { started_at: started, ended_at: ended });
      setActivity(response.data);
      if (response.data.date && response.data.date !== date) {
        setDate(response.data.date);
      }
    } catch (error) {
      setNote(errorMessage(error, "That record could not be saved."));
    }
  }

  async function saveHeart(event) {
    event.preventDefault();
    setNote("");
    try {
      const response = await api.post("/api/activity/heart-rate", { recorded_at: heartAt, bpm: Number(bpm) });
      setActivity(response.data);
      setBpm("");
    } catch (error) {
      setNote(errorMessage(error, "The heart rate could not be saved."));
    }
  }

  async function remove(path) {
    const response = await api.delete(path);
    setActivity(response.data);
  }

  async function saveReminder(event) {
    event.preventDefault();
    try {
      const response = await api.put("/api/notifications", settings);
      setSettings(response.data);
      setDelivery(response.data.delivery);
      setNote("");
    } catch (error) {
      setNote(errorMessage(error, "The reminder could not be saved."));
    }
  }

  return (
    <div>
      {embedded ? (
        <h2 className="text-[15px] font-medium">Activity history</h2>
      ) : (
        <PageHeader title="Activity" lede="Typed readings stay on this page. Health Connect readings, when the Android app can read them, are stored separately and labeled with that source." />
      )}
      <section className="mt-10">
        <h2 className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">Connect Health Data</h2>
        <p className="mt-3 text-[3.5rem] font-medium leading-none tracking-[-0.05em]">{connectionLabel(device)}</p>
        <p className="mt-4 max-w-xl text-[14px] leading-6 text-quiet">
          Health Connect availability: {device?.availability || "unavailable"}. Availability alone does not mean a watch is connected.
          Last successful synchronization: {device?.last_synced_at || "none yet"}.
        </p>
        <div className="mt-6 grid max-w-md gap-2">
          {healthCategories.map((item) => (
            <label key={item.id} className="flex items-center gap-2 text-[14px]">
              <input
                type="checkbox"
                checked={selected.includes(item.id)}
                onChange={(event) => {
                  setSelected((current) => event.target.checked ? [...current, item.id] : current.filter((id) => id !== item.id));
                }}
              />
              Request {item.label}
            </label>
          ))}
        </div>
        <div className="mt-6 flex flex-wrap gap-3">
          <button className={buttonClass} type="button" disabled={syncing} onClick={syncHealth}>{syncing ? "Reading…" : "Sync now"}</button>
          <button className={quietButtonClass} type="button" onClick={openConnect}>Open Health Connect</button>
          <button className={quietButtonClass} type="button" onClick={revokeAccess}>Disconnect</button>
        </div>
        <p className="mt-4 max-w-xl text-[14px] leading-6 text-quiet">
          Disconnect asks Health Connect to revoke the permissions this app requested. You can also turn them off in the Health Connect app under App permissions. Exercise sessions are not requested: this Android plugin does not provide them.
        </p>
        {note ? <p className="mt-4 max-w-xl text-[14px] leading-6 text-quiet">{note}</p> : null}
        {activity?.steps_health_connect != null ? <p className="mt-4 text-[14px]">Health Connect steps for this date: {activity.steps_health_connect}</p> : null}
        {activity?.calories_kcal != null ? <p className="mt-2 text-[14px]">Health Connect calories for this date: {activity.calories_kcal} kcal</p> : null}
      </section>
      <div className="mt-8 overflow-x-auto border border-line bg-paper">
        <table className="w-full min-w-[520px] text-left">
          <thead>
            <tr className="border-b border-line text-[13px] text-quiet">
              <th className="px-4 py-3 font-medium">Information</th>
              <th className="px-4 py-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {(device?.permissions || []).map((item) => (
              <tr key={item.data_type} className="border-b border-line">
                <td className="px-4 py-3 text-[15px]">{item.data_type}</td>
                <td className="px-4 py-3 text-[15px] text-quiet">{permissionLabel(item)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <section className="mt-12 border-t border-line pt-8">
        <h2 className="text-[15px] font-medium">Readings you enter</h2>
        <label className="mt-4 block text-[13px] text-quiet" htmlFor="activity-date">Date</label>
        <input id="activity-date" type="date" className={`${inputClass} max-w-xs`} value={date} onChange={(event) => { setDate(event.target.value); loadActivity(event.target.value); }} />

        <form className="mt-6 flex max-w-md flex-wrap items-end gap-3" onSubmit={saveSteps}>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="steps">Steps</label>
            <input id="steps" className={inputClass} inputMode="numeric" value={steps} onChange={(event) => setSteps(event.target.value)} />
          </div>
          <button className={buttonClass} type="submit">Save steps</button>
          {activity?.steps != null ? <button className={quietButtonClass} type="button" onClick={clearSteps}>Clear</button> : null}
        </form>

        <form className="mt-8 grid max-w-xl gap-3 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); saveInterval("/api/activity/sleep", sleepStart, sleepEnd); }}>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="sleep-start">Sleep started</label>
            <input id="sleep-start" type="datetime-local" className={inputClass} value={sleepStart} onChange={(event) => setSleepStart(event.target.value)} />
          </div>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="sleep-end">Sleep ended</label>
            <input id="sleep-end" type="datetime-local" className={inputClass} value={sleepEnd} onChange={(event) => setSleepEnd(event.target.value)} />
          </div>
          <button className={buttonClass} type="submit">Save sleep</button>
        </form>
        <RecordList rows={activity?.sleep || []} onDelete={(row) => remove(recordPath(row, "sleep"))} label={(row) => `${row.started_at} to ${row.ended_at} · ${row.minutes} min · ${row.source || "saved"}`} />

        <form className="mt-8 grid max-w-xl gap-3 sm:grid-cols-2" onSubmit={(event) => { event.preventDefault(); saveInterval("/api/activity/exercise", exerciseStart, exerciseEnd); }}>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="exercise-start">Exercise started</label>
            <input id="exercise-start" type="datetime-local" className={inputClass} value={exerciseStart} onChange={(event) => setExerciseStart(event.target.value)} />
          </div>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="exercise-end">Exercise ended</label>
            <input id="exercise-end" type="datetime-local" className={inputClass} value={exerciseEnd} onChange={(event) => setExerciseEnd(event.target.value)} />
          </div>
          <button className={buttonClass} type="submit">Save exercise</button>
        </form>
        <RecordList rows={activity?.exercise || []} onDelete={(row) => remove(`/api/activity/exercise/${row.id}`)} label={(row) => `${row.started_at} to ${row.ended_at} · ${row.minutes} min · ${row.source || "saved"}`} />

        <form className="mt-8 flex max-w-xl flex-wrap items-end gap-3" onSubmit={saveHeart}>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="heart-at">Heart rate time</label>
            <input id="heart-at" type="datetime-local" className={inputClass} value={heartAt} onChange={(event) => setHeartAt(event.target.value)} />
          </div>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="bpm">bpm</label>
            <input id="bpm" className={inputClass} inputMode="numeric" value={bpm} onChange={(event) => setBpm(event.target.value)} />
          </div>
          <button className={buttonClass} type="submit">Save heart rate</button>
        </form>
        <RecordList rows={activity?.heart_readings || []} onDelete={(row) => remove(recordPath(row, "heart-rate"))} label={(row) => `${row.recorded_at} · ${row.bpm} bpm · ${row.source || "saved"}`} />
        <h3 className="mt-8 text-[15px] font-medium">Health Connect records for this date</h3>
        <RecordList rows={activity?.wearable || []} onDelete={(row) => remove(`/api/activity/health-connect/${row.id}`)} label={(row) => `${row.type} · ${row.value} ${row.unit} · ${row.source}`} />
      </section>

      <form className="mt-12 max-w-md border-t border-line pt-6" onSubmit={saveReminder}>
        <h2 className="text-[15px] font-medium">End-of-day reminder</h2>
        <p className="mt-2 text-[14px] leading-6 text-quiet">{delivery || "The Python service can show this reminder after the browser is closed."}</p>
        <label className="mt-4 flex items-center gap-2 text-[14px]">
          <input type="checkbox" checked={Boolean(settings.enabled)} onChange={(event) => setSettings({ ...settings, enabled: event.target.checked })} />
          Enable the reminder
        </label>
        <label className="mt-4 block text-[13px] text-quiet" htmlFor="notify-time">Time</label>
        <input id="notify-time" type="time" className={inputClass} value={settings.notify_time || "21:00"} onChange={(event) => setSettings({ ...settings, notify_time: event.target.value })} />
        <div className="mt-4 grid grid-cols-2 gap-3">
          <div>
            <label className="text-[13px] text-quiet" htmlFor="quiet-start">Quiet from</label>
            <input id="quiet-start" type="time" className={inputClass} value={settings.quiet_start || ""} onChange={(event) => setSettings({ ...settings, quiet_start: event.target.value })} />
          </div>
          <div>
            <label className="text-[13px] text-quiet" htmlFor="quiet-end">Quiet until</label>
            <input id="quiet-end" type="time" className={inputClass} value={settings.quiet_end || ""} onChange={(event) => setSettings({ ...settings, quiet_end: event.target.value })} />
          </div>
        </div>
        <button className={`${buttonClass} mt-4`} type="submit">Save reminder</button>
      </form>
    </div>
  );
}

function connectionLabel(device) {
  if (!device) return "Loading";
  if (device.status === "synced") return "Last read saved";
  return "Not connected";
}

function permissionLabel(item) {
  if (item.supported === false || item.status === "unsupported") return "Not available from this plugin";
  if (item.status === "not_requested") return "Not requested";
  if (item.status === "granted") return "Granted";
  if (item.status === "denied") return "Denied";
  return item.status;
}

function recordPath(row, kind) {
  if (row.record_table === "wearable") return `/api/activity/health-connect/${row.id}`;
  return `/api/activity/${kind}/${row.id}`;
}

function RecordList({ rows, onDelete, label }) {
  if (!rows?.length) return null;
  return (
    <ul className="mt-3 max-w-xl border-t border-line">
      {rows.map((row) => (
        <li key={`${row.record_table || "row"}-${row.type || ""}-${row.id}`} className="flex items-center justify-between gap-4 border-b border-line py-2">
          <span className="text-[14px]">{label(row)}</span>
          <button type="button" className="text-[13px] text-quiet" onClick={() => onDelete(row)}>Delete</button>
        </li>
      ))}
    </ul>
  );
}
