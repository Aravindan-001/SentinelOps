import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Panel,
  SectionHeading,
  SeverityBadge,
  StatusBadge,
} from "@/components/ui";

describe("shared UI components", () => {
  it("exposes a labelled loading status", () => {
    render(<LoadingState label="Loading incidents" />);

    expect(screen.getByRole("status", { name: "Loading incidents" })).toBeVisible();
  });

  it("shows an error and invokes its retry action", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    render(<ErrorState message="API unavailable" onRetry={onRetry} />);

    expect(screen.getByRole("alert")).toHaveTextContent("API unavailable");
    await user.click(screen.getByRole("button", { name: "Retry" }));

    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("renders a meaningful empty state", () => {
    render(
      <EmptyState title="No events found" detail="Try changing the filters." />,
    );

    expect(screen.getByText("No events found")).toBeVisible();
    expect(screen.getByText("Try changing the filters.")).toBeVisible();
  });

  it("renders panel content and an optional section action", () => {
    render(
      <Panel>
        <SectionHeading
          title="Incident queue"
          detail="Newest first"
          action={<button type="button">Refresh incidents</button>}
        />
        <p>Queue content</p>
      </Panel>,
    );

    expect(screen.getByText("Queue content")).toBeVisible();
    expect(screen.getByRole("heading", { name: "Incident queue" })).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Refresh incidents" }),
    ).toBeVisible();
  });

  it("labels severity and incident status badges", () => {
    render(
      <>
        <SeverityBadge severity="critical" />
        <StatusBadge status="in_progress" />
      </>,
    );

    expect(screen.getByText("Critical")).toBeVisible();
    expect(screen.getByText("In Progress")).toBeVisible();
  });
});
