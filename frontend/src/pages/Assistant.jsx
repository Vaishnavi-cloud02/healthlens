import { useEffect, useState } from "react";
import PageHeader from "../components/PageHeader";
import { api, errorMessage, localDateISO } from "../services/api";
import { buttonClass, cardClass, inputClass } from "../utils/ui";

export default function Assistant({ embedded = false }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);

  useEffect(() => {
    api.get("/api/assistant/messages").then((response) => setMessages(response.data.messages)).catch((error) => setMessage(errorMessage(error, "The assistant could not be opened.")));
  }, []);

  async function send(event) {
    event.preventDefault();
    setPending(true);
    setMessage("");
    try {
      const response = await api.post("/api/assistant/messages", { message: text, date: localDateISO() }, { timeout: 120000 });
      setMessages((current) => [...current, { id: `local-${Date.now()}`, role: "user", body: text }, response.data]);
      setText("");
    } catch (error) {
      setMessage(errorMessage(error, "The question could not be sent."));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={embedded ? "" : "mx-auto max-w-2xl"}>
      {embedded ? null : <PageHeader title="Assistant" lede="Answers come from your saved reports, food, water, and activity. A local language model is added only when Ollama is running and OLLAMA_MODEL is set. This is not a diagnosis." />}
      <div className={`mt-8 flex min-h-64 flex-col gap-3 p-5 ${cardClass}`}>
        {messages.length === 0 ? <p className="text-[15px] leading-7 text-quiet">No questions yet. Ask about a confirmed result, today’s food, or today’s water.</p> : null}
        {messages.map((item) => (
          <article key={item.id} className={item.role === "user" ? "ml-8 rounded-2xl bg-wash px-4 py-3" : "mr-8 rounded-2xl border border-line px-4 py-3"}>
            <p className="text-[12px] font-medium uppercase tracking-[0.12em] text-quiet">{item.role === "user" ? "You" : "HealthLens"}</p>
            <p className="mt-2 whitespace-pre-wrap text-[15px] leading-7">{item.body}</p>
          </article>
        ))}
      </div>
      <div className="mt-4 flex gap-2 overflow-x-auto pb-1">
        {["What confirmed results are saved?", "What did I log for food today?", "Is there enough history to compare a test?"].map((prompt) => (
          <button key={prompt} type="button" className="shrink-0 rounded-full border border-line px-3 py-1.5 text-[13px] text-quiet" onClick={() => setText(prompt)}>{prompt}</button>
        ))}
      </div>
      <form className={`mt-4 p-4 ${cardClass}`} onSubmit={send}>
        <label className="text-[13px] text-quiet" htmlFor="assistant-message">Message</label>
        <textarea id="assistant-message" rows={3} className={inputClass} value={text} onChange={(event) => setText(event.target.value)} />
        {message ? <p className="mt-3 text-[14px] text-quiet">{message}</p> : null}
        <button className={`${buttonClass} mt-4`} type="submit" disabled={pending}>Send</button>
      </form>
    </div>
  );
}
