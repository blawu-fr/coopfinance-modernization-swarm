import {
  Fragment,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
} from "react";
import { ApiError, apiClient } from "../api/client";
import { DeleteUserModal } from "../components/DeleteUserModal";
import { EditUserModal } from "../components/EditUserModal";
import { IconAlert, IconCheck } from "../components/Icons";
import { RemindersPanel } from "../components/RemindersPanel";
import { useAuth } from "../context/AuthContext";
import type { TipoCuenta, UserWithLoans } from "../types";
import {
  calculateMonthlyInstallment,
  formatCurrency,
} from "../utils/amortization";
import { formatIsoDate, getOffsetDateIso, getTodayIso } from "../utils/dates";

interface CreateUserState {
  nombre: string;
  email: string;
  password: string;
  edad: string;
  direccion: string;
  telefono: string;
  id_rol: string;
}

const INITIAL_USER_FORM: CreateUserState = {
  nombre: "",
  email: "",
  password: "",
  edad: "",
  direccion: "",
  telefono: "",
  id_rol: "0",
};

interface CreateLoanState {
  usuario_id: string;
  monto: string;
  tasa_interes: string;
  plazo: string;
  fecha_prestamo: string;
  fecha_pago_prestamo: string;
  tipo_cuenta: TipoCuenta;
}

