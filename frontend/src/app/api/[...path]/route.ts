// Forwards /api/* from the browser to the FastAPI backend, so the browser only
// ever talks to port 3000 and no backend URL or secret ends up in client code.
import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const BACKEND_URL = () => process.env.BACKEND_URL || "http://localhost:8000";

async function forward(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const target = `${BACKEND_URL()}/api/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const init: RequestInit = {
    method: req.method,
    headers: { "content-type": req.headers.get("content-type") ?? "application/json" },
    cache: "no-store",
  };
  // Raw bytes, so recorded audio passes through unchanged as well as JSON.
  if (!["GET", "HEAD"].includes(req.method)) init.body = await req.arrayBuffer();
  try {
    const res = await fetch(target, init);
    return new Response(await res.arrayBuffer(), {
      status: res.status,
      headers: { "content-type": res.headers.get("content-type") ?? "application/json" },
    });
  } catch {
    return Response.json({ detail: "The VoicePay backend is not reachable." }, { status: 502 });
  }
}

export { forward as GET, forward as POST, forward as PATCH, forward as PUT, forward as DELETE };
