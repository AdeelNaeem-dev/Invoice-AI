/** Sign-in for the hosted app. On your own computer none of this is active. */
import { createHash, createHmac, timingSafeEqual } from "node:crypto";

export const MIN_PASSWORD = 12;
export const SESSION_COOKIE = "invoiceflow_session";
export const SESSION_SECONDS = 7 * 24 * 60 * 60;

const digest = (text: string) => createHash("sha256").update(text).digest();
const same = (a: string, b: string) => timingSafeEqual(digest(a), digest(b));
const sign = (expires: number, user: string, password: string) =>
  createHmac("sha256", password).update(`${user}:${expires}`).digest("hex");

export function account() {
  return { user: process.env.APP_USER || "admin", password: process.env.APP_PASSWORD ?? "" };
}

export function isCorrect(user: string, password: string, expected = account()): boolean {
  return same(`${user}:${password}`, `${expected.user}:${expected.password}`);
}

/** A signed expiry time. Changing the password signs everyone out. */
export function createSession(now = Date.now(), { user, password } = account()): string {
  const expires = Math.floor(now / 1000) + SESSION_SECONDS;
  return `${expires}.${sign(expires, user, password)}`;
}

export function isValidSession(token: string | undefined, now = Date.now(), { user, password } = account()): boolean {
  const [expires, signature] = (token ?? "").split(".");
  if (!signature || !(Number(expires) > now / 1000)) return false;
  return same(signature, sign(Number(expires), user, password));
}

/** Browsers send cookies on requests started by other websites, so writes check where they came from. */
export function isCrossSite(method: string, origin: string | null, host: string | null): boolean {
  if (["GET", "HEAD", "OPTIONS"].includes(method) || !origin) return false;
  return URL.parse(origin)?.host !== host;
}
