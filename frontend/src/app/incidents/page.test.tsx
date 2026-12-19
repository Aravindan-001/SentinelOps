import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import IncidentsPage from "@/app/incidents/page";
import {
  getIncident,
  getIncidentEvents,
  getIncidents,
  updateIncidentStatus,
} from "@/lib/api";
import {
  resolvedIncident,
  sampleEvent,
  sampleIncident,
  secondEvent,
} from "@/test/fixtures";
import type { Incident } from "@/lib/types";

vi.mock("@/lib/api", () => ({
  getIncident: vi.fn(),
  getIncidentEvents: vi.fn(),
  getIncidents: vi.fn(),
  updateIncidentStatus: vi.fn(),
}));

describe("IncidentsPage", () => {
  beforeEach(() => {
    vi.mocked(getIncidents).mockReset().mockResolvedValue([sampleIncident]);
    vi.mocked(getIncident).mockReset().mockResolvedValue(sampleIncident);
    vi.mocked(getIncidentEvents).mockReset().mockResolvedValue([sampleEvent]);
    vi.mocked(updateIncidentStatus).mockReset().mockResolvedValue(resolvedIncident);
  });

  it("renders the incident queue, selected details, and associated events", async () => {
    render(<IncidentsPage />);

    expect(
      await screen.findByRole("heading", { name: sampleIncident.title }),
    ).toBeVisible();
    expect(screen.getByText(sampleIncident.rule_name)).toBeVisible();
    expect(screen.getByText("Related events")).toBeVisible();
    expect(screen.getByText(sampleEvent.message)).toBeVisible();
    expect(getIncident).toHaveBeenCalledWith(sampleIncident.id);
    expect(getIncidentEvents).toHaveBeenCalledWith(sampleIncident.id);
  });

  it("loads the selected incident and its related events", async () => {
    const user = userEvent.setup();
    const otherIncident: Incident = {
      ...sampleIncident,
      id: 32,
      title: "Suspicious endpoint process",
      source: "endpoint-agent",
      rule_name: "suspicious_process",
    };
    vi.mocked(getIncidents).mockResolvedValue([
      sampleIncident,
      otherIncident,
    ]);
    vi.mocked(getIncident).mockImplementation(async (id) =>
      id === otherIncident.id ? otherIncident : sampleIncident,
    );
    vi.mocked(getIncidentEvents).mockImplementation(async (id) =>
      id === otherIncident.id ? [secondEvent] : [sampleEvent],
    );

    render(<IncidentsPage />);
    await screen.findByRole("heading", { name: sampleIncident.title });
    await user.click(
      screen.getByRole("button", { name: /Suspicious endpoint process/ }),
    );

    expect(
      await screen.findByRole("heading", { name: otherIncident.title }),
    ).toBeVisible();
    expect(screen.getByText(secondEvent.message)).toBeVisible();
    expect(getIncident).toHaveBeenLastCalledWith(otherIncident.id);
    expect(getIncidentEvents).toHaveBeenLastCalledWith(otherIncident.id);
  });

  it("saves a status change and refreshes the displayed incident", async () => {
    const user = userEvent.setup();
    vi.mocked(getIncidents)
      .mockResolvedValueOnce([sampleIncident])
      .mockResolvedValue([resolvedIncident]);

    render(<IncidentsPage />);
    await screen.findByRole("heading", { name: sampleIncident.title });
    vi.mocked(getIncident).mockResolvedValue(resolvedIncident);
    await user.selectOptions(screen.getByLabelText("Update status"), "resolved");
    await user.click(screen.getByRole("button", { name: "Save status" }));

    expect(updateIncidentStatus).toHaveBeenCalledWith(sampleIncident.id, "resolved");
    expect(await screen.findAllByText("Resolved")).not.toHaveLength(0);
    await waitFor(() =>
      expect(getIncidents).toHaveBeenCalledTimes(2),
    );
    expect(getIncident).toHaveBeenCalledTimes(2);
  });

  it("shows a status update error without changing the displayed status", async () => {
    const user = userEvent.setup();
    vi.mocked(updateIncidentStatus).mockRejectedValue(
      new Error("Status update rejected"),
    );

    render(<IncidentsPage />);
    await screen.findByRole("heading", { name: sampleIncident.title });
    await user.selectOptions(screen.getByLabelText("Update status"), "resolved");
    await user.click(screen.getByRole("button", { name: "Save status" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Status update rejected",
    );
    expect(screen.getAllByText("Open").length).toBeGreaterThan(0);
  });

  it("shows an error when incident details cannot be loaded", async () => {
    vi.mocked(getIncident).mockRejectedValue(
      new Error("Incident details unavailable"),
    );

    render(<IncidentsPage />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Incident details unavailable",
    );
  });

  it("shows an empty state when the incident list is empty", async () => {
    vi.mocked(getIncidents).mockResolvedValue([]);

    render(<IncidentsPage />);

    expect(await screen.findByText("No incidents found")).toBeVisible();
    expect(screen.getByText("Select an incident")).toBeVisible();
  });

  it("shows an API error when the incident list cannot be loaded", async () => {
    vi.mocked(getIncidents).mockRejectedValue(
      new Error("Incident service unavailable"),
    );

    render(<IncidentsPage />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Incident service unavailable",
    );
  });
});
