import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  getDashboardSummary,
  getEvents,
  getIncident,
  getIncidentEvents,
  getIncidents,
  updateIncidentStatus,
} from "@/lib/api";
import { resolvedIncident, sampleDashboardSummary, sampleEvent, sampleIncident } from "@/test/fixtures";

function jsonResponse(
  body: unknown,
  status = 200,
  statusText = status === 200 ? "OK" : "Error",
): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    statusText,
    headers: { "Content-Type": "application/json" },
  });
}

describe("API client", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("gets the dashboard summary and returns decoded JSON", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(sampleDashboardSummary));

    await expect(getDashboardSummary()).resolves.toEqual(sampleDashboardSummary);
    expect(fetchMock).toHaveBeenCalledWith(
      "/backend-api/v1/dashboard/summary",
      expect.objectContaining({ cache: "no-store" }),
    );
  });

  it("gets events without adding an empty query string", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse([sampleEvent]));

    await expect(getEvents()).resolves.toEqual([sampleEvent]);
    expect(fetchMock).toHaveBeenCalledWith(
      "/backend-api/v1/events",
      expect.objectContaining({ cache: "no-store" }),
    );
  });

  it("serializes multiple event filters and pagination parameters", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse([sampleEvent]));

    await getEvents({
      skip: 25,
      limit: 25,
      severity: "high",
      source: "auth-service",
      event_type: "failed_login",
      event_outcome: "failure",
    });

    const requestUrl = new URL(String(fetchMock.mock.calls[0][0]), "http://localhost");
    expect(requestUrl.pathname).toBe("/backend-api/v1/events");
    expect(Object.fromEntries(requestUrl.searchParams)).toEqual({
      skip: "25",
      limit: "25",
      severity: "high",
      source: "auth-service",
      event_type: "failed_login",
      event_outcome: "failure",
    });
  });

  it("omits empty and undefined event query values", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse([]));

    await getEvents({
      skip: 0,
      limit: 25,
      severity: "",
      source: undefined,
      event_type: "failed_login",
      event_outcome: undefined,
    });

    const requestUrl = new URL(String(fetchMock.mock.calls[0][0]), "http://localhost");
    expect(Object.fromEntries(requestUrl.searchParams)).toEqual({
      skip: "0",
      limit: "25",
      event_type: "failed_login",
    });
  });

  it("uses default incident pagination", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse([sampleIncident]));

    await expect(getIncidents()).resolves.toEqual([sampleIncident]);
    expect(fetchMock).toHaveBeenCalledWith(
      "/backend-api/v1/incidents?skip=0&limit=100",
      expect.any(Object),
    );
  });

  it("uses custom incident pagination", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse([]));

    await getIncidents(15, 30);

    expect(fetchMock).toHaveBeenCalledWith(
      "/backend-api/v1/incidents?skip=30&limit=15",
      expect.any(Object),
    );
  });

  it("gets one incident by its identifier", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(sampleIncident));

    await expect(getIncident(31)).resolves.toEqual(sampleIncident);
    expect(fetchMock.mock.calls[0][0]).toBe("/backend-api/v1/incidents/31");
  });

  it("gets the events associated with an incident", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse([sampleEvent]));

    await expect(getIncidentEvents(31)).resolves.toEqual([sampleEvent]);
    expect(fetchMock.mock.calls[0][0]).toBe(
      "/backend-api/v1/incidents/31/events",
    );
  });

  it("updates incident status with PATCH and JSON content", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(resolvedIncident));

    await expect(updateIncidentStatus(31, "resolved")).resolves.toEqual(
      resolvedIncident,
    );

    expect(fetchMock).toHaveBeenCalledWith(
      "/backend-api/v1/incidents/31",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ status: "resolved" }),
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
      }),
    );
  });

  it("uses the backend detail message for HTTP errors", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: "Incident cannot be updated." }, 409, "Conflict"),
    );

    await expect(updateIncidentStatus(31, "resolved")).rejects.toThrow(
      "Incident cannot be updated.",
    );
  });

  it("falls back to the HTTP status and status text when no detail is present", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ error: "unavailable" }, 503, "Service Unavailable"));

    await expect(getDashboardSummary()).rejects.toThrow(
      "Request failed (503): Service Unavailable",
    );
  });

  it("falls back to the HTTP status when status text is empty", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}, 502, ""));

    await expect(getDashboardSummary()).rejects.toThrow("Request failed (502)");
  });

  it.each(["invalid JSON", "empty body"])(
    "handles an %s error response using the HTTP status text",
    async (responseKind) => {
      const errorResponse =
        responseKind === "invalid JSON"
          ? new Response("not valid JSON", {
              status: 502,
              statusText: "Bad Gateway",
            })
          : new Response(null, {
              status: 502,
              statusText: "Bad Gateway",
            });
      fetchMock.mockResolvedValueOnce(errorResponse);

      await expect(getDashboardSummary()).rejects.toThrow(
        "Request failed (502): Bad Gateway",
      );
    },
  );

  it("propagates network failures", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Network unavailable"));

    await expect(getDashboardSummary()).rejects.toThrow("Network unavailable");
  });
});
