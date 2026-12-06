import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import AuthFrame from "../components/AuthFrame";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../services/api";
import { buttonClass, inputClass } from "../utils/ui";

export default function Register() {
  const { user, ready, register } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);

  if (ready && user) return <Navigate to="/" replace />;

  async function onSubmit(event) {
    event.preventDefault();
    setPending(true);
    setMessage("");
    try {
      await register(name, email, password);
    } catch (error) {
      setMessage(errorMessage(error, "The account could not be created."));
    } finally {
      setPending(false);
    }
  }

  return (
    <AuthFrame
      title="Create an account"
      lede="Use an email and a password of at least 8 characters. The password is stored only as a hash."
      footer={<>Already registered? <Link className="text-sage-deep" to="/login">Sign in</Link></>}
    >
      <form className="mt-8" onSubmit={onSubmit}>
        <label className="block text-[13px] text-quiet" htmlFor="name">Name</label>
        <input id="name" className={inputClass} value={name} onChange={(event) => setName(event.target.value)} />
        <label className="mt-4 block text-[13px] text-quiet" htmlFor="email">Email</label>
        <input id="email" type="email" required autoComplete="username" className={inputClass} value={email} onChange={(event) => setEmail(event.target.value)} />
        <label className="mt-4 block text-[13px] text-quiet" htmlFor="password">Password</label>
        <input id="password" type="password" required minLength={8} autoComplete="new-password" className={inputClass} value={password} onChange={(event) => setPassword(event.target.value)} />
        {message ? <p className="mt-4 text-[14px] text-quiet">{message}</p> : null}
        <button className={`${buttonClass} mt-6`} type="submit" disabled={pending}>Create account</button>
      </form>
    </AuthFrame>
  );
}
