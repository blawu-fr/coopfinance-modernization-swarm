import { useEffect, useState, type FormEvent } from "react";
import { ApiError, apiClient } from "../api/client";
import type { UserWithLoans } from "../types";
import { IconAlert, IconClose } from "./Icons";

interface EditUserModalProps {
  user: UserWithLoans | null;
  onClose: () => void;
  onSaved: (updatedMessage: string) => void;
}

export function EditUserModal({ user, onClose, onSaved }: EditUserModalProps) {
  const [nombre, setNombre] = useState("");
  const [email, setEmail] = useState("");
  const [edad, setEdad] = useState("");
  const [direccion, setDireccion] = useState("");
  const [telefono, setTelefono] = useState("");
  const [idRol, setIdRol] = useState("0");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (user) {
      setNombre(user.nombre);
      setEmail(user.email);
      setEdad(String(user.edad));
      setDireccion(user.direccion);
      setTelefono(user.telefono);
      setIdRol(String(user.id_rol));
      setError(null);
    }
  }, [user]);

  useEffect(() => {
    if (!user) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [user, onClose]);

  if (!user) {
    return null;
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    const parsedAge = Number(edad);
    if (!nombre.trim() || !email.trim() || !direccion.trim() || !telefono.trim()) {
      setError("Todos los campos del perfil son obligatorios.");
      return;
    }
    if (!Number.isInteger(parsedAge) || parsedAge < 18 || parsedAge > 120) {
      setError("La edad debe estar entre 18 y 120 años.");
      return;
    }

    setSubmitting(true);
    try {
      await apiClient.updateAdminUser(user.usuario_id, {
        nombre: nombre.trim(),
        email: email.trim().toLowerCase(),
        edad: parsedAge,
        direccion: direccion.trim(),
        telefono: telefono.trim(),
        id_rol: Number(idRol),
      });
      onSaved(`Usuario "${nombre.trim()}" actualizado correctamente.`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudo actualizar el usuario.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        id="edit-user-modal"
        className="modal-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="edit-user-modal-title"
      >
        <div className="modal-header">
          <h2 id="edit-user-modal-title" className="modal-title">
            Editar miembro #{user.usuario_id}
          </h2>
          <button
            id="edit-user-close"
            type="button"
            className="btn btn-ghost btn-compact"
            aria-label="Cerrar modal de edición"
            onClick={onClose}
          >
            <IconClose />
          </button>
        </div>

        <form onSubmit={handleSubmit} noValidate>
          <div className="modal-body form-stack">
            {error && (
              <div id="edit-user-error" className="alert alert-error" role="alert">
                <IconAlert />
                <span>{error}</span>
              </div>
            )}

            <div className="form-field">
              <label htmlFor="edit-user-nombre" className="form-label">
                Nombre completo
              </label>
              <input
                id="edit-user-nombre"
                type="text"
                className="form-input"
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
                required
              />
            </div>

            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="edit-user-email" className="form-label">
                  Correo electrónico
                </label>
                <input
                  id="edit-user-email"
                  type="email"
                  className="form-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="form-field">
                <label htmlFor="edit-user-rol" className="form-label">
                  Rol
                </label>
                <select
                  id="edit-user-rol"
                  className="form-select"
                  value={idRol}
                  onChange={(e) => setIdRol(e.target.value)}
                >
                  <option value="0">Socio</option>
                  <option value="1">Admin</option>
                </select>
              </div>
            </div>

            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="edit-user-edad" className="form-label">
                  Edad
                </label>
                <input
                  id="edit-user-edad"
                  type="number"
                  min={18}
                  max={120}
                  step={1}
                  className="form-input tabular"
                  value={edad}
                  onChange={(e) => setEdad(e.target.value)}
                  required
                />
              </div>

              <div className="form-field">
                <label htmlFor="edit-user-telefono" className="form-label">
                  Teléfono
                </label>
                <input
                  id="edit-user-telefono"
                  type="tel"
                  className="form-input tabular"
                  value={telefono}
                  onChange={(e) => setTelefono(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="form-field">
              <label htmlFor="edit-user-direccion" className="form-label">
                Dirección
              </label>
              <input
                id="edit-user-direccion"
                type="text"
                className="form-input"
                value={direccion}
                onChange={(e) => setDireccion(e.target.value)}
                required
              />
            </div>
          </div>

          <div className="modal-footer">
            <button
              id="edit-user-cancel"
              type="button"
              className="btn btn-secondary"
              onClick={onClose}
              disabled={submitting}
            >
              Cancelar
            </button>
            <button
              id="edit-user-save"
              type="submit"
              className="btn btn-primary"
              disabled={submitting}
            >
              {submitting ? "Guardando…" : "Guardar cambios"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
