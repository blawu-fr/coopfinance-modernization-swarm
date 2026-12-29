"""Pydantic v2 request and response schemas for the CoopFinance API."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("El campo no puede estar vacío.")
    return cleaned


class UserOut(BaseModel):
    """Public user representation without password hash."""

    model_config = ConfigDict(from_attributes=True)

    usuario_id: int
    email: EmailStr
    id_rol: int
    nombre: str
    edad: int
    direccion: str
    telefono: str


class CuotaOut(BaseModel):
    """Scheduled loan installment response schema."""

    model_config = ConfigDict(from_attributes=True)

    cuota_id: int
    prestamo_id: int
    numero_cuota: int
    fecha_pago: date
    monto_cuota: float


class PrestamoOut(BaseModel):
    """Loan response schema including schedule installments and next due date."""

    model_config = ConfigDict(from_attributes=True)

    prestamo_id: int
    usuario_id: int
    monto: float
    tasa_interes: float
    plazo: int
    fecha_prestamo: date
    fecha_pago_prestamo: date
    tipo_cuenta: Literal["Ahorros", "Aportaciones"]
    fecha_siguiente_pago: date | None = None
    cuotas: list[CuotaOut] = Field(default_factory=list)


class UserWithLoansOut(UserOut):
    """Administrator user view including role and eager-loaded loans."""

    prestamos: list[PrestamoOut] = Field(default_factory=list)


class RegisterRequest(BaseModel):
    """Self-service member registration payload."""

    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    nombre: str = Field(..., min_length=1, max_length=150)
    edad: int = Field(..., ge=18, le=120)
    direccion: str = Field(..., min_length=1, max_length=255)
    telefono: str = Field(..., min_length=1, max_length=50)

    @field_validator("nombre", "direccion", "telefono")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        return _strip_required(value)


class LoginRequest(BaseModel):
    """Credential payload for JWT login."""

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """Bearer token response returned on successful login."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class UserCreateRequest(RegisterRequest):
    """Administrator user creation payload with explicit role selection."""

    id_rol: int = Field(default=0, ge=0, le=1)


class UserUpdateRequest(BaseModel):
    """Administrator user update payload."""

    email: EmailStr
    nombre: str = Field(..., min_length=1, max_length=150)
    edad: int = Field(..., ge=18, le=120)
    direccion: str = Field(..., min_length=1, max_length=255)
    telefono: str = Field(..., min_length=1, max_length=50)
    id_rol: int | None = Field(default=None, ge=0, le=1)

    @field_validator("nombre", "direccion", "telefono")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        return _strip_required(value)


class AhorroOut(BaseModel):
    """Savings record response schema."""

    model_config = ConfigDict(from_attributes=True)

    ahorro_id: int
    usuario_id: int
    monto: float
    fecha_ahorro: date


class AportacionOut(BaseModel):
    """Contribution record response schema."""

    model_config = ConfigDict(from_attributes=True)

    aportacion_id: int
    usuario_id: int
    monto: float
    fecha_aportacion: date


class PrestamoCreateRequest(BaseModel):
    """Administrator loan origination payload."""

    usuario_id: int = Field(..., gt=0)
    monto: float = Field(..., gt=0)
    tasa_interes: float = Field(..., ge=0)
    plazo: int = Field(..., ge=1)
    fecha_prestamo: date = Field(default_factory=date.today)
    fecha_pago_prestamo: date
    tipo_cuenta: Literal["Ahorros", "Aportaciones"]


class FinanceSummaryOut(BaseModel):
    """Aggregated financial summary for the authenticated member."""

    total_ahorros: float
    total_aportaciones: float
    total_prestamos: float
    proximo_pago: date | None = None
    cantidad_ahorros: int
    cantidad_aportaciones: int
    cantidad_prestamos: int


class ReminderOut(BaseModel):
    """Installment reminder entry due the day after the reference date."""

    cuota_id: int
    prestamo_id: int
    numero_cuota: int
    usuario_id: int
    nombre: str
    email: EmailStr
    fecha_pago: date
    monto_cuota: float
    tipo_cuenta: Literal["Ahorros", "Aportaciones"]


class ReminderSendRequest(BaseModel):
    """Optional request body specifying the reminder evaluation date."""

    reference_date: date | None = None


class ReminderSendResponse(BaseModel):
    """Result payload returned after dispatching or simulating reminders."""

    sent_count: int
    skipped_count: int
    mode: Literal["smtp", "simulated"]
    reference_date: date
    recipients: list[ReminderOut] = Field(default_factory=list)
