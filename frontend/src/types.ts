export type TipoCuenta = "Ahorros" | "Aportaciones";

export interface User {
  usuario_id: number;
  email: string;
  id_rol: number;
  nombre: string;
  edad: number;
  direccion: string;
  telefono: string;
}

export interface Cuota {
  cuota_id: number;
  prestamo_id: number;
  numero_cuota: number;
  fecha_pago: string;
  monto_cuota: number;
}

export interface Prestamo {
  prestamo_id: number;
  usuario_id: number;
  monto: number;
  tasa_interes: number;
  plazo: number;
  fecha_prestamo: string;
  fecha_pago_prestamo: string;
  tipo_cuenta: TipoCuenta;
  fecha_siguiente_pago: string | null;
  cuotas: Cuota[];
}

export interface UserWithLoans extends User {
  prestamos: Prestamo[];
}

export interface Ahorro {
  ahorro_id: number;
  usuario_id: number;
  monto: number;
  fecha_ahorro: string;
}

export interface Aportacion {
  aportacion_id: number;
  usuario_id: number;
  monto: number;
  fecha_aportacion: string;
}

export interface FinanceSummary {
  total_ahorros: number;
  total_aportaciones: number;
  total_prestamos: number;
  proximo_pago: string | null;
  cantidad_ahorros: number;
  cantidad_aportaciones: number;
  cantidad_prestamos: number;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  user: User;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  nombre: string;
  edad: number;
  direccion: string;
  telefono: string;
}

export interface UserCreatePayload extends RegisterPayload {
  id_rol: number;
}

export interface UserUpdatePayload {
  email: string;
  nombre: string;
  edad: number;
  direccion: string;
  telefono: string;
  id_rol?: number | null;
}

export interface PrestamoCreatePayload {
  usuario_id: number;
  monto: number;
  tasa_interes: number;
  plazo: number;
  fecha_prestamo?: string;
  fecha_pago_prestamo: string;
  tipo_cuenta: TipoCuenta;
}

export interface Reminder {
  cuota_id: number;
  prestamo_id: number;
  numero_cuota: number;
  usuario_id: number;
  nombre: string;
  email: string;
  fecha_pago: string;
  monto_cuota: number;
  tipo_cuenta: TipoCuenta;
}

export interface ReminderSendResponse {
  sent_count: number;
  skipped_count: number;
  mode: "smtp" | "simulated";
  reference_date: string;
  recipients: Reminder[];
}
