import type { NextRequest } from "next/server";
import { askCrm } from "@/lib/crm";

export function POST(request: NextRequest) {
  return askCrm(request, "/public/bookings", {
    method: "POST",
    headers: { "Idempotency-Key": request.headers.get("Idempotency-Key") ?? "" },
  });
}
