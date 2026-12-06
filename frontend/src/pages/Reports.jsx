import { useEffect, useState } from "react";
import PageHeader from "../components/PageHeader";
import { api, errorMessage } from "../services/api";
import { buttonClass, cardClass, inputClass, quietButtonClass } from "../utils/ui";

const categories = ["All", "Laboratory", "Imaging", "Clinical note", "Discharge", "Other"];
const cellClass = "w-full rounded-lg border border-line bg-paper px-2 py-1.5 text-[14px] text-ink outline-none focus:border-sage";

export default function Reports() {
  const [reports, setReports] = useState([]);
  const [category, setCategory] = useState("All");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(null);
  const [message, setMessage] = useState("");
  const [file, setFile] = useState(null);
  const [uploadCategory, setUploadCategory] = useState("Laboratory");
  const [uploading, setUploading] = useState(false);
  const [draft, setDraft] = useState({ test_name: "", value: "", unit: "", range_low: "", range_high: "" });
  const [explanation, setExplanation] = useState("");
  const [explaining, setExplaining] = useState(false);
  const [editing, setEditing] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [focusId, setFocusId] = useState(null);
  const [series, setSeries] = useState([]);

  async function load(nextCategory = category, nextQuery = query) {
    const { data } = await api.get("/api/reports", { params: { category: nextCategory, q: nextQuery } });
    setReports(data.reports);
  }

  useEffect(() => {
    load().catch((error) => setMessage(errorMessage(error, "Reports could not be loaded.")));
  }, []);

  useEffect(() => {
    if (!selected?.id) {
      setPreviewUrl("");
      return undefined;
    }
    const name = (selected.name || "").toLowerCase();
    if (!name.endsWith(".pdf") && !name.endsWith(".png") && !name.endsWith(".jpg") && !name.endsWith(".jpeg")) {
      setPreviewUrl("");
      return undefined;
    }
    let url = "";
    let ignore = false;
    api.get(`/api/reports/${selected.id}/file`, { responseType: "blob" }).then((response) => {
      if (ignore) return;
      url = URL.createObjectURL(response.data);
      setPreviewUrl(url);
    }).catch(() => {
      if (!ignore) setPreviewUrl("");
    });
    return () => {
      ignore = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [selected?.id]);

  useEffect(() => {
    if (!selected?.id) {
      setSeries([]);
      return undefined;
    }
    let ignore = false;
    api.get("/api/trends").then((response) => {
      if (!ignore) setSeries(response.data.series || []);
    }).catch(() => {
      if (!ignore) setSeries([]);
    });
    return () => {
      ignore = true;
    };
  }, [selected?.id]);

  async function upload(event) {
    event.preventDefault();
    if (!file || uploading) return;
    const body = new FormData();
    body.append("file", file);
    body.append("category", uploadCategory);
    setMessage("");
    setUploading(true);
    try {
      const { data } = await api.post("/api/reports", body);
      setSelected(data);
      setExplanation("");
      setEditing(null);
      setFile(null);
      if (data.message) setMessage(data.message);
      await load();
    } catch (error) {
      setMessage(errorMessage(error, "The file could not be saved."));
    } finally {
      setUploading(false);
    }
  }

  async function openReport(id) {
    const { data } = await api.get(`/api/reports/${id}`);
    setSelected(data);
    setExplanation("");
    setEditing(null);
    setFocusId(null);
    setMessage("");
  }

  async function explain() {
    setExplaining(true);
    setMessage("");
    try {
      const { data } = await api.post(`/api/reports/${selected.id}/explain`, {}, { timeout: 120000 });
      setExplanation(data.text);
    } catch (error) {
      setMessage(errorMessage(error, "The explanation could not be written."));
    } finally {
      setExplaining(false);
    }
  }

  async function saveResult(event) {
    event.preventDefault();
    const { data } = await api.post(`/api/reports/${selected.id}/results`, blankToNull(draft));
    setSelected({ ...selected, results: [...selected.results, data], status: "needs_review" });
    setDraft({ test_name: "", value: "", unit: "", range_low: "", range_high: "" });
    setShowAdd(false);
  }

  function patchRow(id, patch) {
    setSelected({
      ...selected,
      results: selected.results.map((row) => (row.id === id ? { ...row, ...patch } : row)),
    });
  }

  async function saveRow(result) {
    const { data } = await api.put(`/api/reports/${selected.id}/results/${result.id}`, rowPayload(result));
    setSelected({
      ...selected,
      results: selected.results.map((row) => (row.id === data.id ? data : row)),
    });
    return data;
  }

  async function confirmOne(result) {
    setMessage("");
    try {
      await saveRow(result);
      const { data } = await api.post(`/api/reports/${selected.id}/results/${result.id}/confirm`);
      setSelected(data);
      setEditing(null);
      await load();
    } catch (error) {
      setMessage(errorMessage(error, "This line could not be confirmed."));
    }
  }

  async function confirm() {
    setMessage("");
    try {
      for (const result of selected.results) {
        await api.put(`/api/reports/${selected.id}/results/${result.id}`, rowPayload(result));
      }
      const { data } = await api.post(`/api/reports/${selected.id}/confirm`);
      setSelected(data);
      setEditing(null);
      await load();
    } catch (error) {
      setMessage(errorMessage(error, "The report could not be confirmed."));
    }
  }

  async function saveDates() {
    setMessage("");
    try {
      const { data } = await api.put(`/api/reports/${selected.id}`, {
        report_date: selected.report_date || null,
        collection_date: selected.collection_date || null,
        generated_on: selected.generated_on || null,
        registered_on: selected.registered_on || null,
      });
      setSelected({ ...data, results: data.results });
    } catch (error) {
      setMessage(errorMessage(error, "The date could not be saved."));
    }
  }

  async function remove(id) {
    if (!window.confirm("Delete this report? The file and its saved lines will be removed.")) return;
    await api.delete(`/api/reports/${id}`);
    if (selected?.id === id) setSelected(null);
    await load();
  }

  async function download(report) {
    const response = await api.get(`/api/reports/${report.id}/file`, { responseType: "blob" });
    const url = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = report.name;
    link.click();
    URL.revokeObjectURL(url);
  }

  const canExplain = Boolean(selected?.results?.some((result) => result.confirmed));
  const verified = selected?.results?.filter((result) => result.confirmed).length || 0;
  const total = selected?.results?.length || 0;
  const groups = groupResults(selected?.results || []);

  return (
    <div>
      <PageHeader title="Health Records" lede="Upload a laboratory report, review the measurements that were read from it, and confirm the lines you want kept." />
      {message ? <p className="mt-4 max-w-2xl text-[14px] leading-6 text-quiet">{message}</p> : null}

      {selected ? (
        <ReportDetail
          report={selected}
          groups={groups}
          verified={verified}
          total={total}
          previewUrl={previewUrl}
          focusId={focusId}
          setFocusId={setFocusId}
          series={series}
          editing={editing}
          setEditing={setEditing}
          patchRow={patchRow}
          confirmOne={confirmOne}
          confirm={confirm}
          saveDates={saveDates}
          setSelected={setSelected}
          explain={explain}
          explaining={explaining}
          canExplain={canExplain}
          explanation={explanation}
          showAdd={showAdd}
          setShowAdd={setShowAdd}
          draft={draft}
          setDraft={setDraft}
          saveResult={saveResult}
          onBack={() => { setSelected(null); setExplanation(""); setEditing(null); }}
          onDownload={() => download(selected)}
          onDelete={() => remove(selected.id)}
        />
      ) : (
        <ReportList
          reports={reports}
          category={category}
          query={query}
          file={file}
          uploadCategory={uploadCategory}
          uploading={uploading}
          onQuery={(value) => { setQuery(value); load(category, value).catch(() => {}); }}
          onCategory={(value) => { setCategory(value); load(value, query); }}
          onFile={setFile}
          onUploadCategory={setUploadCategory}
          onUpload={upload}
          onOpen={openReport}
          onDownload={download}
          onDelete={remove}
        />
      )}
    </div>
  );
}

function ReportList({ reports, category, query, file, uploadCategory, uploading, onQuery, onCategory, onFile, onUploadCategory, onUpload, onOpen, onDownload, onDelete }) {
  return (
    <div>
      <form
        className={`mt-8 flex flex-col gap-4 p-4 sm:flex-row sm:items-end ${cardClass}`}
        onSubmit={onUpload}
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault();
          onFile(event.dataTransfer.files?.[0] || null);
        }}
      >
        <div className="min-w-0 flex-1">
          <label className="text-[13px] text-quiet" htmlFor="report-file">Upload a report. PDF, JPG, or PNG. Drop a file here or choose one.</label>
          <input id="report-file" className={inputClass} type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(event) => onFile(event.target.files?.[0] || null)} />
          {file ? <p className="mt-2 truncate text-[13px] text-quiet">{file.name}</p> : null}
        </div>
        <div className="sm:w-44">
          <label className="text-[13px] text-quiet" htmlFor="upload-category">Category</label>
          <select id="upload-category" className={inputClass} value={uploadCategory} onChange={(event) => onUploadCategory(event.target.value)}>
            {categories.filter((item) => item !== "All").map((item) => <option key={item}>{item}</option>)}
          </select>
        </div>
        <button className={buttonClass} type="submit" disabled={uploading || !file}>{uploading ? "Uploading…" : "Upload"}</button>
      </form>

      <div className="mt-8 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <label className="block max-w-sm flex-1 text-[13px] text-quiet" htmlFor="report-search">
          Search
          <input id="report-search" className={inputClass} value={query} placeholder="Name, date, or test" onChange={(event) => onQuery(event.target.value)} />
        </label>
        <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Category">
          {categories.map((item) => (
            <button key={item} type="button" role="radio" aria-checked={category === item} className={`rounded-full border px-3 py-1.5 text-[13px] ${category === item ? "border-sage bg-wash font-medium" : "border-line text-quiet"}`} onClick={() => onCategory(item)}>{item}</button>
          ))}
        </div>
      </div>

      <ul className="mt-6 grid gap-3">
        {reports.length === 0 ? <li className={`${cardClass} px-5 py-8 text-[15px] text-quiet`}>No reports match.</li> : null}
        {reports.map((report) => (
          <li key={report.id} className={cardClass}>
            <div className="flex flex-col gap-4 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
              <button type="button" className="min-w-0 text-left" onClick={() => onOpen(report.id)}>
                <span className="block truncate text-[16px] font-medium">{report.display_name || report.name}</span>
                <span className="mt-1 block text-[13px] text-quiet">
                  {report.category} · Report date {report.report_date || "not found"} · Uploaded {uploadedOn(report.created_at)} · {report.result_count || 0} results{report.page_count ? ` · ${report.page_count} pages` : ""}
                </span>
              </button>
              <div className="flex flex-wrap items-center gap-2">
                <StatusPill label={processLabel(report.status)} />
                <StatusPill label={reviewLabel(report)} />
                <button type="button" className="px-2 text-[13px] font-medium text-sage-deep" onClick={() => onOpen(report.id)}>View</button>
                <button type="button" className="px-2 text-[13px] text-sage-deep" onClick={() => onDownload(report)}>Download</button>
                <button type="button" className="px-2 text-[13px] text-quiet" onClick={() => onDelete(report.id)}>Delete</button>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ReportDetail({ report, groups, verified, total, previewUrl, focusId, setFocusId, series, editing, setEditing, patchRow, confirmOne, confirm, saveDates, setSelected, explain, explaining, canExplain, explanation, showAdd, setShowAdd, draft, setDraft, saveResult, onBack, onDownload, onDelete }) {
  const isPdf = (report.name || "").toLowerCase().endsWith(".pdf");
  const highlights = highlightResults(report.results || []);
  const focused = (report.results || []).find((result) => result.id === focusId) || null;
  const history = focused ? historyFor(focused, series) : [];
  return (
    <div className="mt-8">
      <button type="button" className="text-[14px] text-sage-deep" onClick={onBack}>Back to reports</button>
      <div className="mt-4 flex flex-col gap-4 border-b border-line pb-6 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h2 className="truncate text-[1.7rem] font-medium tracking-[-0.03em]">{report.display_name || report.patient_name || "Report"}</h2>
          <dl className="mt-4 grid gap-3 text-[14px] sm:grid-cols-2 lg:grid-cols-3">
            <Fact label="Patient" value={report.patient_name || "Not printed"} />
            <Fact label="Category" value={report.category} />
            <Fact label="Laboratory" value={report.laboratory_name || "Not printed"} />
            <Fact label="Report date" value={report.generated_on || report.report_date || "Not found"} />
            <Fact label="Collection date" value={report.collection_date || "Not found"} />
            <Fact label="Verification" value={total ? `${verified} of ${total} verified` : "No measurements"} />
          </dl>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusPill label={processLabel(report.status)} />
          <StatusPill label={reviewLabel(report)} />
          <button type="button" className={quietButtonClass} onClick={onDownload}>Download</button>
          <button type="button" className={quietButtonClass} onClick={onDelete}>Delete</button>
        </div>
      </div>

      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <Fact label="Extracted results" value={String(total)} />
        <Fact label="Verified" value={String(verified)} />
        <Fact label="Need review" value={String(Math.max(total - verified, 0))} />
      </div>
      {total ? <p className="mt-4 text-[14px] text-quiet">{verified} of {total} results verified</p> : null}

      {highlights.length ? (
        <ul className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {highlights.map((result) => (
            <li key={result.id}>
              <button type="button" className={`${cardClass} w-full px-4 py-3 text-left`} onClick={() => setFocusId(result.id)}>
                <p className="text-[13px] text-quiet">{result.label}</p>
                <p className="mt-1 text-[1.15rem] font-medium">{result.value == null ? "Value not found" : result.value} <span className="text-[14px] font-normal text-quiet">{result.unit}</span></p>
                <p className="mt-1 text-[12px] text-quiet">{result.range_text || rangeFallback(result) || "Range not printed"}</p>
                <span className="mt-2 inline-flex"><StatusPill label={rangeStatus(result)} /></span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}

      {focused ? <TestDetail result={focused} history={history} onClose={() => setFocusId(null)} /> : null}

      <div className="mt-8 grid items-start gap-8 lg:grid-cols-[minmax(0,1.15fr)_minmax(260px,0.85fr)]">
        <div>
          <h3 className="text-[15px] font-medium">Review extracted results</h3>
          <p className="mt-1 text-[13px] leading-6 text-quiet">Correct a name, value, unit, range, or status before you confirm it. Unconfirmed lines stay out of trends.</p>
          {groups.length === 0 ? <p className="mt-4 text-[15px] text-quiet">No measurements were extracted. Add a line only if you can read it on the report.</p> : null}
          {groups.map((group) => (
            <details key={group.name} open className="border-b border-line py-3">
              <summary className="cursor-pointer text-[15px] font-medium">{sectionTitle(group.name)} · {group.rows.length}</summary>
              <ul className="mt-3 grid gap-3">
                {group.rows.map((result) => (
                  <Measurement
                    key={result.id}
                    result={result}
                    editing={editing === result.id}
                    selected={focusId === result.id}
                    onSelect={() => setFocusId(result.id)}
                    onEdit={() => setEditing(result.id)}
                    onCancel={() => setEditing(null)}
                    onChange={(patch) => patchRow(result.id, patch)}
                    onConfirm={() => confirmOne(result)}
                  />
                ))}
              </ul>
            </details>
          ))}

          <div className="mt-6">
            <button type="button" className="text-[14px] text-sage-deep" onClick={() => setShowAdd((value) => !value)}>{showAdd ? "Hide extra line" : "Add a measurement you can read"}</button>
            {showAdd ? (
              <form className="mt-3 grid gap-3 sm:grid-cols-2" onSubmit={saveResult}>
                <input className={inputClass} placeholder="Test" aria-label="Test name" value={draft.test_name} onChange={(event) => setDraft({ ...draft, test_name: event.target.value })} />
                <input className={inputClass} placeholder="Value" aria-label="Value" value={draft.value} onChange={(event) => setDraft({ ...draft, value: event.target.value })} />
                <input className={inputClass} placeholder="Unit" aria-label="Unit" value={draft.unit} onChange={(event) => setDraft({ ...draft, unit: event.target.value })} />
                <input className={inputClass} placeholder="Low" aria-label="Range low" value={draft.range_low} onChange={(event) => setDraft({ ...draft, range_low: event.target.value })} />
                <input className={inputClass} placeholder="High" aria-label="Range high" value={draft.range_high} onChange={(event) => setDraft({ ...draft, range_high: event.target.value })} />
                <button className={quietButtonClass} type="submit">Add result</button>
              </form>
            ) : null}
          </div>

          <div className="mt-8 border-t border-line pt-5">
            <p className="max-w-xl text-[14px] leading-6 text-quiet">Confirm all only after you have looked through the measurements above. Nothing is confirmed automatically.</p>
            <div className="mt-4 flex flex-wrap gap-3">
              <button className={buttonClass} type="button" onClick={confirm} disabled={!total}>Confirm all after review</button>
              <button className={quietButtonClass} type="button" onClick={explain} disabled={explaining || !canExplain}>
                {explaining ? "Writing explanation…" : "Explain with local model"}
              </button>
            </div>
            {!canExplain ? <p className="mt-3 text-[13px] text-quiet">Confirm a result before asking the local model.</p> : null}
            {explanation ? <p className="mt-4 max-w-2xl whitespace-pre-wrap text-[15px] leading-7">{explanation}</p> : null}
          </div>

          <details className="mt-8">
            <summary className="cursor-pointer text-[14px] font-medium">Correct the dates</summary>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <DateField label="Collection date" value={report.collection_date} onChange={(value) => setSelected({ ...report, collection_date: value })} />
              <DateField label="Report date" value={report.generated_on} onChange={(value) => setSelected({ ...report, generated_on: value })} />
              <DateField label="Registration date" value={report.registered_on} onChange={(value) => setSelected({ ...report, registered_on: value })} />
              <DateField label="Date used for this report" value={report.report_date} onChange={(value) => setSelected({ ...report, report_date: value })} />
            </div>
            <button className={`${quietButtonClass} mt-3`} type="button" onClick={saveDates}>Save dates</button>
          </details>
        </div>

        <aside className={`${cardClass} p-4 lg:sticky lg:top-4`}>
          <h3 className="text-[14px] font-medium">Original report</h3>
          {previewUrl && isPdf ? <iframe title="Original report" className="mt-3 h-[480px] w-full border border-line bg-white" src={previewUrl} /> : null}
          {previewUrl && !isPdf ? <img alt="Uploaded report" className="mt-3 max-h-[480px] w-full object-contain" src={previewUrl} /> : null}
          {!previewUrl ? <p className="mt-3 text-[14px] text-quiet">The original file preview is not available in this view. You can still download it.</p> : null}
          <details className="mt-4">
            <summary className="cursor-pointer text-[14px]">Extracted text</summary>
            {report.extracted_text ? <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap text-[12px] leading-5 text-quiet">{report.extracted_text}</pre> : <p className="mt-3 text-[14px] text-quiet">No text could be read from this file.</p>}
          </details>
        </aside>
      </div>
    </div>
  );
}

function Measurement({ result, editing, selected, onSelect, onEdit, onCancel, onChange, onConfirm }) {
  const flag = rangeStatus(result);
  const check = verificationLabel(result);
  return (
    <li className={`${cardClass} px-4 py-3 ${selected ? "ring-1 ring-sage" : ""}`}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <button type="button" className="min-w-0 text-left" onClick={onSelect}>
          <p className="text-[15px] font-medium">{result.test_name}</p>
          <p className="mt-1 text-[14px] text-ink">
            {result.value == null || result.value === "" ? "Value not found" : result.value} {result.unit || ""}
          </p>
          <p className="mt-1 text-[13px] text-quiet">Reference range {result.range_text || rangeFallback(result) || "not printed"}</p>
        </button>
        <div className="flex flex-wrap gap-2">
          <StatusPill label={flag} />
          <StatusPill label={check} />
        </div>
      </div>
      {editing ? (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <input className={cellClass} aria-label="Test name" value={result.test_name} onChange={(event) => onChange({ test_name: event.target.value })} />
          <input className={cellClass} aria-label="Result" value={result.value ?? ""} onChange={(event) => onChange({ value: event.target.value })} />
          <input className={cellClass} aria-label="Unit" value={result.unit || ""} onChange={(event) => onChange({ unit: event.target.value })} />
          <input className={cellClass} aria-label="Reference range" value={result.range_text || rangeFallback(result)} onChange={(event) => onChange({ range_text: event.target.value })} />
          <input className={cellClass} aria-label="Status" value={result.result_status || ""} onChange={(event) => onChange({ result_status: event.target.value })} />
          <div className="flex gap-3 pt-1">
            <button className="text-[13px] text-sage-deep" type="button" onClick={onConfirm}>Confirm</button>
            <button className="text-[13px] text-quiet" type="button" onClick={onCancel}>Cancel</button>
          </div>
        </div>
      ) : (
        <div className="mt-3 flex gap-4">
          <button className="text-[13px] text-sage-deep" type="button" onClick={onConfirm}>Confirm</button>
          <button className="text-[13px] text-quiet" type="button" onClick={onEdit}>Edit</button>
        </div>
      )}
    </li>
  );
}

function Fact({ label, value }) {
  return (
    <div>
      <dt className="text-[12px] uppercase tracking-[0.12em] text-quiet">{label}</dt>
      <dd className="mt-1 text-[15px]">{value}</dd>
    </div>
  );
}

function StatusPill({ label }) {
  const marked = label === "Above range" || label === "Below range" || label === "Needs review" || label === "Failed";
  const tone = marked ? "border-sage-deep bg-wash font-medium" : "border-line bg-paper";
  return <span className={`inline-flex items-center rounded-full border px-2 py-1 text-[12px] text-ink ${tone}`}>{label}</span>;
}

function DateField({ label, value, onChange }) {
  const id = label.toLowerCase().replace(/\s+/g, "-");
  return (
    <div>
      <label className="text-[13px] text-quiet" htmlFor={id}>{label}</label>
      <input id={id} className={inputClass} type="date" value={value || ""} onChange={(event) => onChange(event.target.value)} />
    </div>
  );
}

function processLabel(status) {
  if (status === "extraction_failed" || status === "stored") return "Failed";
  if (status === "uploaded") return "Processing";
  return "Ready";
}

function reviewLabel(report) {
  if (report.status === "extraction_failed" || report.status === "stored") return "Failed";
  if (!report.result_count) return "Needs review";
  if (report.confirmed_count === report.result_count) return "Confirmed";
  return "Needs review";
}

function rangeStatus(result) {
  if (result.value == null || result.value === "") return "Not assessed";
  const status = (result.result_status || "").trim().toLowerCase();
  if (status === "high" || status.includes("upper")) return "Above range";
  if (status === "low") return "Below range";
  if (status === "normal") return "Within range";
  if (result.range_low != null && Number(result.value) < Number(result.range_low)) return "Below range";
  if (result.range_high != null && Number(result.value) > Number(result.range_high)) return "Above range";
  if (result.range_low != null || result.range_high != null) return "Within range";
  return "Not assessed";
}

function sectionTitle(name) {
  const titles = {
    CBC: "Complete Blood Count",
    "Blood Sugar": "Blood Sugar",
    "Lipid Profile": "Lipid Profile",
    "Liver Function": "Liver Function",
    "Kidney Function": "Kidney Function",
    "Vitamin Profile": "Vitamin Profile",
    "Iron Profile": "Iron Profile",
    "Thyroid Profile": "Thyroid Profile",
    Electrolytes: "Electrolytes",
    "Urine Examination": "Urine Examination",
    "Other results": "Other Tests",
  };
  return titles[name] || name;
}

function highlightResults(results) {
  const wanted = [
    ["hemoglobin", "Haemoglobin"],
    ["rbccount", "RBC count"],
    ["hba1c", "HbA1c"],
    ["fastingbloodglucose", "Fasting glucose"],
    ["totalcholesterol", "Cholesterol"],
    ["ldlcholesterol", "LDL"],
    ["hdlcholesterol", "HDL"],
    ["serumiron", "Serum iron"],
    ["sodium", "Sodium"],
    ["tsh", "TSH"],
  ];
  const found = [];
  for (const [key, label] of wanted) {
    const result = results.find((item) => keyOf(item.test_name) === key);
    if (result) found.push({ ...result, label });
  }
  return found;
}

function keyOf(name) {
  return String(name || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}

function historyFor(result, series) {
  const match = (series || []).find((item) => keyOf(item.test_name) === keyOf(result.test_name) && (item.unit || "") === (result.unit || ""));
  return (match?.points || []).filter((point) => point.date && point.value != null);
}

function TestDetail({ result, history, onClose }) {
  return (
    <section className={`${cardClass} mt-6 p-5`}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <h3 className="text-[1.15rem] font-medium">{result.test_name}</h3>
          <p className="mt-1 text-[15px]">{result.value == null ? "Value not found" : `${result.value} ${result.unit || ""}`}</p>
        </div>
        <button type="button" className="text-[13px] text-quiet" onClick={onClose}>Close</button>
      </div>
      <p className="mt-3 text-[14px] text-quiet">Reference interval {result.range_text || rangeFallback(result) || "not printed"} · {rangeStatus(result)}</p>
      <RangeBar result={result} />
      <p className="mt-4 text-[14px] leading-6">{result.explanation || "No explanation is stored for this line."}</p>
      <p className="mt-3 text-[13px] text-quiet">
        Source {result.source === "report_extraction" ? "read from the report" : result.source === "edited" ? "edited by you" : "added by you"}
        {" · "}
        Confidence {result.confidence === "low" ? "needs a check" : "the value was read as a single number"}
      </p>
      {history.length >= 2 ? (
        <ul className="mt-4 grid gap-1 text-[14px]">
          {history.map((point) => (
            <li key={`${point.date}-${point.report_id}`}>{point.date}: {point.value}</li>
          ))}
        </ul>
      ) : (
        <p className="mt-4 text-[13px] text-quiet">No earlier confirmed result with the same unit is saved, so there is nothing to compare.</p>
      )}
    </section>
  );
}

function RangeBar({ result }) {
  const low = result.range_low;
  const high = result.range_high;
  const value = Number(result.value);
  if (low == null || high == null || result.value == null || high <= low || Number.isNaN(value)) return null;
  const span = high - low;
  const pad = span * 0.35;
  const start = low - pad;
  const end = high + pad;
  const pct = Math.min(100, Math.max(0, ((value - start) / (end - start)) * 100));
  const bandLeft = ((low - start) / (end - start)) * 100;
  const bandWidth = (span / (end - start)) * 100;
  return (
    <div className="mt-4 max-w-md" aria-hidden="true">
      <div className="relative h-2 rounded-full bg-canvas">
        <div className="absolute inset-y-0 rounded-full bg-wash" style={{ left: `${bandLeft}%`, width: `${bandWidth}%` }} />
        <div className="absolute top-1/2 h-3 w-3 -translate-y-1/2 rounded-full bg-ink" style={{ left: `calc(${pct}% - 6px)` }} />
      </div>
    </div>
  );
}

function flagLabel(result) {
  if (result.value == null || result.value === "") return "Needs review";
  const status = (result.result_status || "").trim().toLowerCase();
  if (status === "high") return "High";
  if (status === "low") return "Low";
  if (status === "normal") return "Normal";
  if (status.includes("upper")) return "Upper limit";
  if (status === "borderline" || status === "abnormal") return status[0].toUpperCase() + status.slice(1);
  return "No flag on report";
}

function verificationLabel(result) {
  if (result.confirmed) return "Confirmed";
  if (result.verification_status === "edited" || result.source === "edited" || result.source === "manual") return "Edited";
  if (result.verification_status === "needs_review" || result.confidence === "low" || result.value == null || result.value === "") return "Needs review";
  return "Extracted";
}

function groupResults(results) {
  const groups = [];
  for (const result of results) {
    const name = result.section || "Other results";
    let group = groups.find((item) => item.name === name);
    if (!group) {
      group = { name, rows: [] };
      groups.push(group);
    }
    group.rows.push(result);
  }
  return groups.filter((group) => group.rows.length);
}

function rangeFallback(result) {
  if (result.range_low == null && result.range_high == null) return "";
  if (result.range_low == null) return `<${result.range_high}`;
  if (result.range_high == null) return `>=${result.range_low}`;
  return `${result.range_low}-${result.range_high}`;
}

function rowPayload(result) {
  return {
    test_name: result.test_name,
    value: result.value === "" || result.value == null ? null : result.value,
    unit: result.unit,
    range_text: result.range_text || rangeFallback(result),
    result_status: result.result_status || "",
  };
}

function blankToNull(draft) {
  return {
    test_name: draft.test_name,
    value: draft.value === "" ? null : draft.value,
    unit: draft.unit,
    range_low: draft.range_low === "" ? null : draft.range_low,
    range_high: draft.range_high === "" ? null : draft.range_high,
  };
}

function uploadedOn(value) {
  if (!value) return "date not stored";
  return String(value).slice(0, 10);
}
