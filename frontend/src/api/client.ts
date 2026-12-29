import type {
  Ahorro,
  Aportacion,
  FinanceSummary,
  LoginPayload,
  Prestamo,
  PrestamoCreatePayload,
  RegisterPayload,
  Reminder,
  ReminderSendResponse,
  TokenResponse,
  User,
  UserCreatePayload,
  UserUpdatePayload,
  UserWithLoans,
} from "../types";

export const TOKEN_STORAGE_KEY = "coopfinance_token";

type UnauthorizedHandler = () => void;

let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setOnUnauthorized(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

export function getStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Storage unavailable (private browsing or restricted context)
  }
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

interface ValidationErrorItem {
  loc?: Array<string | number>;
  msg?: string;
}

interface ErrorResponseBody {
  detail?: string | ValidationErrorItem[];
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (typeof payload !== "object" || payload === null) {
    return fallback;
  }
  const body = payload as ErrorResponseBody;
  if (typeof body.detail === "string" && body.detail.trim()) {
    return body.detail;
  }
  if (Array.isArray(body.detail) && body.detail.length > 0) {
    return body.detail
      .map((item) => {
        const field = item.loc ? String(item.loc[item.loc.length - 1] ?? "") : "";
        const msg = item.msg ?? "Valor inválido";
        return field ? `${field}: ${msg}` : msg;
      })
      .join(" · ");
  }
  return fallback;
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  skipAuthRedirect?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, headers: customHeaders, skipAuthRedirect = false, ...rest } = options;
  const token = getStoredToken();
  const headers = new Headers(customHeaders);

  if (body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`/api/v1${path}`, {
    ...rest,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (response.status === 401 && !skipAuthRedirect && unauthorizedHandler) {
    unauthorizedHandler();
  }

  if (!response.ok) {
    let message = `Error de solicitud (${response.status}).`;
    try {
      const errorData: unknown = await response.json();
      message = extractErrorMessage(errorData, message);
    } catch {
      // Non-JSON response body
    }
    throw new ApiError(response.status, message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export const apiClient = {
  login(payload: LoginPayload): Promise<TokenResponse> {
    return request<TokenResponse>("/auth/login", {
      method: "POST",
      body: payload,
      skipAuthRedirect: true,
    });
  },

  register(payload: RegisterPayload): Promise<User> {
    return request<User>("/auth/register", {
      method: "POST",
      body: payload,
      skipAuthRedirect: true,
    });
  },

  getMe(): Promise<User> {
    return request<User>("/auth/me");
  },

  getFinanceSummary(): Promise<FinanceSummary> {
    return request<FinanceSummary>("/finances/summary");
  },

  getSavings(): Promise<Ahorro[]> {
    return request<Ahorro[]>("/finances/savings");
  },

  getContributions(): Promise<Aportacion[]> {
    return request<Aportacion[]>("/finances/contributions");
  },

  getLoans(): Promise<Prestamo[]> {
    return request<Prestamo[]>("/finances/loans");
  },

  getAdminUsers(skip = 0, limit = 100): Promise<UserWithLoans[]> {
    const query = new URLSearchParams({
      skip: String(skip),
      limit: String(limit),
    });
    return request<UserWithLoans[]>(`/admin/users?${query.toString()}`);
  },

  createAdminUser(payload: UserCreatePayload): Promise<User> {
    return request<User>("/admin/users", {
      method: "POST",
      body: payload,
    });
  },

  updateAdminUser(userId: number, payload: UserUpdatePayload): Promise<User> {
    return request<User>(`/admin/users/${userId}`, {
      method: "PUT",
      body: payload,
    });
  },

  deleteAdminUser(userId: number): Promise<void> {
    return request<void>(`/admin/users/${userId}`, {
      method: "DELETE",
    });
  },

  createAdminLoan(payload: PrestamoCreatePayload): Promise<Prestamo> {
    return request<Prestamo>("/admin/loans", {
      method: "POST",
      body: payload,
    });
  },

  getDueTomorrowReminders(referenceDate?: string): Promise<Reminder[]> {
    const query = referenceDate
      ? `?${new URLSearchParams({ reference_date: referenceDate }).toString()}`
      : "";
    return request<Reminder[]>(`/admin/reminders/due-tomorrow${query}`);
  },

  sendDueTomorrowReminders(referenceDate?: string): Promise<ReminderSendResponse> {
    return request<ReminderSendResponse>("/admin/reminders/send", {
      method: "POST",
      body: referenceDate ? { reference_date: referenceDate } : {},
    });
  },
};
