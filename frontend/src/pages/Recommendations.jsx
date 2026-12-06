import { useEffect, useMemo, useState } from "react";
import PageHeader from "../components/PageHeader";
import { api, errorMessage, localDateISO } from "../services/api";
import { cardClass, inputClass, quietButtonClass } from "../utils/ui";

export default function Recommendations({ embedded = false }) {
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("");
  const [ingredients, setIngredients] = useState("");
  const [swap, setSwap] = useState("");
  const [tools, setTools] = useState("");
  const date = localDateISO();

  function load() {
    return api.get("/api/recommendations", { params: { date } }).then((response) => setData(response.data));
  }

  useEffect(() => {
    load().catch((error) => setMessage(errorMessage(error, "Suggestions could not be loaded.")));
  }, []);

  async function feedback(id, action) {
    await api.post(`/api/recommendations/${id}/feedback`, { action });
    await load();
  }

  const analysis = data?.analysis;
  const items = data?.recommendations || [];
  const generated = useMemo(() => filterIdeas(items, ingredients), [items, ingredients]);
  const swaps = useMemo(() => {
    const term = swap.trim().toLowerCase();
    if (!term) return [];
    return items.filter((item) => !item.title.toLowerCase().includes(term));
  }, [items, swap]);

  return (
    <div>
      {embedded ? null : <PageHeader title="Recommendations" lede="Lifestyle ideas from what you saved today. This is not a diagnosis, a prescription, or a change to treatment." />}
      {message ? <p className="mt-4 text-[14px] text-quiet">{message}</p> : null}
      <div className="mt-10 grid gap-6 border-y border-line py-8 lg:grid-cols-2">
        <p className="max-w-xl text-[16px] leading-7">{data?.water_note}</p>
        {analysis ? (
          <p className="text-[15px] leading-7 text-quiet">{analysis.summary}</p>
        ) : <p className="text-[15px] text-quiet">Loading today’s log.</p>}
      </div>
      {data?.activity_note ? <p className="mt-6 max-w-2xl text-[15px] leading-7">{data.activity_note}</p> : null}
      <div className="mt-4">
        {items.length === 0 ? <p className="py-6 text-[15px] text-quiet">Nothing to suggest from today's saved log. Ideas appear only when a liked food matches a meal you already logged.</p> : null}
        {items.map((item) => (
          <article key={item.id} className={`${cardClass} mb-4 px-5 py-5`}>
            <h2 className="text-[1.35rem] font-medium tracking-[-0.03em]">{item.title}</h2>
            <p className="mt-2 text-[14px] text-quiet">{item.gap}</p>
            {item.status === "saved" ? <p className="mt-2 text-[13px] text-sage-deep">Saved</p> : null}
            {item.status === "useful" ? <p className="mt-2 text-[13px] text-sage-deep">Marked useful</p> : null}
            <p className="mt-3 max-w-2xl text-[15px] leading-7">{item.reason}</p>
            <RecipeText text={item.details} />
            <p className="mt-3 max-w-2xl text-[14px] leading-6 text-quiet">{item.nutrition_note}</p>
            <p className="mt-2 max-w-2xl text-[14px] leading-6 text-quiet">{item.precaution}</p>
            {item.source ? (
              <p className="mt-3 text-[13px] leading-5 text-quiet">
                {item.source.organization}. {item.source.title}. Accessed {item.source.accessed_on}.{" "}
                <a className="text-sage-deep" href={item.source.url} target="_blank" rel="noreferrer">{item.source.url}</a>
              </p>
            ) : null}
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" className={quietButtonClass} onClick={() => feedback(item.id, "useful")}>Useful</button>
              <button type="button" className={quietButtonClass} onClick={() => feedback(item.id, "save")}>Save</button>
              <button type="button" className={quietButtonClass} onClick={() => feedback(item.id, "dismiss")}>Dismiss</button>
              <button type="button" className={quietButtonClass} onClick={() => feedback(item.id, "dislike")}>Dislike this food</button>
            </div>
          </article>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <button type="button" className={quietButtonClass} onClick={() => setTools(tools === "generate" ? "" : "generate")}>Meal from ingredients</button>
        <button type="button" className={quietButtonClass} onClick={() => setTools(tools === "swap" ? "" : "swap")}>Another option</button>
      </div>
      {tools === "generate" ? (
        <div className={`${cardClass} mt-3 p-4`}>
          <label className="text-[13px] text-quiet" htmlFor="ingredients">Ingredients you have</label>
          <input id="ingredients" className={inputClass} value={ingredients} onChange={(event) => setIngredients(event.target.value)} placeholder="dal, oats, spinach" />
          <ul className="mt-3 grid gap-2">
            {generated.length === 0 ? <li className="text-[14px] text-quiet">None of today’s suggestions name those ingredients. Nothing new is invented.</li> : null}
            {generated.map((item) => <li key={item.id} className="text-[14px]">{item.title}</li>)}
          </ul>
        </div>
      ) : null}
      {tools === "swap" ? (
        <div className={`${cardClass} mt-3 p-4`}>
          <label className="text-[13px] text-quiet" htmlFor="swap">A food you already eat</label>
          <input id="swap" className={inputClass} value={swap} onChange={(event) => setSwap(event.target.value)} placeholder="rice" />
          <ul className="mt-3 grid gap-2">
            {!swap.trim() ? <li className="text-[14px] text-quiet">Type a food to see other ideas from today’s list.</li> : null}
            {swap.trim() && swaps.length === 0 ? <li className="text-[14px] text-quiet">No other idea is available from today’s likes and log.</li> : null}
            {swaps.map((item) => (
              <li key={item.id}>
                <p className="text-[14px] font-medium">{item.title}</p>
                <p className="text-[13px] text-quiet">{item.reason}</p>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function filterIdeas(items, ingredients) {
  const words = ingredients.toLowerCase().split(/[^a-z]+/).filter((word) => word.length > 2);
  if (!words.length) return items;
  return items.filter((item) => words.some((word) => `${item.title} ${item.reason} ${item.details || ""}`.toLowerCase().includes(word)));
}

function RecipeText({ text }) {
  const value = text || "";
  const marker = "Preparation:";
  if (!value.startsWith("Ingredients:") || !value.includes(marker)) {
    return <p className="mt-3 max-w-2xl text-[15px] leading-7">{value}</p>;
  }
  const [ingredients, steps] = value.split(marker);
  return (
    <div className="mt-3 max-w-2xl text-[15px] leading-7">
      <p>{ingredients.trim()}</p>
      <p className="mt-2">Preparation: {steps.trim()}</p>
    </div>
  );
}
