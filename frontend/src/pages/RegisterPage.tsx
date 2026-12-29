import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { IconAlert } from "../components/Icons";
import { useAuth } from "../context/AuthContext";

interface RegisterFormValues {
  email: string;
  password: string;
  nombre: string;
  edad: string;
  direccion: string;
  telefono: string;
}

type RegisterFieldErrors = Partial<Record<keyof RegisterFormValues, string>>;

const INITIAL_VALUES: RegisterFormValues = {
  email: "",
  password: "",
  nombre: "",
  edad: "",
  direccion: "",
  telefono: "",
};

function validateForm(values: RegisterFormValues): RegisterFieldErrors {
  const errors: RegisterFieldErrors = {};

  const trimmedEmail = values.email.trim();
  if (!trimmedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
    errors.email = "Ingresa un correo electrónico válido.";
  }

  if (values.password.length < 6) {
    errors.password = "La contraseña debe tener al menos 6 caracteres.";
  } else if (values.password.length > 128) {
    errors.password = "La contraseña no puede superar 128 caracteres.";
  }

  if (!values.nombre.trim()) {
    errors.nombre = "El nombre completo es obligatorio.";
  }

  const parsedAge = Number(values.edad);
  if (!values.edad || !Number.isInteger(parsedAge) || parsedAge < 18 || parsedAge > 120) {
    errors.edad = "La edad debe ser un número entero entre 18 y 120.";
  }

  if (!values.direccion.trim()) {
    errors.direccion = "La dirección es obligatoria.";
  }

  if (!values.telefono.trim()) {
    errors.telefono = "El teléfono es obligatorio.";
  }

  return errors;
}

