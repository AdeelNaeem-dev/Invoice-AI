import { describe, expect, it } from "vitest";
import { SESSION_SECONDS, createSession, isCorrect, isCrossSite, isValidSession } from "../lib/auth";

const account = { user: "admin", password: "made-up-password" };

describe("hosted sign-in", () => {
  it("accepts only the exact user and password", () => {
    expect(isCorrect("admin", "made-up-password", account)).toBe(true);
    expect(isCorrect("admin", "wrong", account)).toBe(false);
    expect(isCorrect("other", "made-up-password", account)).toBe(false);
  });

  it("rejects expired, forged and outdated sessions", () => {
    const now = Date.now();
    const token = createSession(now, account);
    expect(isValidSession(token, now, account)).toBe(true);
    expect(isValidSession(token, now + (SESSION_SECONDS + 1) * 1000, account)).toBe(false);
    expect(isValidSession(token.replace(/^\d+/, "9999999999"), now, account)).toBe(false);
    expect(isValidSession(token, now, { ...account, password: "a-new-password" })).toBe(false);
    expect(isValidSession(undefined, now, account)).toBe(false);
  });

  it("blocks writes started by another website", () => {
    expect(isCrossSite("POST", "https://evil.example", "app.example")).toBe(true);
    expect(isCrossSite("DELETE", "not a url", "app.example")).toBe(true);
    expect(isCrossSite("POST", "https://app.example", "app.example")).toBe(false);
    expect(isCrossSite("GET", "https://evil.example", "app.example")).toBe(false);
  });
});
