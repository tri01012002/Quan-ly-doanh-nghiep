// TypeScript | route.ts | Next.js App Router | Danama Spa
export const dynamic = "force-dynamic";

export function GET() {
  return new Response("danama-ok", {
    headers: { "Cache-Control": "no-store, max-age=0" },
  });
}
