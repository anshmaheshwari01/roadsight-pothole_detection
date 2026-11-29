import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { AppShell, PublicLayout } from "./components/Layout.jsx";
import { Loading } from "./components/ui.jsx";
import { useAuth } from "./lib/auth.jsx";
import Home from "./pages/Home.jsx";
import Login from "./pages/Login.jsx";
import { Privacy, Terms } from "./pages/Legal.jsx";
import NotFound from "./pages/NotFound.jsx";
import Register from "./pages/Register.jsx";
import Contact from "./pages/Contact.jsx";
import Check from "./pages/app/Check.jsx";
import Dashboard from "./pages/app/Dashboard.jsx";
import Live from "./pages/app/Live.jsx";
import MapPage from "./pages/app/MapPage.jsx";
import Reports from "./pages/app/Reports.jsx";
import Audit from "./pages/admin/Audit.jsx";
import DataReview from "./pages/admin/DataReview.jsx";
import Overview from "./pages/admin/Overview.jsx";
import System from "./pages/admin/System.jsx";
import Users from "./pages/admin/Users.jsx";

function RequireAuth({ children }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) {
    return (
      <div className="container page">
        <Loading />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" state={{ from: location }} replace />;
  return children;
}

function RequireAdmin() {
  const { user } = useAuth();
  if (!user || user.role !== "admin") return <Navigate to="/app" replace />;
  return <Outlet />;
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route index element={<Home />} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />
        <Route path="privacy" element={<Privacy />} />
        <Route path="terms" element={<Terms />} />
        <Route path="contact" element={<Contact />} />
      </Route>
      <Route
        path="app"
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="check" element={<Check />} />
        <Route path="reports" element={<Reports />} />
        <Route path="map" element={<MapPage />} />
        <Route path="live" element={<Live />} />
        <Route path="admin" element={<RequireAdmin />}>
          <Route index element={<Navigate to="overview" replace />} />
          <Route path="overview" element={<Overview />} />
          <Route path="users" element={<Users />} />
          <Route path="data" element={<DataReview />} />
          <Route path="system" element={<System />} />
          <Route path="audit" element={<Audit />} />
        </Route>
      </Route>
      <Route element={<PublicLayout />}>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
