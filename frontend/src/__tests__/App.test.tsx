import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { TOKEN_STORAGE_KEY } from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import type {
  Ahorro,
  Aportacion,
  FinanceSummary,
  Prestamo,
  User,
  UserWithLoans,
} from "../types";
import { calculateMonthlyInstallment } from "../utils/amortization";

const ADMIN_USER: User = {
  usuario_id: 1,
  email: "admin@coopfinance.do",
  id_rol: 1,
  nombre: "Admin Principal",
  edad: 38,
  direccion: "Av. Winston Churchill 101",
  telefono: "809-555-0100",
};

const SOCIO_USER: User = {
  usuario_id: 2,
  email: "socio@coopfinance.do",
  id_rol: 0,
  nombre: "Ana Socio",
  edad: 29,
  direccion: "Calle El Conde 45",
  telefono: "809-555-0199",
};

const MOCK_SUMMARY: FinanceSummary = {
  total_ahorros: 5000,
  total_aportaciones: 2500,
  total_prestamos: 12000,
  proximo_pago: "2026-02-15",
  cantidad_ahorros: 1,
  cantidad_aportaciones: 1,
  cantidad_prestamos: 1,
};

const MOCK_SAVINGS: Ahorro[] = [
  {
    ahorro_id: 101,
    usuario_id: 2,
    monto: 5000,
    fecha_ahorro: "2026-01-10",
  },
];

const MOCK_CONTRIBUTIONS: Aportacion[] = [
  {
    aportacion_id: 201,
    usuario_id: 2,
    monto: 2500,
    fecha_aportacion: "2026-01-12",
  },
];

const MOCK_LOANS: Prestamo[] = [
  {
    prestamo_id: 301,
    usuario_id: 2,
    monto: 12000,
    tasa_interes: 12,
    plazo: 12,
    fecha_prestamo: "2026-01-15",
    fecha_pago_prestamo: "2026-02-15",
    tipo_cuenta: "Ahorros",
    fecha_siguiente_pago: "2026-02-15",
    cuotas: [
      {
        cuota_id: 401,
        prestamo_id: 301,
        numero_cuota: 1,
        fecha_pago: "2026-02-15",
        monto_cuota: 1066.19,
      },
      {
        cuota_id: 402,
        prestamo_id: 301,
        numero_cuota: 2,
        fecha_pago: "2026-03-15",
        monto_cuota: 1066.19,
      },
    ],
  },
];

const MOCK_ADMIN_USERS: UserWithLoans[] = [
  { ...ADMIN_USER, prestamos: [] },
  { ...SOCIO_USER, prestamos: MOCK_LOANS },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function getRequestUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") {
    return input;
  }
  if (input instanceof URL) {
    return input.toString();
  }
  return input.url;
}

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="current-path">{location.pathname}</div>;
}

