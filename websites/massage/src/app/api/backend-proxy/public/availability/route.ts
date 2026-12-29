import type { NextRequest } from "next/server";
import { askCrm } from "@/lib/crm";

export const dynamic = "force-dynamic";

export function GET(request: NextRequest) {
  return askCrm(request, `/public/availability${request.nextUrl.search}`);
}
