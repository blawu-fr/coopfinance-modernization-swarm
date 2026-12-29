"""SQLAlchemy 2.0 ORM models for CoopFinance."""

from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


class Usuario(Base):
    """Cooperative member or administrator account."""

    __tablename__ = "usuarios"

    usuario_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    contrasena: Mapped[str] = mapped_column(String(255), nullable=False)
    id_rol: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    edad: Mapped[int] = mapped_column(Integer, nullable=False)
    direccion: Mapped[str] = mapped_column(String(255), nullable=False)
    telefono: Mapped[str] = mapped_column(String(50), nullable=False)

    ahorros: Mapped[list["Ahorro"]] = relationship(
        back_populates="usuario",
        cascade="all, delete-orphan",
    )
    aportaciones: Mapped[list["Aportacion"]] = relationship(
        back_populates="usuario",
        cascade="all, delete-orphan",
    )
    prestamos: Mapped[list["Prestamo"]] = relationship(
        back_populates="usuario",
        cascade="all, delete-orphan",
    )


class Ahorro(Base):
    """Savings ledger entry linked to a member."""

    __tablename__ = "ahorros"
    __table_args__ = (
        CheckConstraint("monto > 0", name="ck_ahorros_monto_positive"),
    )

    ahorro_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuarios.usuario_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    fecha_ahorro: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)

    usuario: Mapped["Usuario"] = relationship(back_populates="ahorros")


class Aportacion(Base):
    """Contribution ledger entry linked to a member."""

    __tablename__ = "aportaciones"
    __table_args__ = (
        CheckConstraint("monto > 0", name="ck_aportaciones_monto_positive"),
    )

    aportacion_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuarios.usuario_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    fecha_aportacion: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)

    usuario: Mapped["Usuario"] = relationship(back_populates="aportaciones")


class Prestamo(Base):
    """Loan header record with repayment schedule installments."""

    __tablename__ = "prestamos"
    __table_args__ = (
        CheckConstraint("monto > 0", name="ck_prestamos_monto_positive"),
        CheckConstraint("tasa_interes >= 0", name="ck_prestamos_tasa_non_negative"),
        CheckConstraint("plazo >= 1", name="ck_prestamos_plazo_positive"),
    )

    prestamo_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("usuarios.usuario_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tasa_interes: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    plazo: Mapped[int] = mapped_column(Integer, nullable=False)
    fecha_prestamo: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_pago_prestamo: Mapped[date] = mapped_column(Date, nullable=False)
    tipo_cuenta: Mapped[str] = mapped_column(
        Enum("Ahorros", "Aportaciones", name="tipo_cuenta_enum", native_enum=False),
        nullable=False,
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="prestamos")
    cuotas: Mapped[list["PrestamoCuota"]] = relationship(
        back_populates="prestamo",
        cascade="all, delete-orphan",
        order_by="PrestamoCuota.numero_cuota",
    )


class PrestamoCuota(Base):
    """Individual scheduled installment belonging to a loan."""

    __tablename__ = "prestamos_cuotas"
    __table_args__ = (
        UniqueConstraint(
            "prestamo_id",
            "numero_cuota",
            name="uq_prestamos_cuotas_prestamo_numero",
        ),
        CheckConstraint("numero_cuota >= 1", name="ck_cuotas_numero_positive"),
        CheckConstraint("monto_cuota >= 0", name="ck_cuotas_monto_non_negative"),
    )

    cuota_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prestamo_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("prestamos.prestamo_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    numero_cuota: Mapped[int] = mapped_column(Integer, nullable=False)
    fecha_pago: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    monto_cuota: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    prestamo: Mapped["Prestamo"] = relationship(back_populates="cuotas")
