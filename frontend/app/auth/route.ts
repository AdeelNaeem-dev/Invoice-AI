import { type NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, SESSION_SECONDS, createSession, isCorrect } from "@/lib/auth";

// A relative address, because behind a host's proxy the server does not know its public one.
const goTo = (path: string) => new NextResponse(null, { status: 303, headers: { Location: path } });

/** Signs in or, with `action=signout`, signs out. */
export async function POST(request: NextRequest) {
  const form = await request.formData();
  if (form.get("action") === "signout") {
    const response = goTo("/login");
    response.cookies.delete(SESSION_COOKIE);
    return response;
  }
  if (!isCorrect(String(form.get("user") ?? ""), String(form.get("password") ?? ""))) {
    await new Promise((resolve) => setTimeout(resolve, 1000)); // slows down guessing
    return goTo("/login?error=1");
  }
  const response = goTo("/");
  response.cookies.set(SESSION_COOKIE, createSession(), {
    httpOnly: true,
    sameSite: "lax",
    secure: request.headers.get("x-forwarded-proto") === "https",
    maxAge: SESSION_SECONDS,
    path: "/",
  });
  return response;
}
