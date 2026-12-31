import { describe, it, expect } from "vitest";
import { GET } from "./route";

describe("auth callback open-redirect guard", () => {
  it.each([
    ["//evil.com", "http://localhost:3000/"],
    ["/%5cevil.com", "http://localhost:3000/"],
    ["%20//evil.com", "http://localhost:3000/"],
    ["https://evil.com", "http://localhost:3000/"],
    ["/\\evil.com", "http://localhost:3000/"],
  ])("blocks unsafe next=%s", async (unsafeNext, expectedLocation) => {
    const url = `http://localhost:3000/auth/callback?next=${encodeURIComponent(unsafeNext)}`;
    const res = await GET(new Request(url));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toBe(expectedLocation);
  });

  it("allows safe relative paths with query strings", async () => {
    const url =
      "http://localhost:3000/auth/callback?next=" +
      encodeURIComponent("/citizen/grievances?page=2");
    const res = await GET(new Request(url));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toBe(
      "http://localhost:3000/citizen/grievances?page=2"
    );
  });
});
