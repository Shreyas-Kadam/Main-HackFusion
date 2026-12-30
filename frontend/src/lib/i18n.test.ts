import { describe, it, expect } from "vitest";
import { t, setLang, getLang } from "@/lib/i18n";

describe("i18n", () => {
  it("returns English translations by default", () => {
    expect(t("app.name")).toBe("HackFusion");
    expect(t("sign.in")).toBe("Sign in");
  });

  it("returns Hindi translations when set", () => {
    setLang("hi");
    expect(t("app.name")).toBe("हैकफ्यूजन");
    expect(t("sign.in")).toBe("साइन इन करें");
    setLang("en");
  });

  it("returns Marathi translations when set", () => {
    setLang("mr");
    expect(t("app.name")).toBe("हॅकफ्युजन");
    expect(t("sign.in")).toBe("साइन इन करा");
    setLang("en");
  });

  it("falls back to key when translation missing", () => {
    expect(t("nonexistent.key")).toBe("nonexistent.key");
  });

  it("persists language in localStorage", () => {
    setLang("hi");
    expect(getLang()).toBe("hi");
    setLang("en");
  });
});
