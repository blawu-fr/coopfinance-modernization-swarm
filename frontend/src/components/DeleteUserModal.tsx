import { useEffect, useState } from "react";
import { ApiError, apiClient } from "../api/client";
import type { UserWithLoans } from "../types";
import { IconAlert, IconClose } from "./Icons";

interface DeleteUserModalProps {
  user: UserWithLoans | null;
  onClose: () => void;
  onDeleted: (message: string) => void;
}

export function DeleteUserModal({
  user,
  onClose,
  onDeleted,
}: DeleteUserModalProps) {
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setError(null);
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

  const handleConfirmDelete = async () => {
    setError(null);
    setSubmitting(true);
    try {
      await apiClient.deleteAdminUser(user.usuario_id);
      onDeleted(`Usuario "${user.nombre}" eliminado correctamente.`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudo eliminar el usuario.");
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
        id="delete-user-modal"
        className="modal-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-user-modal-title"
        aria-describedby="delete-user-modal-desc"
      >
        <div className="modal-header">
          <h2 id="delete-user-modal-title" className="modal-title">
            Confirmar eliminación
          </h2>
          <button
            id="delete-user-close"
            type="button"
            className="btn btn-ghost btn-compact"
            aria-label="Cerrar confirmación de eliminación"
            onClick={onClose}
          >
            <IconClose />
          </button>
        </div>

        <div className="modal-body form-stack">
          {error && (
            <div id="delete-user-error" className="alert alert-error" role="alert">
              <IconAlert />
              <span>{error}</span>
            </div>
          )}

          <p id="delete-user-modal-desc" style={{ margin: 0 }}>
            ¿Deseas eliminar permanentemente a{" "}
            <strong>{user.nombre}</strong> ({user.email})? Esta acción también
            eliminará sus ahorros, aportaciones, préstamos y cuotas asociadas.
          </p>
        </div>

        <div className="modal-footer">
          <button
            id="delete-user-cancel"
            type="button"
            className="btn btn-secondary"
            onClick={onClose}
            disabled={submitting}
          >
            Cancelar
          </button>
          <button
            id="delete-user-confirm"
            type="button"
            className="btn btn-danger"
            onClick={() => void handleConfirmDelete()}
            disabled={submitting}
          >
            {submitting ? "Eliminando…" : "Eliminar miembro"}
          </button>
        </div>
      </div>
    </div>
  );
}
