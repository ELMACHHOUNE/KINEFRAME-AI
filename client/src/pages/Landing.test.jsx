import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { Landing } from "./Landing";

describe("Landing", () => {
  it("renders the product promise and CTAs", () => {
    render(<MemoryRouter><Landing /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: /Hand-drawn storyboards/i })).toBeInTheDocument();
    expect(screen.getAllByText(/Create your first animatic/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/From Sketch to Motion/i).length).toBeGreaterThan(0);
  });
});