export function RegisterPage() {
  const { user, loading, register } = useAuth();
  const navigate = useNavigate();

  const [values, setValues] = useState<RegisterFormValues>(INITIAL_VALUES);
  const [fieldErrors, setFieldErrors] = useState<RegisterFieldErrors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);

  if (!loading && user) {
    return (
      <Navigate to={user.id_rol === 1 ? "/admin" : "/finanzas"} replace />
    );
  }

  const updateField = (field: keyof RegisterFormValues, value: string) => {
    setValues((prev) => ({ ...prev, [field]: value }));
    if (fieldErrors[field]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[field];
        return next;
      });
    }
    if (serverError) {
      setServerError(null);
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setServerError(null);

    const errors = validateForm(values);
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setSubmitting(true);
    try {
      const created = await register({
        email: values.email.trim().toLowerCase(),
        password: values.password,
        nombre: values.nombre.trim(),
        edad: Number(values.edad),
        direccion: values.direccion.trim(),
        telefono: values.telefono.trim(),
      });
      navigate("/login", {
        replace: true,
        state: {
          registeredEmail: created.email,
          registeredMessage:
            "Cuenta registrada correctamente. Ahora inicia sesión con tus credenciales.",
        },
      });
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 409) {
          setFieldErrors((prev) => ({ ...prev, email: err.message }));
        }
        setServerError(err.message);
      } else {
        setServerError("No se pudo completar el registro. Intenta nuevamente.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-shell auth-shell-single">
        <section className="auth-form-panel" aria-labelledby="register-heading">
          <div className="auth-brand">
            <img
              src="/logo.jpg"
              alt="Logotipo de CoopFinance"
              className="auth-logo"
            />
            <div>
              <h1 id="register-heading" className="auth-form-title">
                Registro de socio
              </h1>
              <p className="auth-form-subtitle">
                Completa tus datos personales para abrir tu perfil en CoopFinance.
              </p>
            </div>
          </div>

          {serverError && (
            <div id="register-error" className="alert alert-error" role="alert">
              <IconAlert />
              <span>{serverError}</span>
            </div>
          )}

          <form className="form-stack" onSubmit={handleSubmit} noValidate>
            <div className="form-field">
              <label htmlFor="register-nombre" className="form-label">
                Nombre completo
              </label>
              <input
                id="register-nombre"
                name="nombre"
                type="text"
                autoComplete="name"
                className="form-input"
                value={values.nombre}
                onChange={(e) => updateField("nombre", e.target.value)}
                aria-invalid={Boolean(fieldErrors.nombre)}
                aria-describedby={
                  fieldErrors.nombre ? "register-nombre-error" : undefined
                }
                required
              />
              {fieldErrors.nombre && (
                <span id="register-nombre-error" className="form-error" role="alert">
                  {fieldErrors.nombre}
                </span>
              )}
            </div>

            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="register-email" className="form-label">
                  Correo electrónico
                </label>
                <input
                  id="register-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  className="form-input"
                  value={values.email}
                  onChange={(e) => updateField("email", e.target.value)}
                  aria-invalid={Boolean(fieldErrors.email)}
                  aria-describedby={
                    fieldErrors.email ? "register-email-error" : undefined
                  }
                  required
                />
                {fieldErrors.email && (
                  <span id="register-email-error" className="form-error" role="alert">
                    {fieldErrors.email}
                  </span>
                )}
              </div>

              <div className="form-field">
                <label htmlFor="register-password" className="form-label">
                  Contraseña
                </label>
                <input
                  id="register-password"
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  className="form-input"
                  value={values.password}
                  onChange={(e) => updateField("password", e.target.value)}
                  aria-invalid={Boolean(fieldErrors.password)}
                  aria-describedby={
                    fieldErrors.password
                      ? "register-password-error"
                      : "register-password-hint"
                  }
                  required
                />
                {fieldErrors.password ? (
                  <span
                    id="register-password-error"
                    className="form-error"
                    role="alert"
                  >
                    {fieldErrors.password}
                  </span>
                ) : (
                  <span id="register-password-hint" className="form-hint">
                    Mínimo 6 caracteres.
                  </span>
                )}
              </div>
            </div>

            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="register-edad" className="form-label">
                  Edad
                </label>
                <input
                  id="register-edad"
                  name="edad"
                  type="number"
                  min={18}
                  max={120}
                  step={1}
                  className="form-input tabular"
                  value={values.edad}
                  onChange={(e) => updateField("edad", e.target.value)}
                  aria-invalid={Boolean(fieldErrors.edad)}
                  aria-describedby={
                    fieldErrors.edad ? "register-edad-error" : undefined
                  }
                  required
                />
                {fieldErrors.edad && (
                  <span id="register-edad-error" className="form-error" role="alert">
                    {fieldErrors.edad}
                  </span>
                )}
              </div>

              <div className="form-field">
                <label htmlFor="register-telefono" className="form-label">
                  Teléfono
                </label>
                <input
                  id="register-telefono"
                  name="telefono"
                  type="tel"
                  autoComplete="tel"
                  className="form-input tabular"
                  placeholder="809-555-0199"
                  value={values.telefono}
                  onChange={(e) => updateField("telefono", e.target.value)}
                  aria-invalid={Boolean(fieldErrors.telefono)}
                  aria-describedby={
                    fieldErrors.telefono ? "register-telefono-error" : undefined
                  }
                  required
                />
                {fieldErrors.telefono && (
                  <span
                    id="register-telefono-error"
                    className="form-error"
                    role="alert"
                  >
                    {fieldErrors.telefono}
                  </span>
                )}
              </div>
            </div>

            <div className="form-field">
              <label htmlFor="register-direccion" className="form-label">
                Dirección residencial
              </label>
              <input
                id="register-direccion"
                name="direccion"
                type="text"
                autoComplete="street-address"
                className="form-input"
                value={values.direccion}
                onChange={(e) => updateField("direccion", e.target.value)}
                aria-invalid={Boolean(fieldErrors.direccion)}
                aria-describedby={
                  fieldErrors.direccion ? "register-direccion-error" : undefined
                }
                required
              />
              {fieldErrors.direccion && (
                <span
                  id="register-direccion-error"
                  className="form-error"
                  role="alert"
                >
                  {fieldErrors.direccion}
                </span>
              )}
            </div>

            <button
              id="register-submit"
              type="submit"
              className="btn btn-primary btn-block"
              disabled={submitting}
            >
              {submitting ? "Creando cuenta…" : "Registrarme como socio"}
            </button>
          </form>

          <p className="auth-switch">
            ¿Ya tienes una cuenta?{" "}
            <Link id="register-login-link" to="/login">
              Volver a iniciar sesión
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
