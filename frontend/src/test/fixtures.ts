import type { DashboardSummary, Event, Incident } from "@/lib/types";

export const sampleEvent: Event = {
  id: 17,
  source: "auth-service",
  event_type: "failed_login",
  event_category: "authentication",
  event_action: "login",
  event_outcome: "failure",
  severity: "high",
  message: "Repeated authentication failures",
  created_at: "2026-12-19T10:00:00Z",
};

export const secondEvent: Event = {
  ...sampleEvent,
  id: 18,
  event_type: "account_lockout",
  message: "Account locked after repeated failures",
};

export const sampleIncident: Incident = {
  id: 31,
  title: "Suspicious authentication burst",
  description: "Multiple failed logins from the same source.",
  severity: "high",
  status: "open",
  source: "auth-service",
  rule_name: "failed_login_burst",
  detection_rule_id: "rule-auth-burst",
  created_at: "2026-12-19T10:05:00Z",
  updated_at: "2026-12-19T10:05:00Z",
};

export const resolvedIncident: Incident = {
  ...sampleIncident,
  status: "resolved",
  updated_at: "2026-12-19T11:00:00Z",
};

export const sampleDashboardSummary: DashboardSummary = {
  total_events: 42,
  total_incidents: 5,
  active_incidents: 2,
  incidents_by_severity: {
    critical: 1,
    high: 2,
    medium: 1,
    low: 1,
  },
  incidents_by_status: {
    open: 1,
    acknowledged: 1,
    resolved: 3,
  },
  recent_event_activity: [
    { date: "2026-12-18", count: 4 },
    { date: "2026-12-19", count: 3 },
  ],
};
