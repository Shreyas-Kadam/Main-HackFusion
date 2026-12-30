"use client";

import { useState } from "react";

export default function PhoneOnboardingPage() {
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"phone" | "otp">("phone");

  async function startVerification() {
    const res = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL}/api/v1/auth/phone/start`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone_e164: phone }),
      },
    );
    if (res.ok) setStep("otp");
    else alert("Failed to start verification");
  }

  async function verifyOtp() {
    const res = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL}/api/v1/auth/phone/verify`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone_e164: phone, otp }),
      },
    );
    if (res.ok) {
      window.location.href = "/citizen/dashboard";
    } else {
      alert("Invalid OTP");
    }
  }

  return (
    <div className="max-w-md mx-auto p-4">
      <h2 className="text-2xl font-bold mb-6">Phone Verification</h2>
      {step === "phone" ? (
        <>
          <input
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+91 99999 99999"
            className="w-full p-2 border rounded mb-4"
          />
          <button onClick={startVerification} className="w-full py-3 bg-blue-600 text-white rounded">
            Send OTP
          </button>
        </>
      ) : (
        <>
          <input
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
            placeholder="123456"
            className="w-full p-2 border rounded mb-4"
          />
          <button onClick={verifyOtp} className="w-full py-3 bg-blue-600 text-white rounded">
            Verify
          </button>
        </>
      )}
    </div>
  );
}
