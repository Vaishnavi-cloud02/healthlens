import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import AuthFrame from "../components/AuthFrame";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../services/api";
import { buttonClass, inputClass } from "../utils/ui";

export default function Login() {
  const { user, ready, signIn } = useAuth();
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
      await signIn(email, password);
    } catch (error) {
      setMessage(errorMessage(error, "Sign-in failed."));
    } finally {
      setPending(false);
    }
  }

  return (
    <AuthFrame
      title="Sign in"
      lede="Your records stay on this account."
      footer={<>New to HealthLens? <Link className="text-sage-deep" to="/register">Create an account</Link></>}
    >
      <form className="mt-8" onSubmit={onSubmit}>
        <label className="block text-[13px] text-quiet" htmlFor="email">Email</label>
        <input id="email" type="email" autoComplete="username" required className={inputClass} value={email} onChange={(event) => setEmail(event.target.value)} />
        <label className="mt-4 block text-[13px] text-quiet" htmlFor="password">Password</label>
        <input id="password" type="password" autoComplete="current-password" required className={inputClass} value={password} onChange={(event) => setPassword(event.target.value)} />
        {message ? <p className="mt-4 text-[14px] text-quiet">{message}</p> : null}
        <button className={`${buttonClass} mt-6`} type="submit" disabled={pending}>Sign in</button>
      </form>
    </AuthFrame>
  );
}
