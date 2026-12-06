import { useEffect, useRef, useState } from "react";
import { api, errorMessage, localDateISO } from "../services/api";
import { listen, speechSupport } from "../services/speech";
import { buttonClass, cardClass, inputClass, quietButtonClass } from "../utils/ui";

const meals = ["breakfast", "lunch", "dinner", "snack"];
const mealLabel = { breakfast: "Breakfast", lunch: "Lunch", dinner: "Dinner", snack: "Snacks" };
const languages = [
  { id: "en-IN", label: "English" },
  { id: "hi-IN", label: "Hindi" },
  { id: "te-IN", label: "Telugu" },
];

export default function Nutrition({ embedded = false, date: dateProp, onDate, onChange }) {
  const [ownDate, setOwnDate] = useState(localDateISO());
  const date = dateProp || ownDate;
  const [entries, setEntries] = useState([]);
  const [totals, setTotals] = useState(null);
  const [insight, setInsight] = useState("");
  const [query, setQuery] = useState("");
  const [products, setProducts] = useState([]);
  const [selected, setSelected] = useState(null);
  const [name, setName] = useState("");
  const [meal, setMeal] = useState("lunch");
  const [grams, setGrams] = useState("");
  const [quantity, setQuantity] = useState("");
  const [message, setMessage] = useState("");
  const [manual, setManual] = useState(false);
  const [phase, setPhase] = useState("");
  const [lang, setLang] = useState("en-IN");
  const [transcript, setTranscript] = useState("");
  const [draft, setDraft] = useState(null);
  const [answer, setAnswer] = useState("");
  const [level, setLevel] = useState(0);
  const [seconds, setSeconds] = useState(0);
  const [voiceError, setVoiceError] = useState("");
  const [saving, setSaving] = useState(false);
  const [utteranceKey, setUtteranceKey] = useState("");
  const sessionRef = useRef(null);

  function changeDate(value) {
    if (onDate) onDate(value);
    else setOwnDate(value);
  }

  async function load(nextDate = date) {
    const { data } = await api.get("/api/food", { params: { date: nextDate } });
    setEntries(data.entries);
    setTotals(data.totals);
    setInsight(data.insight || "");
  }

  useEffect(() => {
    load(date).catch((error) => setMessage(errorMessage(error, "The food log could not be loaded.")));
  }, [date]);

  useEffect(() => {
    if (phase !== "record") return undefined;
    const timer = window.setInterval(() => setSeconds((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [phase]);

  useEffect(() => () => sessionRef.current?.cancel(), []);

  async function search(event) {
    event.preventDefault();
    setMessage("");
    try {
      const { data } = await api.get("/api/food/search", { params: { q: query } });
      setProducts(data.products);
      if (data.products.length === 0) setMessage("No match in the listed foods. You can still save the name without nutrient numbers.");
    } catch (error) {
      setProducts([]);
      setMessage(errorMessage(error, "The food database could not be reached."));
    }
  }

  async function save(event) {
    event.preventDefault();
    setMessage("");
    try {
      await api.post("/api/food", {
        date,
        name,
        meal_type: meal,
        grams: grams === "" ? null : Number(grams),
        quantity_text: quantity,
        product_code: selected?.code || "",
        per_100g: selected && grams !== "" ? selected.per_100g : null,
      });
      setName("");
      setGrams("");
      setQuantity("");
      setSelected(null);
      setManual(false);
      await load();
      onChange?.();
    } catch (error) {
      setMessage(errorMessage(error, "The food could not be saved."));
    }
  }

  async function remove(id) {
    await api.delete(`/api/food/${id}`);
    await load();
    onChange?.();
  }

  function startVoice() {
    const support = speechSupport();
    setVoiceError("");
    setTranscript("");
    setDraft(null);
    setAnswer("");
    setLevel(0);
    setSeconds(0);
    setUtteranceKey(crypto.randomUUID());
    if (!support.recognition || !support.microphone) {
      setVoiceError("Speech recognition is not available on this device. Type what you ate instead.");
      setPhase("review");
      return;
    }
    setPhase("record");
    sessionRef.current = listen({
      lang,
      onPartial: setTranscript,
      onLevel: setLevel,
      onError: (code) => {
        if (code === "denied") setVoiceError("Microphone permission was denied. You can type the meal instead.");
        else if (code === "unsupported") setVoiceError("Speech recognition is not available on this device. Type what you ate instead.");
        else setVoiceError("The recording stopped before a transcript was ready. You can type or try again.");
        setPhase("review");
      },
      onEnd: () => {
        setPhase((current) => (current === "record" ? "review" : current));
      },
    });
  }

  function stopVoice() {
    sessionRef.current?.stop();
    sessionRef.current = null;
    setPhase("review");
  }

  function cancelVoice() {
    sessionRef.current?.cancel();
    sessionRef.current = null;
    setPhase("");
    setDraft(null);
    setTranscript("");
    setVoiceError("");
  }

  async function interpret(event) {
    event?.preventDefault();
    setVoiceError("");
    try {
      const { data } = await api.post("/api/food/interpret", {
        text: transcript,
        draft,
        answer,
      }, { timeout: 20000 });
      setDraft(data);
      setAnswer("");
      if (!data.foods?.length && !data.daily?.water_ml && data.daily?.steps == null) {
        setVoiceError("No food was found in that sentence. Correct the text, or cancel.");
        setPhase("review");
        return;
      }
      setPhase(data.question ? "review" : "confirm");
    } catch (error) {
      setVoiceError(errorMessage(error, "The meal could not be understood."));
    }
  }

  function editFood(index, key, value) {
    setDraft((current) => {
      const foods = current.foods.map((item, itemIndex) => {
        if (itemIndex !== index) return item;
        const next = { ...item, [key]: value };
        if (key === "quantity") {
          next.portion_status = value == null || value === "" ? "unknown" : "stated";
          next.quantity_text = value == null || value === "" ? "" : `${value} ${next.unit || ""}`.trim();
        }
        return next;
      });
      return { ...current, foods };
    });
  }

  async function confirmMeal() {
    if (!draft?.meal_type) {
      setVoiceError("Choose breakfast, lunch, dinner, or a snack before saving.");
      return;
    }
    setSaving(true);
    setVoiceError("");
    try {
      if (draft.foods?.length) {
        const { data } = await api.post("/api/food/confirm", {
          date,
          meal_type: draft.meal_type,
          utterance_key: utteranceKey,
          foods: draft.foods.map((item) => ({
            ...item,
            quantity_text: item.portion_status === "stated"
              ? (item.quantity_text || `${item.quantity ?? ""} ${item.unit || ""}`.trim())
              : item.quantity_text,
          })),
        });
        setInsight(data.insight || "");
        if (data.duplicate) setMessage("That recording was already saved.");
      }
      await load();
      onChange?.();
      setPhase("");
      setDraft(null);
      setTranscript("");
    } catch (error) {
      setVoiceError(errorMessage(error, "The meal could not be saved."));
    } finally {
      setSaving(false);
    }
  }

  async function saveHeardWater() {
    await api.post("/api/water", { date, amount_ml: draft.daily.water_ml, beverage: "water" });
    onChange?.();
    setDraft((current) => ({ ...current, daily: { ...current.daily, water_ml: null } }));
  }

  async function saveHeardSteps() {
    await api.put("/api/activity/steps", { date, steps: draft.daily.steps });
    onChange?.();
    setDraft((current) => ({ ...current, daily: { ...current.daily, steps: null } }));
  }

  const support = speechSupport();

  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-[1.35rem] font-medium tracking-[-0.03em]">Your food, understood.</h2>
          <p className="mt-1 max-w-xl text-[14px] leading-6 text-quiet">
            Say a meal in English, Hindi, Telugu, or a mix. Nothing is saved until you confirm it.
          </p>
        </div>
        {embedded ? null : (
          <input aria-label="Date" type="date" className={`${inputClass} mt-0 w-auto`} value={date} onChange={(event) => changeDate(event.target.value)} />
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button type="button" className={`${buttonClass} h-12 px-5`} onClick={startVoice}>Speak your meal</button>
        <button type="button" className={quietButtonClass} onClick={() => setManual((value) => !value)}>{manual ? "Close typing" : "Type a meal"}</button>
        {languages.map((item) => (
          <button key={item.id} type="button" className={lang === item.id ? buttonClass : quietButtonClass} onClick={() => setLang(item.id)}>{item.label}</button>
        ))}
      </div>
      {!support.recognition ? <p className="mt-2 text-[13px] text-quiet">Speech recognition is not available here. Typing still works.</p> : null}
      {message ? <p className="mt-3 text-[14px] text-quiet">{message}</p> : null}

      <dl className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
        <Nutrient label="Calories" value={shown(totals?.energy_kcal, "kcal")} />
        <Nutrient label="Protein" value={shown(totals?.protein_g, "g")} />
        <Nutrient label="Carbs" value={shown(totals?.carbohydrate_g, "g")} />
        <Nutrient label="Fat" value={shown(totals?.fat_g, "g")} />
        <Nutrient label="Fiber" value={shown(totals?.fibre_g, "g")} />
      </dl>
      <p className="mt-2 text-[12px] leading-5 text-quiet">
        {totals ? `${totals.entries_with_database_nutrients} of ${totals.entries} entries are included. ${totals.entries_with_estimated_nutrients || 0} use a published USDA portion rather than a weighed serving. The rest are not added as zero.` : "Loading today’s meals."}
      </p>
      {insight ? <p className={`${cardClass} mt-3 px-4 py-3 text-[14px] leading-6`}>{insight}</p> : null}

      {manual ? (
        <div className="mt-4 grid gap-3">
          <form className="flex gap-2" onSubmit={search}>
            <input className={inputClass} aria-label="Search foods" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search a listed food" />
            <button className={quietButtonClass} type="submit">Search</button>
          </form>
          {products.length ? (
            <ul>
              {products.map((product) => (
                <li key={product.code}>
                  <button type="button" className="py-1 text-left text-[14px] text-sage" onClick={() => { setSelected(product); setName(product.name); }}>
                    {product.name}{product.brand ? ` · ${product.brand}` : ""}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          <form className="grid gap-3 sm:grid-cols-2" onSubmit={save}>
            <input className={inputClass} aria-label="Food name" required value={name} onChange={(event) => { setName(event.target.value); setSelected(null); }} placeholder="Meal name" />
            <select className={inputClass} aria-label="Meal" value={meal} onChange={(event) => setMeal(event.target.value)}>
              {meals.map((item) => <option key={item} value={item}>{mealLabel[item]}</option>)}
            </select>
            <input className={inputClass} aria-label="Grams" inputMode="decimal" placeholder="Grams, if known" value={grams} onChange={(event) => setGrams(event.target.value)} />
            <input className={inputClass} aria-label="Portion in your own words" placeholder="Portion, optional" value={quantity} onChange={(event) => setQuantity(event.target.value)} />
            <button className={buttonClass} type="submit">Save meal</button>
          </form>
        </div>
      ) : null}

      <div className="mt-6 grid gap-5">
        {meals.map((item) => {
          const rows = entries.filter((entry) => entry.meal_type === item);
          return (
            <section key={item}>
              <h3 className="text-[13px] font-medium uppercase tracking-[0.14em] text-quiet">{mealLabel[item]}</h3>
              {rows.length === 0 ? <p className="mt-2 text-[14px] text-quiet">Nothing saved.</p> : null}
              <ul>
                {rows.map((entry) => (
                  <li key={entry.id} className="flex items-start justify-between gap-3 border-t border-line py-3">
                    <div className="min-w-0">
                      <p className="text-[15px] font-medium">{entry.name}</p>
                      <p className="text-[12px] leading-5 text-quiet">
                        {entry.quantity_text || "Portion not stated"}
                        {entry.eaten_at ? ` · ${entry.eaten_at.slice(11, 16)}` : ""}
                        {" · "}
                        {entry.energy_kcal != null && (entry.nutrient_source === "database" || entry.nutrient_source === "estimated")
                          ? `${entry.energy_kcal} kcal${entry.nutrient_source === "estimated" ? ", estimated" : ""}`
                          : "Nutrition not available"}
                      </p>
                    </div>
                    <button type="button" className="min-h-10 px-2 text-[13px] text-quiet" onClick={() => remove(entry.id)}>Delete</button>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>

      {phase ? (
        <div className="fixed inset-0 z-40 flex items-end bg-[#02060a]/75 sm:items-center sm:justify-center">
          <div className={`${cardClass} max-h-[92dvh] w-full overflow-y-auto rounded-b-none p-5 sm:max-w-lg sm:rounded-2xl`}>
            {phase === "record" ? (
              <div>
                <p className="text-[12px] uppercase tracking-[0.14em] text-sage">Listening</p>
                <h3 className="mt-1 text-[1.25rem] font-medium">Speak your meal</h3>
                <p className="mt-2 text-[14px] text-quiet">{formatClock(seconds)}</p>
                <div className="mt-4 flex h-16 items-end gap-1" aria-hidden="true">
                  {Array.from({ length: 16 }, (_, index) => (
                    <span
                      key={index}
                      className="w-1.5 rounded-full bg-sage transition-all duration-100"
                      style={{ height: `${8 + level * (12 + ((index * 17) % 36))}px` }}
                    />
                  ))}
                </div>
                <p className="mt-3 min-h-6 text-[15px]">{transcript || "Listening…"}</p>
                <div className="mt-3 flex gap-2">
                  {languages.map((item) => (
                    <span key={item.id} className={`rounded-full px-2 py-1 text-[12px] ${lang === item.id ? "bg-wash text-ink" : "text-quiet"}`}>{item.label}</span>
                  ))}
                </div>
                <div className="mt-5 flex gap-2">
                  <button type="button" className={`${buttonClass} h-12`} onClick={stopVoice}>Stop</button>
                  <button type="button" className={`${quietButtonClass} h-12`} onClick={cancelVoice}>Cancel</button>
                </div>
              </div>
            ) : null}
            {phase === "review" ? (
              <form onSubmit={interpret}>
                <h3 className="text-[1.2rem] font-medium">{draft?.question ? "One detail" : "What was heard"}</h3>
                <div className="mt-3 flex flex-wrap gap-2">
                  {languages.map((item) => (
                    <button key={item.id} type="button" className={`${lang === item.id ? buttonClass : quietButtonClass} h-9`} onClick={() => setLang(item.id)}>{item.label}</button>
                  ))}
                </div>
                <label className="mt-3 block text-[13px] text-quiet" htmlFor="transcript">Transcription</label>
                <textarea id="transcript" className={inputClass} rows={3} value={transcript} onChange={(event) => setTranscript(event.target.value)} />
                {draft?.question ? (
                  <>
                    <p className="mt-3 text-[15px]">{draft.question}</p>
                    <input className={inputClass} aria-label="Clarification" value={answer} onChange={(event) => setAnswer(event.target.value)} placeholder="One medium bowl" />
                  </>
                ) : null}
                {voiceError ? <p className="mt-3 text-[14px] text-quiet">{voiceError}</p> : null}
                <div className="mt-5 flex flex-wrap gap-2">
                  <button className={`${buttonClass} h-12`} type="submit">{draft?.question ? "Update the meal" : "Understand this meal"}</button>
                  <button type="button" className={`${quietButtonClass} h-12`} onClick={cancelVoice}>Cancel</button>
                </div>
              </form>
            ) : null}
            {phase === "confirm" && draft ? (
              <div>
                <h3 className="text-[1.2rem] font-medium">Confirm before saving</h3>
                <label className="mt-3 block text-[13px] text-quiet" htmlFor="voice-meal">Meal</label>
                <select id="voice-meal" className={inputClass} value={draft.meal_type || ""} onChange={(event) => setDraft({ ...draft, meal_type: event.target.value })}>
                  <option value="">Choose a meal</option>
                  {meals.map((item) => <option key={item} value={item}>{mealLabel[item]}</option>)}
                </select>
                <ul className="mt-3">
                  {(draft.foods || []).map((item, index) => (
                    <li key={`${item.name}-${index}`} className="border-t border-line py-3">
                      <input className={inputClass} aria-label="Food name" value={item.name} onChange={(event) => editFood(index, "name", event.target.value)} />
                      <div className="mt-2 grid grid-cols-2 gap-2">
                        <input className={inputClass} aria-label="Quantity" value={item.quantity ?? ""} onChange={(event) => editFood(index, "quantity", event.target.value === "" ? null : Number(event.target.value))} placeholder="Quantity" />
                        <input className={inputClass} aria-label="Unit" value={item.unit || ""} onChange={(event) => editFood(index, "unit", event.target.value)} placeholder="Unit" />
                      </div>
                      <p className="mt-2 text-[12px] leading-5 text-quiet">
                        {item.portion_status === "stated" ? "Portion stated." : "Portion unknown. It will not be used in the nutrition total."}
                        {" "}{item.nutrition_note}
                      </p>
                    </li>
                  ))}
                </ul>
                {draft.daily?.water_ml ? (
                  <button type="button" className={`${quietButtonClass} mt-3 h-12`} onClick={saveHeardWater}>Save {draft.daily.water_ml} ml water</button>
                ) : null}
                {draft.daily?.steps ? (
                  <button type="button" className={`${quietButtonClass} mt-3 h-12`} onClick={saveHeardSteps}>Save {draft.daily.steps} steps</button>
                ) : null}
                {draft.daily?.sleep_note ? <p className="mt-3 text-[13px] leading-5 text-quiet">{draft.daily.sleep_note}</p> : null}
                {voiceError ? <p className="mt-3 text-[14px] text-quiet">{voiceError}</p> : null}
                <div className="mt-5 flex flex-wrap gap-2">
                  <button type="button" className={`${buttonClass} h-12`} disabled={saving || !draft.foods?.length} onClick={confirmMeal}>{saving ? "Saving…" : "Confirm and save"}</button>
                  <button type="button" className={`${quietButtonClass} h-12`} onClick={() => setPhase("review")}>Edit meal</button>
                  <button type="button" className={`${quietButtonClass} h-12`} onClick={cancelVoice}>Cancel</button>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </section>
  );
}

function Nutrient({ label, value }) {
  return (
    <div>
      <dt className="text-[12px] uppercase tracking-[0.12em] text-quiet">{label}</dt>
      <dd className="mt-1 text-[15px] font-medium">{value}</dd>
    </div>
  );
}

function shown(value, unit) {
  if (value == null) return "Not available";
  return `${value} ${unit}`;
}

function formatClock(total) {
  const minutes = String(Math.floor(total / 60)).padStart(2, "0");
  const rest = String(total % 60).padStart(2, "0");
  return `${minutes}:${rest}`;
}
