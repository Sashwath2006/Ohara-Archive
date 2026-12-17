/**
 * GET /api/health  — proxy → FastAPI backend health check
 * Confirms the frontend ↔ backend link is live.
 */

import { NextResponse } from "next/server";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080";

export async function GET() {
  try {
    const res = await fetch(`${API_URL}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    const data = await res.json();
    return NextResponse.json({ frontend: "ok", backend: data }, { status: 200 });
  } catch (err) {
    return NextResponse.json(
      { frontend: "ok", backend: "unreachable", error: String(err) },
      { status: 503 },
    );
  }
}
