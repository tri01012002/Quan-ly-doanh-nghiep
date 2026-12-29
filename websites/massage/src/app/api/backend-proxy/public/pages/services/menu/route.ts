import { NextRequest, NextResponse } from "next/server";
import { getServiceMenuByLang } from "@/data/services";
import { resolveLang } from "@/lib/i18n";

export async function GET(request: NextRequest) {
  const lang = resolveLang(request.nextUrl.searchParams.get("lang"));
  return NextResponse.json({
    success: true,
    data: getServiceMenuByLang(lang),
  });
}
