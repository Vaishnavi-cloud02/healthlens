import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { api, errorMessage, localDateISO } from "../services/api";
import { formatLongDate } from "../utils/dates";
import { buttonClass, cardClass, inputClass, quietButtonClass } from "../utils/ui";
import Hydration from "./Hydration";
import Nutrition from "./Nutrition";

export default function Today() {
  const today = localDateISO();
  const [date, setDate] = useState(today);
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("");
  const [sheet, setSheet] = useState("");
  const [steps, setSteps] = useState("");
  const [sleepStart, setSleepStart] = useState("");
  const [sleepEnd, setSleepEnd] = useState("");
  const [exerciseStart, setExerciseStart] = useState("");
  const [exerciseEnd, setExerciseEnd] = useState("");

  function load(nextDate = date) {
    return api.get("/api/dashboard", { params: { date: nextDate } }).then((response) => setData(response.data));
  }

  useEffect(() => {
    load(date).catch((error) => setMessage(errorMessage(error, "Today could not be loaded.")));
  }, [date]);

  async function addWater(amount) {
    setMessage("");
    try {
      await api.post("/api/water", { date, amount_ml: amount, beverage: "water" });
      await load();
    } catch (error) {
      setMessage(errorMessage(error, "Water could not be saved."));
    }
  }

  async function saveSteps(event) {
    event.preventDefault();
    setMessage("");
    try {
      await api.put("/api/activity/steps", { date, steps: Number(steps) });
      await load();
      setSheet("");
    } catch (error) {
      setMessage(errorMessage(error, "Steps could not be saved."));
    }
  }

  async function saveInterval(path, started, ended) {
    setMessage("");
    try {
      await api.post(path, { started_at: started, ended_at: ended });
      await load();
      setSheet("");
    } catch (error) {
      setMessage(errorMessage(error, "That record could not be saved."));
    }
  }

  async function saveCheckIn() {
    setMessage("");
    try {
      await api.post("/api/checkins", { date });
      await load();
      setMessage("Today’s summary was saved from the entries already on this day.");
    } catch (error) {
      setMessage(errorMessage(error, "The check-in could not be saved."));
    }
  }

  const food = data?.food_count ? `${data.food_count} saved` : "Not recorded";
  const water = data?.water_ml == null ? "Not recorded" : `${data.water_ml} ml`;
  const sleep = data?.sleep_minutes == null ? "Not recorded" : `${data.sleep_minutes} min`;
  const movement = movementText(data);
  const [year, month, day] = String(date).split("-").map(Number);
  const eyebrow = formatLongDate(new Date(year, month - 1, day));

  return (
    <div>
      <PageHeader
        eyebrow={eyebrow}
        title="Today"
        lede="Food, water, sleep, and movement in one check-in. Leave blank anything you do not want to record."
      />
      <label className="mt-5 block text-[13px] text-quiet" htmlFor="today-date">Date</label>
      <input id="today-date" type="date" className={`${inputClass} max-w-xs`} value={date} onChange={(event) => setDate(event.target.value)} />

      <ul className="mt-5 grid grid-cols-2 gap-2 lg:grid-cols-4">
        <Stat label="Food" value={data ? food : "…"} />
        <Stat label="Water" value={data ? water : "…"} />
        <Stat label="Sleep" value={data ? sleep : "…"} />
        <Stat label="Movement" value={data ? movement : "…"} />
      </ul>

      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" className={quietButtonClass} onClick={() => addWater(250)}>+250 ml</button>
        <button type="button" className={quietButtonClass} onClick={() => addWater(500)}>+500 ml</button>
        <button type="button" className={quietButtonClass} onClick={() => setSheet(sheet === "water" ? "" : "water")}>Other drinks</button>
        <button type="button" className={quietButtonClass} onClick={() => setSheet(sheet === "activity" ? "" : "activity")}>Sleep and movement</button>
        <button type="button" className={buttonClass} onClick={saveCheckIn}>{data?.checkin_submitted ? "Update check-in" : "Save check-in"}</button>
      </div>
      {message ? <p className="mt-3 text-[14px] text-quiet">{message}</p> : null}
      <p className="mt-3 text-[13px] text-quiet">
        A watch stays optional. <Link className="text-sage" to="/profile">Connect it from Profile</Link> when you want to.
      </p>

      {sheet === "water" ? (
        <Panel title="Water" onClose={() => setSheet("")}>
          <Hydration embedded date={date} onChange={() => load()} />
        </Panel>
      ) : null}
      {sheet === "activity" ? (
        <Panel title="Sleep and movement" onClose={() => setSheet("")}>
          <form className="grid gap-3" onSubmit={saveSteps}>
            <label className="text-[13px] text-quiet" htmlFor="steps">Steps, if you want to enter them</label>
            <input id="steps" className={inputClass} inputMode="numeric" value={steps} onChange={(event) => setSteps(event.target.value)} placeholder="Leave blank to skip" />
            <button className={buttonClass} type="submit">Save steps</button>
          </form>
          <form className="mt-5 grid gap-3" onSubmit={(event) => { event.preventDefault(); saveInterval("/api/activity/sleep", sleepStart, sleepEnd); }}>
            <p className="text-[14px] font-medium">Sleep</p>
            <input aria-label="Sleep started" type="datetime-local" className={inputClass} value={sleepStart} onChange={(event) => setSleepStart(event.target.value)} />
            <input aria-label="Sleep ended" type="datetime-local" className={inputClass} value={sleepEnd} onChange={(event) => setSleepEnd(event.target.value)} />
            <button className={buttonClass} type="submit">Save sleep</button>
          </form>
          <form className="mt-5 grid gap-3" onSubmit={(event) => { event.preventDefault(); saveInterval("/api/activity/exercise", exerciseStart, exerciseEnd); }}>
            <p className="text-[14px] font-medium">Exercise</p>
            <input aria-label="Exercise started" type="datetime-local" className={inputClass} value={exerciseStart} onChange={(event) => setExerciseStart(event.target.value)} />
            <input aria-label="Exercise ended" type="datetime-local" className={inputClass} value={exerciseEnd} onChange={(event) => setExerciseEnd(event.target.value)} />
            <button className={buttonClass} type="submit">Save exercise</button>
          </form>
        </Panel>
      ) : null}

      <div className="mt-8">
        <Nutrition embedded date={date} onDate={setDate} onChange={() => load()} />
      </div>
    </div>
  );
}

function movementText(data) {
  if (!data) return "Not recorded";
  const bits = [];
  if (data.exercise_minutes != null) bits.push(`${data.exercise_minutes} min`);
  if (data.steps != null) bits.push(`${data.steps} steps`);
  return bits.length ? bits.join(" · ") : "Not recorded";
}

function Stat({ label, value }) {
  return (
    <li className={`${cardClass} px-4 py-3`}>
      <p className="text-[12px] uppercase tracking-[0.12em] text-quiet">{label}</p>
      <p className="mt-1 text-[15px] font-medium">{value}</p>
    </li>
  );
}

function Panel({ title, onClose, children }) {
  return (
    <div className="fixed inset-0 z-30 flex items-end bg-[#02060a]/70 lg:static lg:mt-4 lg:block lg:bg-transparent">
      <div className={`${cardClass} max-h-[85dvh] w-full overflow-y-auto rounded-b-none p-5 lg:max-h-none lg:rounded-2xl`}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-[15px] font-medium">{title}</h2>
          <button type="button" className="text-[13px] text-quiet" onClick={onClose}>Close</button>
        </div>
        {children}
      </div>
    </div>
  );
}
