import type {
  DashboardSummary,
  Event,
  EventQuery,
  Incident,
  IncidentStatus,
} from "./types";

const API_BASE = "/backend-api/v1";

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof body.detail === "string"
      ) {
        message = body.detail;
      } else if (response.statusText) {
        message = `${message}: ${response.statusText}`;
      }
    } catch {
      if (response.statusText) {
        message = `${message}: ${response.statusText}`;
      }
    }
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export function getDashboardSummary(): Promise<DashboardSummary> {
  return apiRequest<DashboardSummary>("/dashboard/summary");
}

export function getEvents(query: EventQuery = {}): Promise<Event[]> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") {
      params.set(key, String(value));
    }
  }
  const search = params.toString();
  return apiRequest<Event[]>(`/events${search ? `?${search}` : ""}`);
}

export function getIncidents(limit = 100, skip = 0): Promise<Incident[]> {
  return apiRequest<Incident[]>(`/incidents?skip=${skip}&limit=${limit}`);
}

export function getIncident(incidentId: number): Promise<Incident> {
  return apiRequest<Incident>(`/incidents/${incidentId}`);
}

export function getIncidentEvents(incidentId: number): Promise<Event[]> {
  return apiRequest<Event[]>(`/incidents/${incidentId}/events`);
}

export function updateIncidentStatus(
  incidentId: number,
  status: IncidentStatus,
): Promise<Incident> {
  return apiRequest<Incident>(`/incidents/${incidentId}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}
