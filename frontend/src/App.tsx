import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Navbar } from "./components/Navbar";
import { AdminRoute, ProtectedRoute } from "./components/RouteGuards";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AdminConsolePage } from "./pages/AdminConsolePage";
import { LoginPage } from "./pages/LoginPage";
import { MemberDashboardPage } from "./pages/MemberDashboardPage";
import { RegisterPage } from "./pages/RegisterPage";

function AuthenticatedLayout({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <Navbar />
      {children}
      <footer className="app-footer">
        CoopFinance · Libro Mayor Cooperativo · Sistema de gestión financiera
      </footer>
    </div>
  );
}

function HomeRedirect() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="loading-screen" role="status" aria-live="polite">
        <div className="spinner" aria-hidden="true" />
        <span>Cargando CoopFinance…</span>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <Navigate to={user.id_rol === 1 ? "/admin" : "/finanzas"} replace />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route
        path="/finanzas"
        element={
          <ProtectedRoute>
            <AuthenticatedLayout>
              <MemberDashboardPage />
            </AuthenticatedLayout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin"
        element={
          <AdminRoute>
            <AuthenticatedLayout>
              <AdminConsolePage />
            </AuthenticatedLayout>
          </AdminRoute>
        }
      />
      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
