declare module '@cashfreepayments/cashfree-js' {
  type CheckoutResult = { error?: unknown; redirect?: boolean; paymentDetails?: unknown };
  type CashfreeClient = { checkout(options: { paymentSessionId: string; redirectTarget?: '_self'|'_blank'|'_top'|'_modal' }): Promise<CheckoutResult> };
  export function load(options: { mode: 'sandbox'|'production' }): Promise<CashfreeClient|null>;
}
