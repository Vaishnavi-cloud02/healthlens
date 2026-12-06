import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import PageHeader from "../components/PageHeader";
import { api, errorMessage } from "../services/api";
import { cardClass } from "../utils/ui";

export default function Trends({ embedded = false }) {
  const [series, setSeries] = useState([]);
  const [index, setIndex] = useState(0);
  const [message, setMessage] = useState("");

  useEffect(() => {
    api.get("/api/trends").then((response) => setSeries(response.data.series)).catch((error) => setMessage(errorMessage(error, "Trends could not be loaded.")));
  }, []);

  const current = series[index];
  const chartPoints = (current?.points || []).filter((point) => point.date && point.value != null);

  return (
    <div>
      {embedded ? (
        <h2 className="text-[15px] font-medium">Measurements over time</h2>
      ) : (
        <PageHeader title="Trends" lede="A chart is drawn only when the same confirmed test, with the same unit, has at least two dated values. A rise or fall is not called better or worse." />
      )}
      {embedded ? <p className="mt-2 max-w-xl text-[14px] leading-6 text-quiet">A chart appears when the same confirmed test and unit have two dated values. A change is not called better or worse.</p> : null}
      {message ? <p className="mt-4 text-[14px] text-quiet">{message}</p> : null}
      {series.length === 0 ? <p className={`mt-8 px-6 py-8 text-[15px] text-quiet ${cardClass}`}>No confirmed results to compare yet. Confirm the same test on two dates and a chart will appear here.</p> : null}
      {series.length > 0 ? (
        <div className="mt-8 grid gap-8 lg:grid-cols-[240px_minmax(0,1fr)]">
          <ul className="border-t border-line">
            {series.map((item, itemIndex) => (
              <li key={`${item.test_key}-${item.unit}`}>
                <button type="button" className={`block w-full rounded-xl px-3 py-2.5 text-left text-[14px] ${itemIndex === index ? "bg-wash font-medium" : "text-quiet"}`} onClick={() => setIndex(itemIndex)}>
                  {item.test_name} {item.unit ? `(${item.unit})` : ""}
                </button>
              </li>
            ))}
          </ul>
          <div>
            {chartPoints.length >= 2 ? (
              <div className={`h-72 p-3 ${cardClass}`}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartPoints}>
                    <CartesianGrid stroke="#1E3142" />
                    <XAxis dataKey="date" stroke="#B7C6D6" fontSize={12} />
                    <YAxis stroke="#B7C6D6" fontSize={12} />
                    <Tooltip contentStyle={{ background: "#101B27", border: "1px solid #1E3142", color: "#E8F1F8" }} />
                    <Line type="linear" dataKey="value" stroke="#2DD4BF" strokeWidth={2} dot={{ r: 3 }} name="Result" />
                    <Line type="linear" dataKey="range_low" stroke="#67E8F9" strokeDasharray="4 4" dot={false} name="Range low" />
                    <Line type="linear" dataKey="range_high" stroke="#67E8F9" strokeDasharray="4 4" dot={false} name="Range high" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-[15px] text-quiet">This test does not yet have two dated values, so no chart is drawn.</p>
            )}
            {current?.change_percent != null ? (
              <p className="mt-4 text-[14px] leading-6 text-quiet">Change from the previous dated value: {current.change_percent}%. This is arithmetic only.</p>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
