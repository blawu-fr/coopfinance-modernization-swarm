import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { ApiError, apiClient } from "../api/client";
import { IconAlert } from "../components/Icons";
import { useAuth } from "../context/AuthContext";
import type {
  Ahorro,
  Aportacion,
  Cuota,
  FinanceSummary,
  Prestamo,
} from "../types";
import { formatCurrency } from "../utils/amortization";
import { formatIsoDate } from "../utils/dates";

type DashboardTab = "ahorros" | "aportaciones" | "prestamos" | "cuotas";

const TAB_ORDER: ReadonlyArray<{ id: DashboardTab; label: string }> = [
  { id: "ahorros", label: "Ahorros" },
  { id: "aportaciones", label: "Aportaciones" },
  { id: "prestamos", label: "Préstamos" },
  { id: "cuotas", label: "Calendario de Cuotas" },
];

interface FlattenedCuota extends Cuota {
  tipo_cuenta: Prestamo["tipo_cuenta"];
  tasa_interes: number;
}

export function MemberDashboardPage() {
  const { user } = useAuth();
  const [summary, setSummary] = useState<FinanceSummary | null>(null);
  const [savings, setSavings] = useState<Ahorro[]>([]);
  const [contributions, setContributions] = useState<Aportacion[]>([]);
  const [loans, setLoans] = useState<Prestamo[]>([]);
  const [activeTab, setActiveTab] = useState<DashboardTab>("ahorros");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const tabRefs = useRef<Record<DashboardTab, HTMLButtonElement | null>>({
    ahorros: null,
    aportaciones: null,
    prestamos: null,
    cuotas: null,
  });

  const loadFinances = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, savingsRes, contributionsRes, loansRes] =
        await Promise.all([
          apiClient.getFinanceSummary(),
          apiClient.getSavings(),
          apiClient.getContributions(),
          apiClient.getLoans(),
        ]);
      setSummary(summaryRes);
      setSavings(savingsRes);
      setContributions(contributionsRes);
      setLoans(loansRes);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("No se pudieron cargar tus datos financieros.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadFinances();
  }, [loadFinances]);

  const allInstallments = useMemo<FlattenedCuota[]>(() => {
    const items: FlattenedCuota[] = [];
    for (const loan of loans) {
      for (const cuota of loan.cuotas) {
        items.push({
          ...cuota,
          tipo_cuenta: loan.tipo_cuenta,
          tasa_interes: loan.tasa_interes,
        });
      }
    }
    return items.sort((a, b) => {
      if (a.fecha_pago !== b.fecha_pago) {
        return a.fecha_pago.localeCompare(b.fecha_pago);
      }
      if (a.prestamo_id !== b.prestamo_id) {
        return a.prestamo_id - b.prestamo_id;
      }
      return a.numero_cuota - b.numero_cuota;
    });
  }, [loans]);

  const tabCounts: Record<DashboardTab, number> = {
    ahorros: savings.length,
    aportaciones: contributions.length,
    prestamos: loans.length,
    cuotas: allInstallments.length,
  };

  const focusTabByIndex = (index: number) => {
    const target = TAB_ORDER[index];
    if (!target) {
      return;
    }
    setActiveTab(target.id);
    tabRefs.current[target.id]?.focus();
  };

  const handleTabKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    currentIndex: number,
  ) => {
    switch (event.key) {
      case "ArrowRight": {
        event.preventDefault();
        focusTabByIndex((currentIndex + 1) % TAB_ORDER.length);
        break;
      }
      case "ArrowLeft": {
        event.preventDefault();
        focusTabByIndex(
          (currentIndex - 1 + TAB_ORDER.length) % TAB_ORDER.length,
        );
        break;
      }
      case "Home": {
        event.preventDefault();
        focusTabByIndex(0);
        break;
      }
      case "End": {
        event.preventDefault();
        focusTabByIndex(TAB_ORDER.length - 1);
        break;
      }
      default:
        break;
    }
  };

  return (
    <main className="page-container">
      <div className="page-header">
        <div>
          <p className="page-kicker">Resumen de Socio</p>
          <h1 className="page-title">Mis Finanzas</h1>
          <p className="page-subtitle">
            Estado consolidado del libro mayor para{" "}
            <strong>{user?.nombre ?? "Socio"}</strong>.
          </p>
        </div>
        <button
          id="finanzas-refresh-button"
          type="button"
          className="btn btn-secondary"
          onClick={() => void loadFinances()}
          disabled={loading}
        >
          {loading ? "Actualizando…" : "Actualizar datos"}
        </button>
      </div>

      {error && (
        <div
          id="finanzas-error"
          className="alert alert-error"
          role="alert"
          style={{ marginBottom: "1.5rem" }}
        >
          <IconAlert />
          <span>{error}</span>
        </div>
      )}

      {loading && !summary ? (
        <div className="loading-screen" role="status" aria-live="polite">
          <div className="spinner" aria-hidden="true" />
          <span>Cargando movimientos financieros…</span>
        </div>
      ) : (
        <>
          <section
            className="summary-grid"
            aria-label="Indicadores financieros principales"
          >
            <article className="ledger-card" id="summary-card-ahorros">
              <span className="ledger-label">Total Ahorros</span>
              <span className="ledger-value tabular">
                {formatCurrency(summary?.total_ahorros ?? 0)}
              </span>
              <span className="ledger-meta tabular">
                {summary?.cantidad_ahorros ?? 0}{" "}
                {(summary?.cantidad_ahorros ?? 0) === 1
                  ? "registro"
                  : "registros"}
              </span>
            </article>

            <article
              className="ledger-card ledger-card-contributions"
              id="summary-card-aportaciones"
            >
              <span className="ledger-label">Total Aportaciones</span>
              <span className="ledger-value tabular">
                {formatCurrency(summary?.total_aportaciones ?? 0)}
              </span>
              <span className="ledger-meta tabular">
                {summary?.cantidad_aportaciones ?? 0}{" "}
                {(summary?.cantidad_aportaciones ?? 0) === 1
                  ? "registro"
                  : "registros"}
              </span>
            </article>

            <article
              className="ledger-card ledger-card-loans"
              id="summary-card-prestamos"
            >
              <span className="ledger-label">Total Préstamos</span>
              <span className="ledger-value tabular">
                {formatCurrency(summary?.total_prestamos ?? 0)}
              </span>
              <span className="ledger-meta tabular">
                {summary?.cantidad_prestamos ?? 0}{" "}
                {(summary?.cantidad_prestamos ?? 0) === 1
                  ? "préstamo activo"
                  : "préstamos activos"}
              </span>
            </article>

            <article
              className="ledger-card ledger-card-due"
              id="summary-card-proximo-pago"
            >
              <span className="ledger-label">Próximo Pago</span>
              <span className="ledger-value tabular">
                {formatIsoDate(summary?.proximo_pago)}
              </span>
              <span className="ledger-meta">
                {summary?.proximo_pago
                  ? "Próxima cuota programada"
                  : "No hay cuotas pendientes"}
              </span>
            </article>
          </section>

          <section className="tabs-container" aria-label="Detalle de movimientos">
            <div
              className="tablist"
              role="tablist"
              aria-label="Secciones del estado de cuenta"
            >
              {TAB_ORDER.map((tab, index) => {
                const isSelected = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    ref={(el) => {
                      tabRefs.current[tab.id] = el;
                    }}
                    id={`tab-${tab.id}`}
                    type="button"
                    role="tab"
                    className="tab-button"
                    aria-selected={isSelected}
                    aria-controls={`panel-${tab.id}`}
                    tabIndex={isSelected ? 0 : -1}
                    onClick={() => setActiveTab(tab.id)}
                    onKeyDown={(e) => handleTabKeyDown(e, index)}
                  >
                    <span>{tab.label}</span>
                    <span className="tab-count">{tabCounts[tab.id]}</span>
                  </button>
                );
              })}
            </div>

            <div
              id="panel-ahorros"
              role="tabpanel"
              aria-labelledby="tab-ahorros"
              className="tabpanel"
              hidden={activeTab !== "ahorros"}
            >
              {savings.length === 0 ? (
                <div className="empty-state">
                  <p className="empty-state-title">Sin ahorros registrados</p>
                  <p className="empty-state-copy">
                    Cuando se acrediten depósitos a tu cuenta de ahorros
                    aparecerán en este libro.
                  </p>
                </div>
              ) : (
                <div className="table-wrap">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th scope="col">ID</th>
                        <th scope="col">Fecha de depósito</th>
                        <th scope="col" className="text-right">
                          Monto
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {savings.map((item) => (
                        <tr key={item.ahorro_id}>
                          <td className="tabular">#{item.ahorro_id}</td>
                          <td className="tabular">
                            {formatIsoDate(item.fecha_ahorro)}
                          </td>
                          <td className="text-right tabular">
                            {formatCurrency(item.monto)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div
              id="panel-aportaciones"
              role="tabpanel"
              aria-labelledby="tab-aportaciones"
              className="tabpanel"
              hidden={activeTab !== "aportaciones"}
            >
              {contributions.length === 0 ? (
                <div className="empty-state">
                  <p className="empty-state-title">
                    Sin aportaciones registradas
                  </p>
                  <p className="empty-state-copy">
                    Tus aportaciones de capital cooperativo se listarán aquí.
                  </p>
                </div>
              ) : (
                <div className="table-wrap">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th scope="col">ID</th>
                        <th scope="col">Fecha de aportación</th>
                        <th scope="col" className="text-right">
                          Monto
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {contributions.map((item) => (
                        <tr key={item.aportacion_id}>
                          <td className="tabular">#{item.aportacion_id}</td>
                          <td className="tabular">
                            {formatIsoDate(item.fecha_aportacion)}
                          </td>
                          <td className="text-right tabular">
                            {formatCurrency(item.monto)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div
              id="panel-prestamos"
              role="tabpanel"
              aria-labelledby="tab-prestamos"
              className="tabpanel"
              hidden={activeTab !== "prestamos"}
            >
              {loans.length === 0 ? (
                <div className="empty-state">
                  <p className="empty-state-title">Sin préstamos activos</p>
                  <p className="empty-state-copy">
                    Actualmente no posees financiamientos registrados a tu nombre.
                  </p>
                </div>
              ) : (
                <div className="table-wrap">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th scope="col">Préstamo</th>
                        <th scope="col">Cuenta</th>
                        <th scope="col" className="text-right">
                          Principal
                        </th>
                        <th scope="col" className="text-right">
                          Tasa APR
                        </th>
                        <th scope="col" className="text-right">
                          Plazo
                        </th>
                        <th scope="col">Desembolso</th>
                        <th scope="col">Próximo Pago</th>
                      </tr>
                    </thead>
                    <tbody>
                      {loans.map((loan) => (
                        <tr key={loan.prestamo_id}>
                          <td className="tabular">#{loan.prestamo_id}</td>
                          <td>
                            <span
                              className={
                                loan.tipo_cuenta === "Ahorros"
                                  ? "badge badge-member"
                                  : "badge badge-info"
                              }
                            >
                              {loan.tipo_cuenta}
                            </span>
                          </td>
                          <td className="text-right tabular">
                            {formatCurrency(loan.monto)}
                          </td>
                          <td className="text-right tabular">
                            {loan.tasa_interes.toFixed(2)}%
                          </td>
                          <td className="text-right tabular">
                            {loan.plazo} meses
                          </td>
                          <td className="tabular">
                            {formatIsoDate(loan.fecha_prestamo)}
                          </td>
                          <td className="tabular">
                            {formatIsoDate(loan.fecha_siguiente_pago)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div
              id="panel-cuotas"
              role="tabpanel"
              aria-labelledby="tab-cuotas"
              className="tabpanel"
              hidden={activeTab !== "cuotas"}
            >
              {allInstallments.length === 0 ? (
                <div className="empty-state">
                  <p className="empty-state-title">
                    Calendario de cuotas vacío
                  </p>
                  <p className="empty-state-copy">
                    No existen cuotas programadas para tus préstamos en este
                    momento.
                  </p>
                </div>
              ) : (
                <div className="table-wrap">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th scope="col">Préstamo</th>
                        <th scope="col">Cuota</th>
                        <th scope="col">Cuenta</th>
                        <th scope="col">Fecha de pago</th>
                        <th scope="col" className="text-right">
                          Monto cuota
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {allInstallments.map((cuota) => (
                        <tr key={cuota.cuota_id}>
                          <td className="tabular">#{cuota.prestamo_id}</td>
                          <td className="tabular">#{cuota.numero_cuota}</td>
                          <td>
                            <span
                              className={
                                cuota.tipo_cuenta === "Ahorros"
                                  ? "badge badge-member"
                                  : "badge badge-info"
                              }
                            >
                              {cuota.tipo_cuenta}
                            </span>
                          </td>
                          <td className="tabular">
                            {formatIsoDate(cuota.fecha_pago)}
                          </td>
                          <td className="text-right tabular">
                            {formatCurrency(cuota.monto_cuota)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </main>
  );
}
