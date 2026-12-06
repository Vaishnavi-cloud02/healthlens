import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { api, errorMessage, localDateISO } from "../services/api";
import { formatLongDate } from "../utils/dates";
import { buttonClass, cardClass } from "../utils/ui";

export default function CheckIn() {
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("");
  const date = localDateISO();

  function load() {
    return api.get("/api/checkins", { params: { date } }).then((response) => setData(response.data));
  }

  useEffect(() => {
    load().catch((error) => setMessage(errorMessage(error, "Today's check-in could not be loaded.")));
  }, []);

  async function submit() {
    setMessage("");
    try {
      const response = await api.post("/api/checkins", { date });
      setData(response.data);
    } catch (error) {
      setMessage(errorMessage(error, "The check-in could not be saved."));
    }
  }

  return (
    <div>
      <PageHeader eyebrow={formatLongDate()} title="Check-in" lede="This saves the food, water, and activity already logged for today and writes a summary from those records. A missing reading stays blank." />
      {message ? <p className="mt-4 text-[14px] text-quiet">{message}</p> : null}
      <ol className={`mt-8 px-5 ${cardClass}`}>
        <Item n="01" title="Activity and sleep" status={activityStatus(data)} body={data?.activity || "Steps, sleep, and exercise appear here after you save them. Health Connect stays not connected."} link="/devices" linkLabel="Enter activity" />
        <Item n="02" title="Food" status={data?.food_count ? `${data.food_count} saved` : "Not recorded"} body="Meals are added in the food log." link="/nutrition" linkLabel="Open the food log" />
        <Item n="03" title="Water" status={data?.water_count ? `${data.water_count} saved` : "Not recorded"} body="Drinks are added in the water log." link="/hydration" linkLabel="Open the water log" />
        <Item n="04" title="Review" status={data?.submitted ? "Submitted" : "Not submitted"} body={data?.summary || "Submit after the entries above look right. You can submit again later and the summary is rewritten."} />
      </ol>
      <button className={`${buttonClass} mt-6`} type="button" onClick={submit}>{data?.submitted ? "Update check-in" : "Submit check-in"}</button>
    </div>
  );
}

function activityStatus(data) {
  if (!data) return "Loading";
  if (data.steps == null && data.sleep_minutes == null && data.exercise_minutes == null) return "Not recorded";
  const bits = [];
  if (data.steps != null) bits.push(`${data.steps} steps`);
  if (data.sleep_minutes != null) bits.push(`${data.sleep_minutes} min sleep`);
  if (data.exercise_minutes != null) bits.push(`${data.exercise_minutes} min exercise`);
  return bits.join(" · ");
}

function Item({ n, title, status, body, link, linkLabel }) {
  return (
    <li className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-3 border-b border-line py-5">
      <span className="text-[13px] text-quiet">{n}</span>
      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="text-[16px] font-medium">{title}</h2>
          <p className="text-[13px] text-quiet">{status}</p>
        </div>
        <p className="mt-2 max-w-xl text-[15px] leading-7 text-quiet">{body}</p>
        {link ? <p className="mt-2"><Link className="text-[15px] text-sage-deep" to={link}>{linkLabel}</Link></p> : null}
      </div>
    </li>
  );
}
