import type { ReactNode } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DashboardPage from "@/app/page";
import { getDashboardSummary, getEvents, getIncidents } from "@/lib/api";
import {
  sampleDashboardSummary,
  sampleEvent,
  sampleIncident,
} from "@/test/fixtures";
import type { DashboardSummary } from "@/lib/types";

vi.mock("@/lib/api", () => ({
  getDashboardSummary: vi.fn(),
  getEvents: vi.fn(),
  getIncidents: vi.fn(),
}));

vi.mock("recharts", () => {
  function MockChart({
    data = [],
  }: {
    data?: Array<{ date?: string; name?: string; count?: number }>;
  }) {
    return (
      <div data-testid="chart-data">
        {data.map((point, index) => (
          <span key={`${point.date ?? point.name}-${index}`}>
            {point.date ?? point.name}: {point.count}
          </span>
        ))}
      </div>
    );
  }

  function Wrapper({ children }: { children: ReactNode }) {
    return <div>{children}</div>;
  }

  function Bar({ children }: { children?: ReactNode }) {
    return <>{children}</>;
  }

  return {
    Area: () => null,
    AreaChart: MockChart,
    Bar,
    BarChart: MockChart,
    CartesianGrid: () => null,
    Cell: () => null,
    ResponsiveContainer: Wrapper,
    Tooltip: () => null,
    XAxis: () => null,
    YAxis: () => null,
  };
});

describe("DashboardPage", () => {
  beforeEach(() => {
    vi.mocked(getDashboardSummary).mockReset();
    vi.mocked(getEvents).mockReset();
    vi.mocked(getIncidents).mockReset();
    vi.mocked(getEvents).mockResolvedValue([sampleEvent]);
    vi.mocked(getIncidents).mockResolvedValue([sampleIncident]);
  });

  it("shows a loading state while the dashboard requests are pending", () => {
    vi.mocked(getDashboardSummary).mockReturnValue(new Promise(() => {}));
    vi.mocked(getEvents).mockReturnValue(new Promise(() => {}));
    vi.mocked(getIncidents).mockReturnValue(new Promise(() => {}));

    render(<DashboardPage />);

    expect(screen.getByRole("status", { name: "Loading dashboard" })).toBeVisible();
  });

  it("renders API metrics, event activity, and incident summaries", async () => {
    vi.mocked(getDashboardSummary).mockResolvedValue(sampleDashboardSummary);

    render(<DashboardPage />);

    expect(
      await screen.findByRole("heading", { name: "Detection dashboard" }),
    ).toBeVisible();
    expect(screen.getByText("Total events").parentElement).toHaveTextContent("42");
    expect(screen.getByText("Total incidents").parentElement).toHaveTextContent("5");
    expect(screen.getByText("Active incidents").parentElement).toHaveTextContent("2");
    expect(screen.getByText("High / critical").parentElement).toHaveTextContent("3");
    expect(screen.getByText("Event activity")).toBeVisible();
    expect(screen.getByText("2026-12-19: 3")).toBeVisible();
    expect(screen.getByText("Incidents by severity")).toBeVisible();
    expect(screen.getByText("high: 2")).toBeVisible();
    expect(screen.getByText("Incidents by status")).toBeVisible();
    expect(screen.getByText("open")).toBeVisible();
    expect(screen.getByText("resolved")).toBeVisible();
    expect(
      screen.getByText(/auth-service · Repeated authentication failures/),
    ).toBeVisible();
    expect(screen.getByText(sampleIncident.title)).toBeVisible();
  });

  it("shows an API error and retries the requests", async () => {
    const user = userEvent.setup();
    vi.mocked(getDashboardSummary)
      .mockRejectedValueOnce(new Error("Dashboard unavailable"))
      .mockResolvedValueOnce(sampleDashboardSummary);

    render(<DashboardPage />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Dashboard unavailable",
    );
    await user.click(screen.getByRole("button", { name: "Retry" }));

    expect(
      await screen.findByRole("heading", { name: "Detection dashboard" }),
    ).toBeVisible();
    expect(getDashboardSummary).toHaveBeenCalledTimes(2);
  });

  it("shows empty states when the API reports no events or incidents", async () => {
    const emptySummary: DashboardSummary = {
      ...sampleDashboardSummary,
      total_events: 0,
      total_incidents: 0,
      active_incidents: 0,
      incidents_by_severity: {},
      incidents_by_status: {},
      recent_event_activity: [
        { date: "2026-12-18", count: 0 },
        { date: "2026-12-19", count: 0 },
      ],
    };
    vi.mocked(getDashboardSummary).mockResolvedValue(emptySummary);
    vi.mocked(getEvents).mockResolvedValue([]);
    vi.mocked(getIncidents).mockResolvedValue([]);

    render(<DashboardPage />);

    expect(await screen.findByText("No event activity")).toBeVisible();
    expect(screen.getByText("No incidents recorded")).toBeVisible();
    expect(screen.getByText("No incidents by status")).toBeVisible();
    expect(screen.getByText("No events yet")).toBeVisible();
    expect(screen.getByText("No incidents yet")).toBeVisible();
  });
});
