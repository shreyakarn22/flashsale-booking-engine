// Money is integer paise everywhere. Only format at the edge.
const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

export function formatInr(paise: number): string {
  return inr.format(paise / 100);
}

// The all-in price is what the API says: price plus fee. The frontend never
// works out the fee itself.
export function allInPaise(p: { price_paise: number; fee_paise: number }): number {
  return p.price_paise + p.fee_paise;
}
