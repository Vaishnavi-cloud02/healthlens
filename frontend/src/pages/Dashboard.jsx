import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { api, errorMessage, localDateISO } from "../services/api";
import { formatLongDate, greeting } from "../utils/dates";
import { cardClass, quietButtonClass } from "../utils/ui";

export default function Dashboard() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [suggestion, setSuggestion] = useState(null);
  const [message, setMessage] = useState("");
  const today = localDateISO();

  useEffect(() => {
    let ignore = false;
    api
      .get("/api/dashboard", { params: { date: today } })
      .then((response) => {
        if (!ignore) setData(response.data);
      })
      .catch((error) => {
        if (!ignore) setMessage(errorMessage(error, "Home could not be loaded."));
      });
    api
      .get("/api/recommendations", { params: { date: today } })
      .then((response) => {
        if (!ignore) setSuggestion(response.data?.recommendations?.[0] || null);
      })
      .catch(() => {
        if (!ignore) setSuggestion(null);
      });
    return () => {
      ignore = true;
    };
  }, [today]);

  const report = data?.reports?.[0];
  const review = (data?.reports || []).filter((item) => reportReview(item.status) === "Needs review").length;

  return (
    <div>
      <p className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">{formatLongDate()}</p>
      <h1 className="mt-2 max-w-3xl text-balance text-[1.85rem] font-medium leading-[1.15] tracking-[-0.03em] sm:text-[2.15rem]">
        {user?.name ? `${greeting()}, ${user.name}` : greeting()}
      </h1>
      <p className="mt-3 max-w-xl text-[16px] leading-7 text-quiet">
        Upload a report, record today, then read what follows from those records.
      </p>
      {message ? <p className="mt-4 text-[14px] text-quiet">{message}</p> : null}

      <div className="mt-6 flex flex-wrap gap-2">
        <Link className={quietButtonClass} to="/records">Upload a report</Link>
        <Link className={quietButtonClass} to="/today">Record today</Link>
        <Link className={quietButtonClass} to="/coach">Ask the coach</Link>
      </div>

      <div className="mt-8 grid gap-3 lg:grid-cols-2">
        <section className={`${cardClass} p-5`}>
          <p className="text-[12px] font-medium uppercase tracking-[0.14em] text-quiet">Latest report</p>
          {report ? (
            <>
              <Link to="/records" className="mt-2 block text-[18px] font-medium">{report.display_name || report.name}</Link>
              <p className="mt-1 text-[14px] text-quiet">{reportReview(report.status)} · {report.report_date || "Date not on the file"}</p>
              {review ? <p className="mt-2 text-[14px] text-quiet">{review} still need review before those lines are kept.</p> : null}
            </>
          ) : (
            <p className="mt-2 text-[15px] text-quiet">{data ? "No report saved yet." : "Loading…"}</p>
          )}
        </section>
        <section className={`${cardClass} p-5`}>
          <p className="text-[12px] font-medium uppercase tracking-[0.14em] text-quiet">Today</p>
          <p className="mt-2 text-[15px] leading-6">{data ? todayLine(data) : "Loading…"}</p>
          <Link className="mt-3 inline-block text-[14px] text-sage" to="/today">Open today’s check-in</Link>
        </section>
        <section className={`${cardClass} p-5 lg:col-span-2`}>
          <p className="text-[12px] font-medium uppercase tracking-[0.14em] text-quiet">From your records</p>
          <p className="mt-2 text-[15px] leading-6">{data ? overviewNote(data) : "Loading…"}</p>
          {suggestion ? (
            <p className="mt-3 text-[15px] leading-6">
              One suggestion is ready: {suggestion.title}.{" "}
              <Link className="text-sage" to="/coach">Read it in the coach</Link>
            </p>
          ) : (
            <p className="mt-3 text-[14px] text-quiet">Suggestions stay in the coach, and only after a liked food matches something you logged.</p>
          )}
        </section>
      </div>
    </div>
  );
}

function todayLine(data) {
  const bits = [];
  bits.push(data.food_count ? `${data.food_count} meal${data.food_count === 1 ? "" : "s"}` : "Food not recorded");
  bits.push(data.water_ml == null ? "water not recorded" : `${data.water_ml} ml water`);
  if (data.sleep_minutes != null) bits.push(`${data.sleep_minutes} min sleep`);
  if (data.steps != null) bits.push(`${data.steps} steps`);
  return bits.join(" · ");
}

function overviewNote(data) {
  const confirmed = data.results || [];
  if (confirmed[0]) {
    return `${confirmed[0].test_name} ${confirmed[0].value ?? "—"} ${confirmed[0].unit || ""} is a confirmed result${confirmed[0].report_date ? ` from ${confirmed[0].report_date}` : ""}.`;
  }
  return "No confirmed laboratory result is saved yet, so nothing here is treated as a finding.";
}

function reportReview(status) {
  if (status === "extraction_failed" || status === "stored") return "Failed";
  if (status === "confirmed") return "Confirmed";
  if (status === "uploaded") return "Processing";
  if (status === "needs_review") return "Needs review";
  return "Ready";
}
