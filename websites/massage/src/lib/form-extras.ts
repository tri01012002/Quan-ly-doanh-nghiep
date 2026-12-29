import type { FormExtras } from "@/types/spa";

/** What goes with every form. `since`: when the visitor first saw it (Date.now()). */
export function formExtras(since: number, consent: boolean, website: string): FormExtras {
  const query = new URLSearchParams(window.location.search);
  return {
    consent,
    website: website || undefined,
    elapsedSeconds: Math.round((Date.now() - since) / 1000),
    page: window.location.pathname,
    utmSource: query.get("utm_source") ?? undefined,
    utmCampaign: query.get("utm_campaign") ?? undefined,
  };
}

/**
 * One key for one content: pressing Send again after a lost connection is the same form to the CRM, and a changed form
 * is a new one.
 */
export function makeKeeper(prefix: string) {
  let last = { content: "", key: "" };
  return {
    keyFor(content: unknown): string {
      const text = JSON.stringify(content);
      if (text !== last.content) {
        const bytes = crypto.getRandomValues(new Uint8Array(12)); // randomUUID needs https
        last = { content: text, key: `${prefix}-${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}` };
      }
      return last.key;
    },
    forget() {
      last = { content: "", key: "" };
    },
  };
}
