const currencyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatCurrency(value: number): string {
  if (!Number.isFinite(value)) {
    return currencyFormatter.format(0);
  }
  return currencyFormatter.format(value);
}

export function calculateMonthlyInstallment(
  monto: number,
  tasaInteresApr: number,
  plazo: number,
): number {
  if (
    !Number.isFinite(monto) ||
    !Number.isFinite(tasaInteresApr) ||
    !Number.isFinite(plazo) ||
    monto <= 0 ||
    tasaInteresApr < 0 ||
    plazo <= 0
  ) {
    return 0;
  }

  if (tasaInteresApr === 0) {
    return Math.round((monto / plazo) * 100) / 100;
  }

  const monthlyRate = tasaInteresApr / 100 / 12;
  const factor = (1 + monthlyRate) ** plazo;
  const payment = (monto * (monthlyRate * factor)) / (factor - 1);
  return Math.round((payment + Number.EPSILON) * 100) / 100;
}