function renderAt(initialPath: string) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <AuthProvider>
        <LocationProbe />
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("CoopFinance Frontend", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders login page and fills demo credentials on quick-fill click", async () => {
    const user = userEvent.setup();
    renderAt("/login");

    expect(
      screen.getByRole("heading", { name: "Iniciar sesión" }),
    ).toBeInTheDocument();

    const emailInput = screen.getByLabelText("Correo electrónico");
    const passwordInput = screen.getByLabelText("Contraseña");

    expect(emailInput).toHaveValue("");
    expect(passwordInput).toHaveValue("");

    await user.click(screen.getByRole("button", { name: "Usar Admin" }));
    expect(emailInput).toHaveValue("admin@coopfinance.do");
    expect(passwordInput).toHaveValue("AdminCoop2026!");

    await user.click(screen.getByRole("button", { name: "Usar Socio" }));
    expect(emailInput).toHaveValue("socio@coopfinance.do");
    expect(passwordInput).toHaveValue("SocioCoop2026!");
  });

  it("member login navigates to /finanzas and switches all 4 ARIA tabs", async () => {
    const user = userEvent.setup();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = getRequestUrl(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url === "/api/v1/auth/login" && method === "POST") {
        return jsonResponse({
          access_token: "socio-token",
          token_type: "bearer",
          user: SOCIO_USER,
        });
      }
      if (url === "/api/v1/finances/summary" && method === "GET") {
        return jsonResponse(MOCK_SUMMARY);
      }
      if (url === "/api/v1/finances/savings" && method === "GET") {
        return jsonResponse(MOCK_SAVINGS);
      }
      if (url === "/api/v1/finances/contributions" && method === "GET") {
        return jsonResponse(MOCK_CONTRIBUTIONS);
      }
      if (url === "/api/v1/finances/loans" && method === "GET") {
        return jsonResponse(MOCK_LOANS);
      }

      return jsonResponse({ detail: `Unexpected request: ${method} ${url}` }, 500);
    });

    renderAt("/login");

    await user.click(screen.getByRole("button", { name: "Usar Socio" }));
    await user.click(
      screen.getByRole("button", { name: "Entrar al libro mayor" }),
    );

    expect(
      await screen.findByRole("heading", { name: "Mis Finanzas" }),
    ).toBeInTheDocument();
    const ahorrosTab = await screen.findByRole("tab", { name: /^Ahorros\b/i });
    expect(screen.getByTestId("current-path")).toHaveTextContent("/finanzas");

    expect(document.getElementById("summary-card-ahorros")).toHaveTextContent(
      "$5,000.00",
    );
    expect(
      document.getElementById("summary-card-aportaciones"),
    ).toHaveTextContent("$2,500.00");
    expect(document.getElementById("summary-card-prestamos")).toHaveTextContent(
      "$12,000.00",
    );
    expect(
      document.getElementById("summary-card-proximo-pago"),
    ).toHaveTextContent("15/02/2026");

    const aportacionesTab = screen.getByRole("tab", {
      name: /^Aportaciones\b/i,
    });
    const prestamosTab = screen.getByRole("tab", { name: /^Préstamos\b/i });
    const cuotasTab = screen.getByRole("tab", {
      name: /^Calendario de Cuotas\b/i,
    });

    expect(ahorrosTab).toHaveAttribute("aria-selected", "true");
    expect(aportacionesTab).toHaveAttribute("aria-selected", "false");
    expect(prestamosTab).toHaveAttribute("aria-selected", "false");
    expect(cuotasTab).toHaveAttribute("aria-selected", "false");

    const ahorrosPanel = screen.getByRole("tabpanel", { name: /^Ahorros\b/i });
    expect(ahorrosPanel).toBeVisible();
    expect(within(ahorrosPanel).getByText("#101")).toBeInTheDocument();
    expect(within(ahorrosPanel).getByText("10/01/2026")).toBeInTheDocument();
    expect(within(ahorrosPanel).getByText("$5,000.00")).toBeInTheDocument();

    await user.click(aportacionesTab);
    expect(ahorrosTab).toHaveAttribute("aria-selected", "false");
    expect(aportacionesTab).toHaveAttribute("aria-selected", "true");
    expect(prestamosTab).toHaveAttribute("aria-selected", "false");
    expect(cuotasTab).toHaveAttribute("aria-selected", "false");

    const aportacionesPanel = screen.getByRole("tabpanel", {
      name: /^Aportaciones\b/i,
    });
    expect(aportacionesPanel).toBeVisible();
    expect(within(aportacionesPanel).getByText("#201")).toBeInTheDocument();
    expect(
      within(aportacionesPanel).getByText("12/01/2026"),
    ).toBeInTheDocument();
    expect(
      within(aportacionesPanel).getByText("$2,500.00"),
    ).toBeInTheDocument();

    await user.click(prestamosTab);
    expect(ahorrosTab).toHaveAttribute("aria-selected", "false");
    expect(aportacionesTab).toHaveAttribute("aria-selected", "false");
    expect(prestamosTab).toHaveAttribute("aria-selected", "true");
    expect(cuotasTab).toHaveAttribute("aria-selected", "false");

    const prestamosPanel = screen.getByRole("tabpanel", {
      name: /^Préstamos\b/i,
    });
    expect(prestamosPanel).toBeVisible();
    expect(within(prestamosPanel).getByText("#301")).toBeInTheDocument();
    expect(within(prestamosPanel).getByText("$12,000.00")).toBeInTheDocument();
    expect(within(prestamosPanel).getByText("12.00%")).toBeInTheDocument();
    expect(within(prestamosPanel).getByText("12 meses")).toBeInTheDocument();
    expect(within(prestamosPanel).getByText("15/01/2026")).toBeInTheDocument();
    expect(within(prestamosPanel).getByText("15/02/2026")).toBeInTheDocument();

    await user.click(cuotasTab);
    expect(ahorrosTab).toHaveAttribute("aria-selected", "false");
    expect(aportacionesTab).toHaveAttribute("aria-selected", "false");
    expect(prestamosTab).toHaveAttribute("aria-selected", "false");
    expect(cuotasTab).toHaveAttribute("aria-selected", "true");

    const cuotasPanel = screen.getByRole("tabpanel", {
      name: /^Calendario de Cuotas\b/i,
    });
    expect(cuotasPanel).toBeVisible();
    expect(within(cuotasPanel).getByText("#1")).toBeInTheDocument();
    expect(within(cuotasPanel).getByText("#2")).toBeInTheDocument();
    expect(within(cuotasPanel).getByText("15/02/2026")).toBeInTheDocument();
    expect(within(cuotasPanel).getByText("15/03/2026")).toBeInTheDocument();
    expect(within(cuotasPanel).getAllByText("$1,066.19")).toHaveLength(2);
  });

  it("redirects authenticated non-admin member away from /admin to /finanzas", async () => {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, "socio-token");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = getRequestUrl(input);

      if (url === "/api/v1/auth/me") {
        return jsonResponse(SOCIO_USER);
      }
      if (url === "/api/v1/finances/summary") {
        return jsonResponse(MOCK_SUMMARY);
      }
      if (url === "/api/v1/finances/savings") {
        return jsonResponse(MOCK_SAVINGS);
      }
      if (url === "/api/v1/finances/contributions") {
        return jsonResponse(MOCK_CONTRIBUTIONS);
      }
      if (url === "/api/v1/finances/loans") {
        return jsonResponse(MOCK_LOANS);
      }
      if (
        url.startsWith("/api/v1/admin/users") ||
        url.startsWith("/api/v1/admin/reminders/due-tomorrow")
      ) {
        return jsonResponse(
          { detail: "Acceso restringido a administradores." },
          403,
        );
      }

      return jsonResponse({ detail: `Unexpected request: ${url}` }, 500);
    });

    renderAt("/admin");

    expect(
      await screen.findByRole("heading", { name: "Mis Finanzas" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("current-path")).toHaveTextContent("/finanzas");
    expect(
      screen.queryByRole("heading", { name: "Consola Admin" }),
    ).not.toBeInTheDocument();
  });

  it("calculateMonthlyInstallment uses French monthly amortization formula", () => {
    expect(calculateMonthlyInstallment(12000, 12, 12)).toBe(1066.19);
    expect(calculateMonthlyInstallment(12000, 0, 12)).toBe(1000);
  });

  it("admin console renders live French amortization preview in loan origination form", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem(TOKEN_STORAGE_KEY, "admin-token");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = getRequestUrl(input);

      if (url === "/api/v1/auth/me") {
        return jsonResponse(ADMIN_USER);
      }
      if (url.startsWith("/api/v1/admin/users")) {
        return jsonResponse(MOCK_ADMIN_USERS);
      }
      if (url.startsWith("/api/v1/admin/reminders/due-tomorrow")) {
        return jsonResponse([]);
      }

      return jsonResponse({ detail: `Unexpected request: ${url}` }, 500);
    });

    renderAt("/admin");

    expect(
      await screen.findByRole("heading", { name: "Consola Admin" }),
    ).toBeInTheDocument();

    const montoInput = screen.getByLabelText("Monto principal");
    const tasaInput = screen.getByLabelText("Tasa APR (%)");
    const plazoInput = screen.getByLabelText("Plazo (meses)");

    await user.clear(montoInput);
    await user.type(montoInput, "12000");

    await user.clear(tasaInput);
    await user.type(tasaInput, "12");

    await user.clear(plazoInput);
    await user.type(plazoInput, "12");

    expect(screen.getByTestId("loan-preview-amount")).toHaveTextContent(
      "1,066.19",
    );
  });

  it("login shows API error message on invalid credentials (401)", async () => {
    const user = userEvent.setup();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = getRequestUrl(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url === "/api/v1/auth/login" && method === "POST") {
        return jsonResponse({ detail: "Credenciales inválidas." }, 401);
      }

      return jsonResponse({ detail: `Unexpected request: ${method} ${url}` }, 500);
    });

    renderAt("/login");

    await user.type(
      screen.getByLabelText("Correo electrónico"),
      "socio@coopfinance.do",
    );
    await user.type(screen.getByLabelText("Contraseña"), "wrong-password");
    await user.click(
      screen.getByRole("button", { name: "Entrar al libro mayor" }),
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Credenciales inválidas.");
    expect(screen.getByTestId("current-path")).toHaveTextContent("/login");
    expect(window.localStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull();
  });
});