export function AdminConsolePage() {
  const { user: currentUser } = useAuth();

  const [users, setUsers] = useState<UserWithLoans[]>([]);
  const [searchTerm, setSearchTerm] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [globalError, setGlobalError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [expandedUserId, setExpandedUserId] = useState<number | null>(null);
  const [editingUser, setEditingUser] = useState<UserWithLoans | null>(null);
  const [deletingUser, setDeletingUser] = useState<UserWithLoans | null>(null);

  const [createUserForm, setCreateUserForm] =
    useState<CreateUserState>(INITIAL_USER_FORM);
  const [createUserError, setCreateUserError] = useState<string | null>(null);
  const [creatingUser, setCreatingUser] = useState<boolean>(false);

  const [loanForm, setLoanForm] = useState<CreateLoanState>(() => ({
    usuario_id: "",
    monto: "12000",
    tasa_interes: "12",
    plazo: "12",
    fecha_prestamo: getTodayIso(),
    fecha_pago_prestamo: getOffsetDateIso(30),
    tipo_cuenta: "Ahorros",
  }));
  const [loanError, setLoanError] = useState<string | null>(null);
  const [creatingLoan, setCreatingLoan] = useState<boolean>(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setGlobalError(null);
    try {
      const data = await apiClient.getAdminUsers();
      setUsers(data);
      setLoanForm((prev) => {
        if (prev.usuario_id || data.length === 0) {
          return prev;
        }
        const preferred =
          data.find((member) => member.id_rol !== 1) ?? data[0];
        return preferred
          ? { ...prev, usuario_id: String(preferred.usuario_id) }
          : prev;
      });
    } catch (err) {
      if (err instanceof ApiError) {
        setGlobalError(err.message);
      } else {
        setGlobalError("No se pudo cargar el directorio de socios.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const filteredUsers = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    if (!query) {
      return users;
    }
    return users.filter(
      (u) =>
        u.nombre.toLowerCase().includes(query) ||
        u.email.toLowerCase().includes(query) ||
        u.telefono.toLowerCase().includes(query) ||
        String(u.usuario_id).includes(query),
    );
  }, [users, searchTerm]);

  const previewInstallment = useMemo(() => {
    const monto = Number(loanForm.monto);
    const tasa = Number(loanForm.tasa_interes);
    const plazo = Number(loanForm.plazo);
    return calculateMonthlyInstallment(monto, tasa, plazo);
  }, [loanForm.monto, loanForm.tasa_interes, loanForm.plazo]);

  const handleCreateUser = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setCreateUserError(null);
    setFeedback(null);

    const parsedAge = Number(createUserForm.edad);
    if (
      !createUserForm.nombre.trim() ||
      !createUserForm.email.trim() ||
      !createUserForm.password ||
      !createUserForm.direccion.trim() ||
      !createUserForm.telefono.trim()
    ) {
      setCreateUserError("Completa todos los campos para registrar al miembro.");
      return;
    }
    if (createUserForm.password.length < 6) {
      setCreateUserError("La contraseña debe tener al menos 6 caracteres.");
      return;
    }
    if (!Number.isInteger(parsedAge) || parsedAge < 18 || parsedAge > 120) {
      setCreateUserError("La edad debe ser un entero entre 18 y 120.");
      return;
    }

    setCreatingUser(true);
    try {
      const created = await apiClient.createAdminUser({
        nombre: createUserForm.nombre.trim(),
        email: createUserForm.email.trim().toLowerCase(),
        password: createUserForm.password,
        edad: parsedAge,
        direccion: createUserForm.direccion.trim(),
        telefono: createUserForm.telefono.trim(),
        id_rol: Number(createUserForm.id_rol),
      });
      setCreateUserForm(INITIAL_USER_FORM);
      setFeedback(`Miembro "${created.nombre}" creado correctamente.`);
      await loadUsers();
    } catch (err) {
      if (err instanceof ApiError) {
        setCreateUserError(err.message);
      } else {
        setCreateUserError("No se pudo crear el miembro.");
      }
    } finally {
      setCreatingUser(false);
    }
  };

  const handleCreateLoan = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLoanError(null);
    setFeedback(null);

    const usuarioId = Number(loanForm.usuario_id);
    const monto = Number(loanForm.monto);
    const tasa = Number(loanForm.tasa_interes);
    const plazo = Number(loanForm.plazo);

    if (!Number.isInteger(usuarioId) || usuarioId <= 0) {
      setLoanError("Selecciona un socio válido.");
      return;
    }
    if (!Number.isFinite(monto) || monto <= 0) {
      setLoanError("El monto del préstamo debe ser mayor que cero.");
      return;
    }
    if (!Number.isFinite(tasa) || tasa < 0) {
      setLoanError("La tasa APR no puede ser negativa.");
      return;
    }
    if (!Number.isInteger(plazo) || plazo < 1) {
      setLoanError("El plazo debe ser de al menos 1 mes.");
      return;
    }
    if (!loanForm.fecha_pago_prestamo) {
      setLoanError("Selecciona la fecha del primer pago.");
      return;
    }

    setCreatingLoan(true);
    try {
      const createdLoan = await apiClient.createAdminLoan({
        usuario_id: usuarioId,
        monto,
        tasa_interes: tasa,
        plazo,
        fecha_prestamo: loanForm.fecha_prestamo || undefined,
        fecha_pago_prestamo: loanForm.fecha_pago_prestamo,
        tipo_cuenta: loanForm.tipo_cuenta,
      });
      setFeedback(
        `Préstamo #${createdLoan.prestamo_id} originado por ${formatCurrency(createdLoan.monto)} con ${createdLoan.plazo} cuotas.`,
      );
      setExpandedUserId(usuarioId);
      await loadUsers();
    } catch (err) {
      if (err instanceof ApiError) {
        setLoanError(err.message);
      } else {
        setLoanError("No se pudo originar el préstamo.");
      }
    } finally {
      setCreatingLoan(false);
    }
  };

  return (
    <main className="page-container">
      <div className="page-header">
        <div>
          <p className="page-kicker">Operaciones Cooperativas</p>
          <h1 className="page-title">Consola Admin</h1>
          <p className="page-subtitle">
            Administra socios, origina préstamos con vista previa de cuota y
            coordina recordatorios de pago.
          </p>
        </div>
        <button
          id="admin-refresh-button"
          type="button"
          className="btn btn-secondary"
          onClick={() => void loadUsers()}
          disabled={loading}
        >
          {loading ? "Actualizando…" : "Actualizar directorio"}
        </button>
      </div>

      {globalError && (
        <div
          id="admin-global-error"
          className="alert alert-error"
          role="alert"
          style={{ marginBottom: "1.25rem" }}
        >
          <IconAlert />
          <span>{globalError}</span>
        </div>
      )}

      {feedback && (
        <div
          id="admin-feedback-banner"
          className="alert alert-success"
          role="status"
          style={{ marginBottom: "1.25rem" }}
        >
          <IconCheck />
          <span>{feedback}</span>
        </div>
      )}

      <div className="admin-sections">
        <section className="card" aria-labelledby="directory-heading">
          <div className="card-header">
            <div>
              <h2 id="directory-heading" className="card-title">
                Directorio de miembros
              </h2>
              <p className="card-description tabular">
                {filteredUsers.length} de {users.length} usuario(s) visible(s)
              </p>
            </div>

            <div className="search-field">
              <label htmlFor="admin-user-search" className="sr-only">
                Buscar miembros
              </label>
              <input
                id="admin-user-search"
                type="search"
                className="form-input"
                placeholder="Buscar por nombre, correo o teléfono…"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
          </div>

          <div className="card-body">
            {loading && users.length === 0 ? (
              <p className="page-subtitle" role="status">
                Cargando directorio de socios…
              </p>
            ) : filteredUsers.length === 0 ? (
              <div className="empty-state">
                <p className="empty-state-title">Sin resultados</p>
                <p className="empty-state-copy">
                  No se encontraron usuarios que coincidan con la búsqueda.
                </p>
              </div>
            ) : (
              <div className="table-wrap">
                <table className="ledger-table">
                  <thead>
                    <tr>
                      <th scope="col">ID</th>
                      <th scope="col">Nombre</th>
                      <th scope="col">Correo</th>
                      <th scope="col">Rol</th>
                      <th scope="col">Teléfono</th>
                      <th scope="col" className="text-right">
                        Préstamos
                      </th>
                      <th scope="col" className="text-right">
                        Acciones
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredUsers.map((member) => {
                      const isExpanded = expandedUserId === member.usuario_id;
                      const isSelf =
                        currentUser?.usuario_id === member.usuario_id;
                      const isAdmin = member.id_rol === 1;
                      const drawerId = `user-loans-drawer-${member.usuario_id}`;

                      return (
                        <Fragment key={member.usuario_id}>
                          <tr>
                            <td className="tabular">#{member.usuario_id}</td>
                            <td>
                              <strong>{member.nombre}</strong>
                            </td>
                            <td>{member.email}</td>
                            <td>
                              <span
                                className={
                                  isAdmin
                                    ? "badge badge-admin"
                                    : "badge badge-member"
                                }
                              >
                                {isAdmin ? "Admin" : "Socio"}
                              </span>
                            </td>
                            <td className="tabular">{member.telefono}</td>
                            <td className="text-right tabular">
                              {member.prestamos.length}
                            </td>
                            <td>
                              <div className="table-actions">
                                <button
                                  id={`toggle-loans-${member.usuario_id}`}
                                  type="button"
                                  className="btn btn-secondary btn-compact"
                                  aria-expanded={isExpanded}
                                  aria-controls={drawerId}
                                  onClick={() =>
                                    setExpandedUserId(
                                      isExpanded ? null : member.usuario_id,
                                    )
                                  }
                                >
                                  {isExpanded
                                    ? "Ocultar Préstamos"
                                    : "Ver Préstamos"}
                                </button>
                                <button
                                  id={`edit-user-btn-${member.usuario_id}`}
                                  type="button"
                                  className="btn btn-ghost btn-compact"
                                  onClick={() => setEditingUser(member)}
                                >
                                  Editar
                                </button>
                                <button
                                  id={`delete-user-btn-${member.usuario_id}`}
                                  type="button"
                                  className="btn btn-danger-outline btn-compact"
                                  disabled={isSelf}
                                  title={
                                    isSelf
                                      ? "No puedes eliminar tu propia cuenta."
                                      : `Eliminar a ${member.nombre}`
                                  }
                                  onClick={() => setDeletingUser(member)}
                                >
                                  Eliminar
                                </button>
                              </div>
                            </td>
                          </tr>

                          {isExpanded && (
                            <tr id={drawerId} className="drawer-row">
                              <td colSpan={7}>
                                <div className="drawer-panel">
                                  <strong>
                                    Préstamos y cuotas de {member.nombre}
                                  </strong>
                                  {member.prestamos.length === 0 ? (
                                    <p
                                      className="page-subtitle"
                                      style={{ margin: 0 }}
                                    >
                                      Este miembro aún no tiene préstamos
                                      originados.
                                    </p>
                                  ) : (
                                    member.prestamos.map((loan) => (
                                      <div
                                        key={loan.prestamo_id}
                                        className="loan-item-card"
                                      >
                                        <div className="loan-item-header">
                                          <strong className="tabular">
                                            Préstamo #{loan.prestamo_id}
                                          </strong>
                                          <span
                                            className={
                                              loan.tipo_cuenta === "Ahorros"
                                                ? "badge badge-member"
                                                : "badge badge-info"
                                            }
                                          >
                                            {loan.tipo_cuenta}
                                          </span>
                                        </div>
                                        <div className="loan-meta-row tabular">
                                          <span>
                                            Monto:{" "}
                                            <strong>
                                              {formatCurrency(loan.monto)}
                                            </strong>
                                          </span>
                                          <span>
                                            APR:{" "}
                                            <strong>
                                              {loan.tasa_interes.toFixed(2)}%
                                            </strong>
                                          </span>
                                          <span>
                                            Plazo:{" "}
                                            <strong>{loan.plazo} meses</strong>
                                          </span>
                                          <span>
                                            Próximo pago:{" "}
                                            <strong>
                                              {formatIsoDate(
                                                loan.fecha_siguiente_pago,
                                              )}
                                            </strong>
                                          </span>
                                        </div>
                                        {loan.cuotas.length > 0 && (
                                          <div className="table-wrap">
                                            <table className="ledger-table">
                                              <thead>
                                                <tr>
                                                  <th scope="col">Cuota</th>
                                                  <th scope="col">
                                                    Fecha de pago
                                                  </th>
                                                  <th
                                                    scope="col"
                                                    className="text-right"
                                                  >
                                                    Monto cuota
                                                  </th>
                                                </tr>
                                              </thead>
                                              <tbody>
                                                {loan.cuotas.map((cuota) => (
                                                  <tr key={cuota.cuota_id}>
                                                    <td className="tabular">
                                                      #{cuota.numero_cuota}
                                                    </td>
                                                    <td className="tabular">
                                                      {formatIsoDate(
                                                        cuota.fecha_pago,
                                                      )}
                                                    </td>
                                                    <td className="text-right tabular">
                                                      {formatCurrency(
                                                        cuota.monto_cuota,
                                                      )}
                                                    </td>
                                                  </tr>
                                                ))}
                                              </tbody>
                                            </table>
                                          </div>
                                        )}
                                      </div>
                                    ))
                                  )}
                                </div>
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>

        <div className="admin-two-col">
          <section className="card" aria-labelledby="create-user-heading">
            <div className="card-header">
              <div>
                <h2 id="create-user-heading" className="card-title">
                  Crear nuevo miembro
                </h2>
                <p className="card-description">
                  Alta directa de socio o administrador en el padrón.
                </p>
              </div>
            </div>
            <div className="card-body">
              <form
                className="form-stack"
                onSubmit={handleCreateUser}
                noValidate
              >
                {createUserError && (
                  <div
                    id="create-user-error"
                    className="alert alert-error"
                    role="alert"
                  >
                    <IconAlert />
                    <span>{createUserError}</span>
                  </div>
                )}

                <div className="form-field">
                  <label htmlFor="admin-create-nombre" className="form-label">
                    Nombre completo
                  </label>
                  <input
                    id="admin-create-nombre"
                    type="text"
                    className="form-input"
                    value={createUserForm.nombre}
                    onChange={(e) =>
                      setCreateUserForm((prev) => ({
                        ...prev,
                        nombre: e.target.value,
                      }))
                    }
                    required
                  />
                </div>

                <div className="form-grid-2">
                  <div className="form-field">
                    <label htmlFor="admin-create-email" className="form-label">
                      Correo electrónico
                    </label>
                    <input
                      id="admin-create-email"
                      type="email"
                      className="form-input"
                      value={createUserForm.email}
                      onChange={(e) =>
                        setCreateUserForm((prev) => ({
                          ...prev,
                          email: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                  <div className="form-field">
                    <label
                      htmlFor="admin-create-password"
                      className="form-label"
                    >
                      Contraseña inicial
                    </label>
                    <input
                      id="admin-create-password"
                      type="password"
                      className="form-input"
                      value={createUserForm.password}
                      onChange={(e) =>
                        setCreateUserForm((prev) => ({
                          ...prev,
                          password: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                </div>

                <div className="form-grid-3">
                  <div className="form-field">
                    <label htmlFor="admin-create-edad" className="form-label">
                      Edad
                    </label>
                    <input
                      id="admin-create-edad"
                      type="number"
                      min={18}
                      max={120}
                      step={1}
                      className="form-input tabular"
                      value={createUserForm.edad}
                      onChange={(e) =>
                        setCreateUserForm((prev) => ({
                          ...prev,
                          edad: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                  <div className="form-field">
                    <label
                      htmlFor="admin-create-telefono"
                      className="form-label"
                    >
                      Teléfono
                    </label>
                    <input
                      id="admin-create-telefono"
                      type="tel"
                      className="form-input tabular"
                      value={createUserForm.telefono}
                      onChange={(e) =>
                        setCreateUserForm((prev) => ({
                          ...prev,
                          telefono: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="admin-create-rol" className="form-label">
                      Rol
                    </label>
                    <select
                      id="admin-create-rol"
                      className="form-select"
                      value={createUserForm.id_rol}
                      onChange={(e) =>
                        setCreateUserForm((prev) => ({
                          ...prev,
                          id_rol: e.target.value,
                        }))
                      }
                    >
                      <option value="0">Socio</option>
                      <option value="1">Admin</option>
                    </select>
                  </div>
                </div>

                <div className="form-field">
                  <label
                    htmlFor="admin-create-direccion"
                    className="form-label"
                  >
                    Dirección
                  </label>
                  <input
                    id="admin-create-direccion"
                    type="text"
                    className="form-input"
                    value={createUserForm.direccion}
                    onChange={(e) =>
                      setCreateUserForm((prev) => ({
                        ...prev,
                        direccion: e.target.value,
                      }))
                    }
                    required
                  />
                </div>

                <button
                  id="admin-create-user-submit"
                  type="submit"
                  className="btn btn-primary"
                  disabled={creatingUser}
                >
                  {creatingUser ? "Guardando…" : "Crear miembro"}
                </button>
              </form>
            </div>
          </section>

          <section className="card" aria-labelledby="originate-loan-heading">
            <div className="card-header">
              <div>
                <h2 id="originate-loan-heading" className="card-title">
                  Originar préstamo
                </h2>
                <p className="card-description">
                  Genera el préstamo, el calendario de cuotas y el depósito de
                  forma atómica.
                </p>
              </div>
            </div>
            <div className="card-body">
              <form
                className="form-stack"
                onSubmit={handleCreateLoan}
                noValidate
              >
                {loanError && (
                  <div
                    id="admin-loan-error"
                    className="alert alert-error"
                    role="alert"
                  >
                    <IconAlert />
                    <span>{loanError}</span>
                  </div>
                )}

                <div className="form-field">
                  <label htmlFor="loan-usuario-id" className="form-label">
                    Socio destinatario
                  </label>
                  <select
                    id="loan-usuario-id"
                    className="form-select"
                    value={loanForm.usuario_id}
                    onChange={(e) =>
                      setLoanForm((prev) => ({
                        ...prev,
                        usuario_id: e.target.value,
                      }))
                    }
                    required
                  >
                    <option value="">Selecciona un socio…</option>
                    {users.map((member) => (
                      <option
                        key={member.usuario_id}
                        value={String(member.usuario_id)}
                      >
                        #{member.usuario_id} — {member.nombre} ({member.email})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-grid-3">
                  <div className="form-field">
                    <label htmlFor="loan-monto" className="form-label">
                      Monto principal
                    </label>
                    <input
                      id="loan-monto"
                      type="number"
                      min={1}
                      step="0.01"
                      className="form-input tabular"
                      value={loanForm.monto}
                      onChange={(e) =>
                        setLoanForm((prev) => ({
                          ...prev,
                          monto: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="loan-tasa" className="form-label">
                      Tasa APR (%)
                    </label>
                    <input
                      id="loan-tasa"
                      type="number"
                      min={0}
                      step="0.01"
                      className="form-input tabular"
                      value={loanForm.tasa_interes}
                      onChange={(e) =>
                        setLoanForm((prev) => ({
                          ...prev,
                          tasa_interes: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="loan-plazo" className="form-label">
                      Plazo (meses)
                    </label>
                    <input
                      id="loan-plazo"
                      type="number"
                      min={1}
                      step={1}
                      className="form-input tabular"
                      value={loanForm.plazo}
                      onChange={(e) =>
                        setLoanForm((prev) => ({
                          ...prev,
                          plazo: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                </div>

                <div className="form-grid-3">
                  <div className="form-field">
                    <label htmlFor="loan-fecha-prestamo" className="form-label">
                      Fecha préstamo
                    </label>
                    <input
                      id="loan-fecha-prestamo"
                      type="date"
                      className="form-input tabular"
                      value={loanForm.fecha_prestamo}
                      onChange={(e) =>
                        setLoanForm((prev) => ({
                          ...prev,
                          fecha_prestamo: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="loan-fecha-pago" className="form-label">
                      Primer pago
                    </label>
                    <input
                      id="loan-fecha-pago"
                      type="date"
                      className="form-input tabular"
                      value={loanForm.fecha_pago_prestamo}
                      onChange={(e) =>
                        setLoanForm((prev) => ({
                          ...prev,
                          fecha_pago_prestamo: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor="loan-tipo-cuenta" className="form-label">
                      Tipo de cuenta
                    </label>
                    <select
                      id="loan-tipo-cuenta"
                      className="form-select"
                      value={loanForm.tipo_cuenta}
                      onChange={(e) =>
                        setLoanForm((prev) => ({
                          ...prev,
                          tipo_cuenta: e.target.value as TipoCuenta,
                        }))
                      }
                    >
                      <option value="Ahorros">Ahorros</option>
                      <option value="Aportaciones">Aportaciones</option>
                    </select>
                  </div>
                </div>

                <div className="preview-box" aria-live="polite">
                  <div>
                    <div className="preview-label">
                      Cuota mensual estimada
                    </div>
                    <div className="preview-sub">
                      Vista previa para{" "}
                      <span className="tabular">{loanForm.plazo || 0}</span>{" "}
                      meses al{" "}
                      <span className="tabular">
                        {loanForm.tasa_interes || 0}%
                      </span>{" "}
                      APR
                    </div>
                  </div>
                  <span
                    id="loan-preview-amount"
                    data-testid="loan-preview-amount"
                    className="preview-amount"
                  >
                    {formatCurrency(previewInstallment)}
                  </span>
                </div>

                <button
                  id="admin-create-loan-submit"
                  type="submit"
                  className="btn btn-primary"
                  disabled={creatingLoan}
                >
                  {creatingLoan ? "Originando…" : "Originar préstamo"}
                </button>
              </form>
            </div>
          </section>
        </div>

        <RemindersPanel />
      </div>

      <EditUserModal
        user={editingUser}
        onClose={() => setEditingUser(null)}
        onSaved={(message) => {
          setEditingUser(null);
          setFeedback(message);
          void loadUsers();
        }}
      />

      <DeleteUserModal
        user={deletingUser}
        onClose={() => setDeletingUser(null)}
        onDeleted={(message) => {
          setDeletingUser(null);
          setFeedback(message);
          void loadUsers();
        }}
      />
    </main>
  );
}
