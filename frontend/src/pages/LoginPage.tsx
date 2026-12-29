import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { IconAlert, IconCheck } from "../components/Icons";
import { useAuth } from "../context/AuthContext";

const DEMO_ADMIN = {
  email: "admin@coopfinance.do",
  password: "AdminCoop2026!",
};

const DEMO_SOCIO = {
  email: "socio@coopfinance.do",
  password: "SocioCoop2026!",
};

interface LocationState {
  registeredEmail?: string;
  registeredMessage?: string;
}

export function LoginPage() {
  const { user, loading, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const locationState = location.state as LocationState | null;

  const [email, setEmail] = useState<string>(locationState?.registeredEmail ?? "");
  const [password, setPassword] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);

  if (!loading && user) {
    return (
      <Navigate to={user.id_rol === 1 ? "/admin" : "/finanzas"} replace />
    );
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setError("Ingresa tu correo electrónico y contraseña.");
      return;
    }

    setSubmitting(true);
    try {
      const authenticatedUser = await login({
        email: trimmedEmail,
        password,
      });
      navigate(authenticatedUser.id_rol === 1 ? "/admin" : "/finanzas", {
        replace: true,
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudo iniciar sesión. Intenta nuevamente.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemoAccount = (demoEmail: string, demoPassword: string) => {
    setEmail(demoEmail);
    setPassword(demoPassword);
    setError(null);
  };

  return (
    <main className="auth-page">
      <div className="auth-shell">
        <section className="auth-editorial" aria-label="Presentación de CoopFinance">
          <div className="auth-brand">
            <img
              src="/logo.jpg"
              alt="Logotipo de CoopFinance"
              className="auth-logo"
            />
            <div>
              <h1 className="auth-brand-name">CoopFinance</h1>
              <p className="auth-brand-sub">Libro Mayor Cooperativo</p>
            </div>
          </div>

          <div>
            <h2 className="auth-headline">
              Claridad editorial para tus ahorros, aportaciones y préstamos.
            </h2>
            <p className="auth-copy">
              Consulta tu estado de cuenta cooperativo, sigue el calendario exacto
              de vencimientos y gestiona operaciones con trazabilidad contable.
            </p>
          </div>

          <ul className="auth-facts">
            <li>Calendario de cuotas por meses calendario exactos.</li>
            <li>Acceso seguro mediante sesión cifrada con token Bearer.</li>
            <li>Panel dedicado para socios y consola de administración.</li>
          </ul>
        </section>

        <section className="auth-form-panel" aria-labelledby="login-heading">
          <div>
            <h2 id="login-heading" className="auth-form-title">
              Iniciar sesión
            </h2>
            <p className="auth-form-subtitle">
              Accede a tu cuenta cooperativa con tu correo registrado.
            </p>
          </div>

          {locationState?.registeredMessage && (
            <div
              id="login-registered-banner"
              className="alert alert-success"
              role="status"
            >
              <IconCheck />
              <span>{locationState.registeredMessage}</span>
            </div>
          )}

          {error && (
            <div id="login-error" className="alert alert-error" role="alert">
              <IconAlert />
              <span>{error}</span>
            </div>
          )}

          <form className="form-stack" onSubmit={handleSubmit} noValidate>
            <div className="form-field">
              <label htmlFor="login-email" className="form-label">
                Correo electrónico
              </label>
              <input
                id="login-email"
                name="email"
                type="email"
                autoComplete="email"
                className="form-input"
                placeholder="socio@coopfinance.do"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="login-password" className="form-label">
                Contraseña
              </label>
              <input
                id="login-password"
                name="password"
                type="password"
                autoComplete="current-password"
                className="form-input"
                placeholder="Ingresa tu contraseña"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>

            <button
              id="login-submit"
              type="submit"
              className="btn btn-primary btn-block"
              disabled={submitting}
            >
              {submitting ? "Ingresando…" : "Entrar al libro mayor"}
            </button>
          </form>

          <div className="demo-box" aria-label="Cuentas de demostración">
            <p className="demo-box-label">Probar Cuenta Demo</p>
            <div className="demo-actions">
              <button
                id="demo-fill-admin"
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() =>
                  fillDemoAccount(DEMO_ADMIN.email, DEMO_ADMIN.password)
                }
              >
                Usar Admin
              </button>
              <button
                id="demo-fill-socio"
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() =>
                  fillDemoAccount(DEMO_SOCIO.email, DEMO_SOCIO.password)
                }
              >
                Usar Socio
              </button>
            </div>
            <div className="demo-credentials tabular">
              <div>Admin: {DEMO_ADMIN.email}</div>
              <div>Socio: {DEMO_SOCIO.email}</div>
            </div>
          </div>

          <p className="auth-switch">
            ¿Aún no eres socio?{" "}
            <Link id="login-register-link" to="/register">
              Crear cuenta nueva
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
