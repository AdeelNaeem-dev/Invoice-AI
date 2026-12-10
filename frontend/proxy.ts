import { type NextRequest, NextResponse } from "next/server";
import { MIN_PASSWORD, SESSION_COOKIE, account, isCrossSite, isValidSession } from "@/lib/auth";

// What a visitor needs to see the sign-in page itself.
const PUBLIC = /^\/(login$|auth$|_next\/|favicon\.ico$)/;

/** One sign-in in front of every page, file and API call. */
export function proxy(request: NextRequest) {
  const { password } = account();
  const hosted = process.env.NEXT_PUBLIC_HOSTED === "1";
  if (!hosted && !password) return NextResponse.next();
  // Fail closed: a hosted copy without a strong password shows nothing.
  if (password.length < MIN_PASSWORD) {
    return new NextResponse(`Set the APP_PASSWORD variable to at least ${MIN_PASSWORD} characters.`, { status: 503 });
  }
  if (isCrossSite(request.method, request.headers.get("origin"), request.headers.get("host"))) {
    return NextResponse.json({ detail: "Origin not allowed" }, { status: 403 });
  }
  const { pathname } = request.nextUrl;
  if (PUBLIC.test(pathname)) return NextResponse.next();
  if (!isValidSession(request.cookies.get(SESSION_COOKIE)?.value)) {
    if (pathname.startsWith("/api/")) return NextResponse.json({ detail: "Sign in to continue." }, { status: 401 });
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    return NextResponse.redirect(url);
  }
  // The origin was checked here; the API behind this only knows its local address.
  const headers = new Headers(request.headers);
  headers.delete("origin");
  headers.delete("cookie");
  return NextResponse.next({ request: { headers } });
}
