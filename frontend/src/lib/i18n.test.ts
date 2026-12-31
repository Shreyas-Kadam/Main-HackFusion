import { describe, it, expect } from "vitest";
import { t, setLang, getLang, translations } from "@/lib/i18n";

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

  it("contains zero em dashes or en dashes across en, hi, and mr", () => {
    for (const [lang, dict] of Object.entries(translations)) {
      for (const [key, value] of Object.entries(dict)) {
        expect(value, `${lang}.${key} should not contain em dash`).not.toContain("—");
        expect(value, `${lang}.${key} should not contain en dash`).not.toContain("–");
      }
    }
  });
});
