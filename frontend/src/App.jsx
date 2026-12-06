import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import AppShell from "./layouts/AppShell";
import Coach from "./pages/Coach";
import Dashboard from "./pages/Dashboard";
import Insights from "./pages/Insights";
import Login from "./pages/Login";
import NotFound from "./pages/NotFound";
import Privacy from "./pages/Privacy";
import Profile from "./pages/Profile";
import Register from "./pages/Register";
import Reports from "./pages/Reports";
import Today from "./pages/Today";

function RequireAuth() {
  const { user, ready } = useAuth();
  if (!ready) {
    return <p className="px-6 py-10 text-[15px] text-quiet">Checking your account…</p>;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <Outlet />;
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route element={<RequireAuth />}>
          <Route element={<AppShell />}>
            <Route index element={<Dashboard />} />
            <Route path="records" element={<Reports />} />
            <Route path="today" element={<Today />} />
            <Route path="coach" element={<Coach />} />
            <Route path="insights" element={<Insights />} />
            <Route path="profile" element={<Profile />} />
            <Route path="reports" element={<Navigate to="/records" replace />} />
            <Route path="nutrition" element={<Navigate to="/today" replace />} />
            <Route path="hydration" element={<Navigate to="/today" replace />} />
            <Route path="check-in" element={<Navigate to="/today" replace />} />
            <Route path="recommendations" element={<Navigate to="/coach" replace />} />
            <Route path="assistant" element={<Navigate to="/coach" replace />} />
            <Route path="trends" element={<Navigate to="/insights" replace />} />
            <Route path="devices" element={<Navigate to="/profile#activity" replace />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Route>
      </Routes>
    </AuthProvider>
  );
}
