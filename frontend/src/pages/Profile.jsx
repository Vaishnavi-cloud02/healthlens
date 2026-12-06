import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { useAuth } from "../context/AuthContext";
import { api, errorMessage } from "../services/api";
import { buttonClass, cardClass, inputClass } from "../utils/ui";
import Devices from "./Devices";

const empty = {
  name: "",
  age: "",
  height_cm: "",
  weight_kg: "",
  dietary_preference: "",
  food_likes: "",
  food_dislikes: "",
  allergies: "",
  conditions: "",
  dietary_restrictions: "",
  health_goals: "",
  language: "",
  time_zone: "",
  water_target_ml: "",
};

export default function Profile() {
  const { signOut } = useAuth();
  const location = useLocation();
  const [form, setForm] = useState(empty);
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [passwords, setPasswords] = useState({ current_password: "", new_password: "" });

  useEffect(() => {
    api.get("/api/profile").then((response) => {
      const data = response.data;
      setEmail(data.email || "");
      setForm({
        ...empty,
        ...Object.fromEntries(Object.entries(data).map(([key, value]) => [key, value ?? ""])),
      });
    }).catch((error) => setMessage(errorMessage(error, "The profile could not be loaded.")));
  }, []);

  function set(key, value) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function save(event) {
    event.preventDefault();
    setMessage("");
    const payload = { ...form };
    ["age", "height_cm", "weight_kg", "water_target_ml"].forEach((key) => {
      if (payload[key] === "") payload[key] = null;
    });
    try {
      const response = await api.put("/api/profile", payload);
      setMessage("Profile saved.");
      setForm({ ...empty, ...Object.fromEntries(Object.entries(response.data).map(([key, value]) => [key, value ?? ""])) });
    } catch (error) {
      setMessage(errorMessage(error, "The profile could not be saved."));
    }
  }

  async function changePassword(event) {
    event.preventDefault();
    setMessage("");
    try {
      await api.post("/api/auth/password", passwords);
      setPasswords({ current_password: "", new_password: "" });
      setMessage("Password updated.");
    } catch (error) {
      setMessage(errorMessage(error, "The password could not be changed."));
    }
  }

  return (
    <div>
      <PageHeader title="Profile" lede="Preferences, activity history, and account settings. A laboratory result is never turned into a medical condition by itself." />
      <p className="mt-4 text-[14px] text-quiet">{email}</p>
      {message ? <p className="mt-3 text-[14px] text-quiet">{message}</p> : null}
      <form className={`mt-8 max-w-xl p-6 ${cardClass}`} onSubmit={save}>
        <h2 className="text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">Body</h2>
        <Field label="Name" value={form.name} onChange={(value) => set("name", value)} />
        <Field label="Age" value={form.age} onChange={(value) => set("age", value)} />
        <Field label="Height, cm" value={form.height_cm} onChange={(value) => set("height_cm", value)} />
        <Field label="Weight, kg" value={form.weight_kg} onChange={(value) => set("weight_kg", value)} />
        <h2 className="mt-10 text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">Diet</h2>
        <label className="mt-4 block text-[13px] text-quiet" htmlFor="diet">Dietary preference</label>
        <select id="diet" className={inputClass} value={form.dietary_preference} onChange={(event) => set("dietary_preference", event.target.value)}>
          <option value="">Not set</option>
          <option value="vegetarian">Vegetarian</option>
          <option value="non-vegetarian">Non-vegetarian</option>
          <option value="vegan">Vegan</option>
        </select>
        <Field label="Foods you like" value={form.food_likes} onChange={(value) => set("food_likes", value)} />
        <Field label="Foods you dislike" value={form.food_dislikes} onChange={(value) => set("food_dislikes", value)} />
        <Field label="Allergies and intolerances" value={form.allergies} onChange={(value) => set("allergies", value)} />
        <h2 className="mt-10 text-[12px] font-medium uppercase tracking-[0.16em] text-quiet">Health notes</h2>
        <Field label="Conditions you choose to share" value={form.conditions} onChange={(value) => set("conditions", value)} />
        <Field label="Dietary restrictions" value={form.dietary_restrictions} onChange={(value) => set("dietary_restrictions", value)} />
        <Field label="Health goals" value={form.health_goals} onChange={(value) => set("health_goals", value)} />
        <Field label="Preferred language" value={form.language} onChange={(value) => set("language", value)} />
        <Field label="Time zone" value={form.time_zone} onChange={(value) => set("time_zone", value)} />
        <button className={`${buttonClass} mt-6`} type="submit">Save profile</button>
      </form>
      <form className="mt-10 max-w-xl border-t border-line pt-6" onSubmit={changePassword}>
        <h2 className="text-[15px] font-medium">Password</h2>
        <Field label="Current password" type="password" value={passwords.current_password} onChange={(value) => setPasswords({ ...passwords, current_password: value })} />
        <Field label="New password" type="password" value={passwords.new_password} onChange={(value) => setPasswords({ ...passwords, new_password: value })} />
        <button className={`${buttonClass} mt-6`} type="submit">Update password</button>
      </form>
      <details id="activity" className="mt-10 max-w-3xl border-t border-line pt-6" open={location.hash === "#activity"}>
        <summary className="cursor-pointer text-[15px] font-medium">Activity history and devices</summary>
        <p className="mt-2 max-w-xl text-[14px] leading-6 text-quiet">Optional. Daily sleep, steps, and exercise can be typed on Today without connecting a watch.</p>
        <div className="mt-4">
          <Devices embedded />
        </div>
      </details>
      <button type="button" className="mt-8 text-[14px] text-sage" onClick={signOut}>Sign out</button>
    </div>
  );
}

function Field({ label, value, onChange, type = "text" }) {
  const id = label.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  return (
    <>
      <label className="mt-4 block text-[13px] text-quiet" htmlFor={id}>{label}</label>
      <input id={id} type={type} className={inputClass} value={value} onChange={(event) => onChange(event.target.value)} />
    </>
  );
}
