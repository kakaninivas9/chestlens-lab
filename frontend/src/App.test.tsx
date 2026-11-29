import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import App from "./App";

describe("ChestLens Lab App", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders sign-in screen with non-diagnostic notice when unauthenticated", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: /ChestLens Lab/i })).toBeInTheDocument();
    expect(screen.getByText(/intended for medical diagnosis/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign in to workspace/i })).toBeInTheDocument();
  });

  it("shows Model not configured and disables Analyze batch when no checkpoint is loaded", async () => {
    localStorage.setItem("chestlens_token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "u1",
              email: "user@test.edu",
              full_name: "Test User",
              role: "user",
              created_at: new Date().toISOString(),
            }),
            { status: 200 }
          )
        );
      }
      if (url.endsWith("/api/submissions")) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      }
      if (url.endsWith("/api/model/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              configured: false,
              model_version: "unconfigured",
              architecture: null,
              message: "Model not configured.",
              disclaimer: "Not for medical diagnosis.",
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response("Not found", { status: 404 }));
    });

    render(<App />);
    const matches = await screen.findAllByText(/Model not configured/i);
    expect(matches.length).toBeGreaterThan(0);
    const analyzeBtn = screen.getByRole("button", { name: /analyze batch/i });
    expect(analyzeBtn).toBeDisabled();
  });
});
