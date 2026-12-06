import { useEffect, useState } from "react";
import { Metric } from "../components/Frame";
import PageHeader from "../components/PageHeader";
import { api, errorMessage, localDateISO } from "../services/api";
import { cardClass } from "../utils/ui";
import Trends from "./Trends";

export default function Insights() {
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    api
      .get("/api/insights", { params: { date: localDateISO() } })
      .then((response) => setData(response.data))
      .catch((error) => setMessage(errorMessage(error, "Weekly insights could not be loaded.")));
  }, []);

  return (
    <div>
      <PageHeader title="Insights" lede="Charts and the week update from confirmed results and saved days. A missing day is left out, not treated as zero." />
      <div className="mt-8">
        <Trends embedded />
      </div>
      <h2 className="mt-12 text-[15px] font-medium">This week</h2>
      {message ? <p className="mt-4 text-[14px] text-quiet">{message}</p> : null}
      <section className="mt-8 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className={`${cardClass} px-5 py-5`}><Metric label="Range" value={data ? data.start.slice(5) : "…"} detail={data ? `to ${data.end}` : "Loading"} /></div>
        <div className={`${cardClass} px-5 py-5`}><Metric label="Food" value={data ? String(data.food_logged_days) : "…"} detail="days with a log" /></div>
        <div className={`${cardClass} px-5 py-5`}><Metric label="Water" value={data ? String(data.water_recorded_days) : "…"} detail="days recorded" /></div>
        <div className={`${cardClass} px-5 py-5`}><Metric label="Average" value={data?.average_water_ml == null ? "—" : String(data.average_water_ml)} detail={data?.average_water_ml == null ? "Not enough days" : "ml on recorded days"} /></div>
      </section>
      <div className="mt-2">
        <Row title="Activity" detail={data?.steps_text || "Loading the week."} />
        <Row title="Sleep" detail={data?.sleep_text || "Loading the week."} />
        <Row title="Exercise" detail={data?.exercise_text || "Loading the week."} />
        <Row title="Calories" detail={data?.calories_text || "Loading the week."} />
        <Row title="Summary" detail={data?.text || "Loading the week."} />
      </div>
    </div>
  );
}

function Row({ title, detail }) {
  return (
    <section className="grid gap-2 border-b border-line py-5 sm:grid-cols-[200px_minmax(0,1fr)]">
      <h2 className="text-[15px] font-medium">{title}</h2>
      <p className="max-w-xl text-[15px] leading-7 text-quiet">{detail}</p>
    </section>
  );
}
