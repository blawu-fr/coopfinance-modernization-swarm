import { useCallback, useEffect, useState } from "react";
import { ApiError, apiClient } from "../api/client";
import type { Reminder, ReminderSendResponse } from "../types";
import { formatCurrency } from "../utils/amortization";
import { formatIsoDate, getTodayIso } from "../utils/dates";
import { IconAlert, IconCheck } from "./Icons";

export function RemindersPanel() {
  const [referenceDate, setReferenceDate] = useState<string>(() => getTodayIso());
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [sending, setSending] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [sendResult, setSendResult] = useState<ReminderSendResponse | null>(null);

  const loadReminders = useCallback(async (dateValue: string) => {
    setLoading(true);
    setError(null);
    try {
      const items = await apiClient.getDueTomorrowReminders(
        dateValue || undefined,
      );
      setReminders(items);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudieron consultar los recordatorios.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadReminders(referenceDate);
  }, [loadReminders, referenceDate]);

  const handleSendReminders = async () => {
    setSending(true);
    setError(null);
    setSendResult(null);
    try {
      const result = await apiClient.sendDueTomorrowReminders(
        referenceDate || undefined,
      );
      setSendResult(result);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudieron enviar los recordatorios.");
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <section
      id="admin-reminders-section"
      className="card"
      aria-labelledby="reminders-heading"
    >
      <div className="card-header">
        <div>
          <h2 id="reminders-heading" className="card-title">
            Recordatorios de pago (vence mañana)
          </h2>
          <p className="card-description">
            Revisa cuotas próximas a vencer y ejecuta el envío manual (modo SMTP
            o simulación).
          </p>
        </div>

        <div className="toolbar">
          <div className="form-field" style={{ flexDirection: "row", alignItems: "center", gap: "0.5rem" }}>
            <label htmlFor="reminders-reference-date" className="form-label">
              Fecha base
            </label>
            <input
              id="reminders-reference-date"
              type="date"
              className="form-input tabular"
              style={{ width: "auto" }}
              value={referenceDate}
              onChange={(e) => setReferenceDate(e.target.value)}
            />
          </div>
          <button
            id="reminders-refresh-button"
            type="button"
            className="btn btn-secondary btn-compact"
            onClick={() => void loadReminders(referenceDate)}
            disabled={loading}
          >
            Consultar
          </button>
          <button
            id="reminders-send-button"
            type="button"
            className="btn btn-primary btn-compact"
            onClick={() => void handleSendReminders()}
            disabled={sending}
          >
            {sending ? "Enviando…" : "Enviar recordatorios"}
          </button>
        </div>
      </div>

      <div className="card-body form-stack">
        {error && (
          <div id="reminders-error" className="alert alert-error" role="alert">
            <IconAlert />
            <span>{error}</span>
          </div>
        )}

        {sendResult && (
          <div
            id="reminders-send-result"
            className="alert alert-success"
            role="status"
          >
            <IconCheck />
            <span>
              Proceso completado en modo{" "}
              <strong>
                {sendResult.mode === "smtp" ? "SMTP" : "Simulado"}
              </strong>
              : {sendResult.sent_count} enviado(s), {sendResult.skipped_count}{" "}
              omitido(s) para la fecha base{" "}
              <span className="tabular">
                {formatIsoDate(sendResult.reference_date)}
              </span>
              .
            </span>
          </div>
        )}

        {loading ? (
          <p className="page-subtitle" role="status">
            Cargando cuotas que vencen mañana…
          </p>
        ) : reminders.length === 0 ? (
          <div className="empty-state">
            <p className="empty-state-title">Sin vencimientos para mañana</p>
            <p className="empty-state-copy">
              No se encontraron cuotas programadas para el día siguiente a la
              fecha base seleccionada.
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th scope="col">Socio</th>
                  <th scope="col">Correo</th>
                  <th scope="col">Préstamo / Cuota</th>
                  <th scope="col">Cuenta</th>
                  <th scope="col">Vencimiento</th>
                  <th scope="col" className="text-right">
                    Monto cuota
                  </th>
                </tr>
              </thead>
              <tbody>
                {reminders.map((rem) => (
                  <tr key={rem.cuota_id}>
                    <td>{rem.nombre}</td>
                    <td>{rem.email}</td>
                    <td className="tabular">
                      #{rem.prestamo_id} · Cuota #{rem.numero_cuota}
                    </td>
                    <td>
                      <span
                        className={
                          rem.tipo_cuenta === "Ahorros"
                            ? "badge badge-member"
                            : "badge badge-info"
                        }
                      >
                        {rem.tipo_cuenta}
                      </span>
                    </td>
                    <td className="tabular">{formatIsoDate(rem.fecha_pago)}</td>
                    <td className="text-right tabular">
                      {formatCurrency(rem.monto_cuota)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
