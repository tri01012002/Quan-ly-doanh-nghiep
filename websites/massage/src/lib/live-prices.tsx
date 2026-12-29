"use client";

import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import { getServicesByLang } from "@/data/services";
import { publicApi } from "@/lib/api-client";
import type { LangCode, LivePrices, ServiceItem } from "@/types/spa";

const Prices = createContext<LivePrices>({});

/** The prices printed in src/data/services.ts, until the CRM's price list has answered. */
export function LivePricesProvider({ children }: { children: React.ReactNode }) {
  const [prices, setPrices] = useState<LivePrices>({});
  useEffect(() => {
    let alive = true;
    publicApi
      .getPrices()
      .then((res) => alive && setPrices(res.data))
      .catch(() => {
        // the printed prices stay
      });
    return () => {
      alive = false;
    };
  }, []);
  return <Prices.Provider value={prices}>{children}</Prices.Provider>;
}

export const useLivePrices = () => useContext(Prices);

export function withPrices(service: ServiceItem, prices: LivePrices): ServiceItem {
  if (!service.priceOptions.some((o) => prices[o.id])) return service;
  return { ...service, priceOptions: service.priceOptions.map((o) => ({ ...o, ...prices[o.id] })) };
}

export function useServices(lang: LangCode): ServiceItem[] {
  const prices = useLivePrices();
  return useMemo(() => getServicesByLang(lang).map((s) => withPrices(s, prices)), [lang, prices]);
}
