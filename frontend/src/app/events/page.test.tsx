import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import EventsPage from "@/app/events/page";
import { getEvents } from "@/lib/api";
import { sampleEvent, secondEvent } from "@/test/fixtures";

vi.mock("@/lib/api", () => ({
  getEvents: vi.fn(),
}));

describe("EventsPage", () => {
  beforeEach(() => {
    vi.mocked(getEvents).mockReset();
    vi.mocked(getEvents).mockResolvedValue([sampleEvent]);
  });

  it("shows a loading status while the initial event request is pending", () => {
    vi.mocked(getEvents).mockReturnValue(new Promise(() => {}));

    render(<EventsPage />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading");
  });

  it("renders returned events and the initial pagination query", async () => {
    render(<EventsPage />);

    expect(await screen.findAllByText(sampleEvent.message)).toHaveLength(2);
    expect(getEvents).toHaveBeenCalledWith(
      expect.objectContaining({ skip: 0, limit: 25 }),
    );
    expect(screen.getByText("1 shown · newest first")).toBeVisible();
  });

  it.each([
    ["Severity", "high", "severity"],
    ["Source", "auth-service", "source"],
    ["Event type", "failed_login", "event_type"],
    ["Outcome", "failure", "event_outcome"],
  ])("applies the %s filter through the event API", async (label, value, key) => {
    const user = userEvent.setup();
    render(<EventsPage />);
    await screen.findAllByText(sampleEvent.message);
    vi.mocked(getEvents).mockClear();

    const control = screen.getByLabelText(label);
    if (label === "Severity" || label === "Outcome") {
      await user.selectOptions(control, value);
    } else {
      await user.type(control, value);
    }
    await user.click(screen.getByRole("button", { name: "Apply" }));

    await waitFor(() => {
      expect(getEvents).toHaveBeenCalledWith(
        expect.objectContaining({
          skip: 0,
          limit: 25,
          [key]: value,
        }),
      );
    });
  });

  it("loads the next page when Load more is selected", async () => {
    const user = userEvent.setup();
    const firstPage = Array.from({ length: 25 }, (_, index) => ({
      ...sampleEvent,
      id: index + 1,
      message: `Event message ${index + 1}`,
    }));
    vi.mocked(getEvents)
      .mockResolvedValueOnce(firstPage)
      .mockResolvedValueOnce([{ ...secondEvent, id: 26 }]);

    render(<EventsPage />);
    expect(await screen.findByText("25 shown · newest first")).toBeVisible();
    vi.mocked(getEvents).mockClear();

    await user.click(screen.getByRole("button", { name: "Load more" }));

    await waitFor(() => {
      expect(getEvents).toHaveBeenCalledWith(
        expect.objectContaining({ skip: 25, limit: 25 }),
      );
    });
    expect(await screen.findAllByText(secondEvent.message)).toHaveLength(2);
    expect(screen.getByText("26 shown · newest first")).toBeVisible();
  });

  it("shows an empty state when no events match", async () => {
    vi.mocked(getEvents).mockResolvedValue([]);

    render(<EventsPage />);

    expect(await screen.findByText("No matching events")).toBeVisible();
  });

  it("shows API failures and retries the request", async () => {
    const user = userEvent.setup();
    vi.mocked(getEvents)
      .mockRejectedValueOnce(new Error("Events unavailable"))
      .mockResolvedValueOnce([sampleEvent]);

    render(<EventsPage />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Events unavailable",
    );
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findAllByText(sampleEvent.message)).toHaveLength(2);
  });

  it("resets all filters and reloads the unfiltered event list", async () => {
    const user = userEvent.setup();
    render(<EventsPage />);
    await screen.findAllByText(sampleEvent.message);
    await user.type(screen.getByLabelText("Source"), "different-source");
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() =>
      expect(getEvents).toHaveBeenLastCalledWith(
        expect.objectContaining({ source: "different-source" }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "Reset" }));

    expect(screen.getByLabelText("Source")).toHaveValue("");
    await waitFor(() =>
      expect(getEvents).toHaveBeenLastCalledWith(
        expect.objectContaining({ skip: 0, limit: 25, source: "" }),
      ),
    );
    expect(await screen.findAllByText(sampleEvent.message)).toHaveLength(2);
  });
});
