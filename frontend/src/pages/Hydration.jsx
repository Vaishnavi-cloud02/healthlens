import { useEffect, useState } from "react";
import PageHeader from "../components/PageHeader";
import { api, errorMessage, localDateISO } from "../services/api";
import { buttonClass, cardClass, inputClass, quietButtonClass } from "../utils/ui";

export default function Hydration({ embedded = false, date: dateProp, onChange }) {
  const [ownDate, setOwnDate] = useState(dateProp || localDateISO());
  const date = dateProp || ownDate;
  const [payload, setPayload] = useState(null);
  const [custom, setCustom] = useState("");
  const [beverage, setBeverage] = useState("water");
  const [target, setTarget] = useState("");
  const [message, setMessage] = useState("");

  async function load(nextDate = date) {
    const { data } = await api.get("/api/water", { params: { date: nextDate } });
    setPayload(data);
    setTarget(data.target_ml ?? "");
  }

  useEffect(() => {
    load(date).then(() => onChange?.()).catch((error) => setMessage(errorMessage(error, "Water could not be loaded.")));
  }, [date]);

  async function add(amount) {
    setMessage("");
    try {
      await api.post("/api/water", { date, amount_ml: amount, beverage });
      await load();
      onChange?.();
    } catch (error) {
      setMessage(errorMessage(error, "The entry could not be saved."));
    }
  }

  async function saveTarget(event) {
    event.preventDefault();
    const profile = await api.get("/api/profile");
    await api.put("/api/profile", { ...profile.data, water_target_ml: target === "" ? null : Number(target) });
    await load();
  }

  async function remove(id) {
    await api.delete(`/api/water/${id}`);
    await load();
    onChange?.();
  }

  const plain = (payload?.entries || []).filter((item) => item.beverage === "water").reduce((sum, item) => sum + item.amount_ml, 0);
  const other = (payload?.entries || []).filter((item) => item.beverage !== "water").reduce((sum, item) => sum + item.amount_ml, 0);

  return (
    <div>
      {embedded ? null : <PageHeader title="Water" lede="Plain water and other drinks are stored separately. Nothing is compared with a universal target." />}
      {embedded ? null : (
        <>
          <label className="mt-6 block text-[13px] text-quiet" htmlFor="water-date">Date</label>
          <input id="water-date" type="date" className={`${inputClass} max-w-xs`} value={date} onChange={(event) => setOwnDate(event.target.value)} />
        </>
      )}
      <div className={`mt-8 grid items-end gap-8 p-6 sm:grid-cols-2 ${cardClass}`}>
        <div>
          <p className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">Plain water</p>
          <p className="mt-3 text-[3rem] font-medium leading-none tabular-nums tracking-[-0.04em]">{payload?.entries?.length ? plain : "—"}</p>
          <p className="mt-3 text-[14px] text-quiet">{payload?.entries?.length ? "ml recorded" : "Not recorded"}</p>
        </div>
        <div>
          <p className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">Other drinks</p>
          <p className="mt-3 text-[3rem] font-medium leading-none tabular-nums tracking-[-0.04em]">{payload?.entries?.some((item) => item.beverage !== "water") ? other : "—"}</p>
          <p className="mt-3 text-[14px] text-quiet">{payload?.entries?.some((item) => item.beverage !== "water") ? "ml recorded" : "Not recorded"}</p>
        </div>
      </div>
      {payload?.target_ml ? (
        <div className="mt-4 max-w-md">
          <div className="h-2 overflow-hidden rounded-full bg-line">
            <div className="h-2 rounded-full bg-sage" style={{ width: `${Math.min(100, (plain / payload.target_ml) * 100)}%` }} />
          </div>
          <p className="mt-2 text-[13px] text-quiet">{plain} of {payload.target_ml} ml plain water toward the target you set.</p>
        </div>
      ) : null}
      <div className="mt-6 flex flex-wrap gap-2">
        {[250, 500, 750].map((amount) => (
          <button key={amount} type="button" className={quietButtonClass} onClick={() => add(amount)}>{amount} ml</button>
        ))}
      </div>
      <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={(event) => { event.preventDefault(); add(Number(custom)); }}>
        <div>
          <label className="text-[13px] text-quiet" htmlFor="custom-water">Custom amount</label>
          <input id="custom-water" className={inputClass} inputMode="numeric" value={custom} onChange={(event) => setCustom(event.target.value)} />
        </div>
        <div>
          <label className="text-[13px] text-quiet" htmlFor="beverage">Kind</label>
          <select id="beverage" className={inputClass} value={beverage} onChange={(event) => setBeverage(event.target.value)}>
            <option value="water">Plain water</option>
            <option value="other">Other drink</option>
          </select>
        </div>
        <button className={buttonClass} type="submit">Add</button>
      </form>
      {message ? <p className="mt-3 text-[14px] text-quiet">{message}</p> : null}
      <p className="mt-4 max-w-xl text-[14px] leading-6 text-quiet">{payload?.note}</p>
      <form className="mt-6 flex items-end gap-3" onSubmit={saveTarget}>
        <div>
          <label className="text-[13px] text-quiet" htmlFor="target">Your target, ml</label>
          <input id="target" className={inputClass} value={target} onChange={(event) => setTarget(event.target.value)} placeholder="Not set" />
        </div>
        <button className={quietButtonClass} type="submit">Save target</button>
      </form>
      <ul className="mt-6 border-t border-line">
        {(payload?.entries || []).map((entry) => (
          <li key={entry.id} className="flex justify-between border-b border-line py-3 text-[15px]">
            <span>{entry.amount_ml} ml · {entry.beverage}</span>
            <button type="button" className="text-[13px] text-quiet" onClick={() => remove(entry.id)}>Delete</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
