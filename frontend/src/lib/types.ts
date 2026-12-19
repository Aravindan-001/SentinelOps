export type EventOutcome = "success" | "failure";

export interface Event {
  id: number;
  source: string;
  event_type: string;
  event_category: string | null;
  event_action: string | null;
  event_outcome: EventOutcome | null;
  severity: string;
  message: string;
  created_at: string;
}

export type IncidentSeverity = "low" | "medium" | "high" | "critical";
export type IncidentStatus =
  | "open"
  | "acknowledged"
  | "in_progress"
  | "resolved"
  | "closed";

export interface Incident {
  id: number;
  title: string;
  description: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  source: string;
  rule_name: string;
  detection_rule_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface EventQuery {
  skip?: number;
  limit?: number;
  severity?: string;
  source?: string;
  event_type?: string;
  event_outcome?: EventOutcome;
}

export interface EventActivityPoint {
  date: string;
  count: number;
}

export interface DashboardSummary {
  total_events: number;
  total_incidents: number;
  active_incidents: number;
  incidents_by_severity: Record<string, number>;
  incidents_by_status: Record<string, number>;
  recent_event_activity: EventActivityPoint[];
}
