export function trackEvent(
  eventName: string,
  params: Record<string, string | number | boolean | undefined | null> = {}
): void {
  if (typeof window === "undefined") return;
  const clean = Object.fromEntries(
    Object.entries(params).filter(([, value]) => value != null)
  );
  const w = window as unknown as {
    gtag?: (cmd: string, name: string, payload: Record<string, unknown>) => void;
    dataLayer?: Array<Record<string, unknown>>;
  };
  if (typeof w.gtag === "function") {
    w.gtag("event", eventName, clean);
  } else if (Array.isArray(w.dataLayer)) {
    w.dataLayer.push({ event: eventName, ...clean });
  }
}

export function dispatchBookingOpen(detail?: {
  serviceId?: number;
  optionId?: number;
}): void {
  if (typeof window === "undefined") return;
  if (detail && (detail.serviceId || detail.optionId)) {
    window.dispatchEvent(new CustomEvent("public-booking-open", { detail }));
  } else {
    window.dispatchEvent(new CustomEvent("public-booking-open"));
  }
}
