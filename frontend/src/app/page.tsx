"use client";

import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useEffect, useState } from "react";
import { EmptyState, ErrorState, LoadingState, Panel, SectionHeading, SeverityBadge, StatusBadge } from "@/components/ui";
import { getDashboardSummary, getEvents, getIncidents } from "@/lib/api";
import { formatDay, formatTimestamp } from "@/lib/format";
import type { DashboardSummary, Event, Incident } from "@/lib/types";

interface DashboardData {
  summary: DashboardSummary;
  events: Event[];
  incidents: Incident[];
}

const severityOrder = ["critical", "high", "medium", "low"];
const statusOrder = ["open", "acknowledged", "in_progress", "resolved", "closed"];
const severityColors: Record<string, string> = {
  critical: "#fb7185",
  high: "#fb923c",
  medium: "#facc15",
  low: "#60a5fa",
};

function metricIconStyle(color: string) {
  return { color, backgroundColor: `${color}14` };
}

export default function DashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshRevision, setRefreshRevision] = useState(0);

  useEffect(() => {
    let active = true;
    void Promise.all([
      getDashboardSummary(),
      getEvents({ limit: 6 }),
      getIncidents(6),
    ])
      .then(([summary, events, incidents]) => {
        if (!active) return;
        setData({ summary, events, incidents });
        setError(null);
      })
      .catch((loadError: unknown) => {
        if (!active) return;
        setError(
          loadError instanceof Error ? loadError.message : "Unexpected API error.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [refreshRevision]);

  function refreshData() {
    setLoading(true);
    setError(null);
    setRefreshRevision((current) => current + 1);
  }

  if (loading && !data) {
    return <LoadingState label="Loading dashboard" />;
  }
  if (error && !data) {
    return <ErrorState message={error} onRetry={() => void refreshData()} />;
  }
  if (!data) return null;

  const { summary } = data;
  const severityData = severityOrder.map((name) => ({
    name,
    count: summary.incidents_by_severity[name] ?? 0,
    fill: severityColors[name],
  }));
  const statusData = statusOrder
    .map((name) => ({
      name,
      count: summary.incidents_by_status[name] ?? 0,
    }))
    .filter((entry) => entry.count > 0);
  const totalStatusCount = statusData.reduce((total, entry) => total + entry.count, 0);

  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="mb-2 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-[#c8f135]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#c8f135]" />
            Security overview
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-[28px]">
            Detection dashboard
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">
            Event activity and incident posture from your SentinelOps backend.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refreshData()}
          disabled={loading}
          className="inline-flex w-fit items-center gap-2 rounded-xl border border-[#2a3850] bg-[#111a2b] px-3.5 py-2.5 text-xs font-medium text-slate-200 transition hover:border-[#42516b] hover:bg-[#172235] disabled:cursor-wait disabled:opacity-60"
        >
          <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {error && (
        <ErrorState message={error} onRetry={() => void refreshData()} />
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {
            label: "Total events",
            value: summary.total_events,
            icon: Activity,
            color: "#c8f135",
            note: "Events ingested",
          },
          {
            label: "Total incidents",
            value: summary.total_incidents,
            icon: ShieldAlert,
            color: "#a5b4fc",
            note: "All recorded incidents",
          },
          {
            label: "Active incidents",
            value: summary.active_incidents,
            icon: AlertTriangle,
            color: "#fb923c",
            note: "Open, acknowledged, or in progress",
          },
          {
            label: "High / critical",
            value:
              (summary.incidents_by_severity.high ?? 0) +
              (summary.incidents_by_severity.critical ?? 0),
            icon: AlertTriangle,
            color: "#fb7185",
            note: "Current higher-severity incidents",
          },
        ].map(({ label, value, icon: Icon, color, note }) => (
          <Panel key={label} className="p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-medium text-slate-400">{label}</p>
                <p className="mt-3 text-3xl font-semibold tracking-tight text-white">
                  {value.toLocaleString()}
                </p>
              </div>
              <span
                className="flex h-10 w-10 items-center justify-center rounded-xl"
                style={metricIconStyle(color)}
              >
                <Icon size={19} />
              </span>
            </div>
            <p className="mt-4 text-[11px] text-slate-500">{note}</p>
          </Panel>
        ))}
      </div>

      <div className="grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <Panel className="p-5 sm:p-6">
          <SectionHeading
            title="Event activity"
            detail="Events by day over the last seven days"
          />
          {summary.recent_event_activity.length === 0 ||
          summary.recent_event_activity.every((point) => point.count === 0) ? (
            <EmptyState
              title="No event activity"
              detail="No events were recorded in this reporting window."
            />
          ) : (
            <div className="h-[260px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={summary.recent_event_activity}
                  margin={{ top: 10, right: 6, left: -18, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="activityFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#c8f135" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#c8f135" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#253047" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={formatDay}
                    tick={{ fill: "#8290a6", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    dy={8}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fill: "#8290a6", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    labelFormatter={(value) => formatDay(String(value))}
                    contentStyle={{
                      background: "#111a2b",
                      border: "1px solid #2b3850",
                      borderRadius: 12,
                      color: "#e7ebf3",
                      fontSize: 12,
                    }}
                    itemStyle={{ color: "#c8f135" }}
                  />
                  <Area
                    type="monotone"
                    dataKey="count"
                    name="Events"
                    stroke="#c8f135"
                    strokeWidth={2}
                    fill="url(#activityFill)"
                    activeDot={{ r: 4, fill: "#c8f135", stroke: "#0a0f1e" }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>

        <Panel className="p-5 sm:p-6">
          <SectionHeading
            title="Incidents by severity"
            detail="Current incident distribution"
          />
          {summary.total_incidents === 0 ? (
            <EmptyState
              title="No incidents recorded"
              detail="Severity distribution will appear here when incidents exist."
            />
          ) : (
            <div className="h-[260px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={severityData}
                  layout="vertical"
                  margin={{ top: 4, right: 20, left: 8, bottom: 0 }}
                >
                  <CartesianGrid stroke="#253047" horizontal={false} />
                  <XAxis
                    type="number"
                    allowDecimals={false}
                    tick={{ fill: "#8290a6", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={68}
                    tick={{ fill: "#a9b3c3", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(value) =>
                      String(value).charAt(0).toUpperCase() + String(value).slice(1)
                    }
                  />
                  <Tooltip
                    cursor={{ fill: "rgba(255,255,255,0.03)" }}
                    contentStyle={{
                      background: "#111a2b",
                      border: "1px solid #2b3850",
                      borderRadius: 12,
                      color: "#e7ebf3",
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" name="Incidents" radius={[0, 5, 5, 0]}>
                    {severityData.map((entry) => (
                      <Cell key={entry.name} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel className="p-5 sm:p-6">
          <SectionHeading title="Incidents by status" detail="Counts reported by the API" />
          {statusData.length === 0 ? (
            <EmptyState
              title="No incidents by status"
              detail="Status counts will appear here when incidents exist."
            />
          ) : (
            <div className="space-y-4 py-1">
              {statusData.map(({ name, count }) => (
                <div key={name}>
                  <div className="mb-2 flex items-center justify-between text-xs">
                    <span className="capitalize text-slate-300">
                      {name.replaceAll("_", " ")}
                    </span>
                    <span className="tabular-nums text-slate-400">{count}</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-[#202b3e]">
                    <div
                      className="h-full rounded-full bg-[#8da52d]"
                      style={{
                        width: `${Math.min((count / totalStatusCount) * 100, 100)}%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel className="p-5 sm:p-6">
          <SectionHeading
            title="Recent security events"
            detail="Newest events received by the API"
            action={
              <Link
                href="/events"
                className="inline-flex items-center gap-1 text-xs font-medium text-[#c8f135] hover:text-[#d9f778]"
              >
                View all <ArrowUpRight size={14} />
              </Link>
            }
          />
          {data.events.length === 0 ? (
            <EmptyState
              title="No events yet"
              detail="Events submitted to SentinelOps will appear here."
            />
          ) : (
            <div className="divide-y divide-[#202c40]">
              {data.events.map((event) => (
                <div
                  key={event.id}
                  className="flex items-start justify-between gap-3 py-3 first:pt-1 last:pb-0"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-slate-200">
                      {event.event_type}
                    </p>
                    <p className="mt-1 truncate text-[11px] text-slate-500">
                      {event.source} · {event.message}
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1.5">
                    <SeverityBadge severity={event.severity} />
                    <time className="text-[10px] text-slate-600">
                      {formatTimestamp(event.created_at)}
                    </time>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <Panel className="p-5 sm:p-6">
        <SectionHeading
          title="Recent incidents"
          detail="Most recently created detections"
          action={
            <Link
              href="/incidents"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#c8f135] hover:text-[#d9f778]"
            >
              View all <ArrowUpRight size={14} />
            </Link>
          }
        />
        {data.incidents.length === 0 ? (
          <EmptyState
            title="No incidents yet"
            detail="When detection rules create incidents, they will appear here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left">
              <thead>
                <tr className="border-b border-[#263249] text-[10px] uppercase tracking-[0.14em] text-slate-500">
                  <th className="pb-3 pr-4 font-medium">Incident</th>
                  <th className="pb-3 pr-4 font-medium">Source</th>
                  <th className="pb-3 pr-4 font-medium">Severity</th>
                  <th className="pb-3 pr-4 font-medium">Status</th>
                  <th className="pb-3 text-right font-medium">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#202c40]">
                {data.incidents.map((incident) => (
                  <tr key={incident.id} className="text-xs">
                    <td className="max-w-[280px] py-3 pr-4">
                      <p className="truncate font-medium text-slate-200">{incident.title}</p>
                      <p className="mt-1 truncate text-[11px] text-slate-500">
                        {incident.rule_name}
                      </p>
                    </td>
                    <td className="py-3 pr-4 text-slate-400">{incident.source}</td>
                    <td className="py-3 pr-4">
                      <SeverityBadge severity={incident.severity} />
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={incident.status} />
                    </td>
                    <td className="py-3 text-right text-[11px] text-slate-500">
                      {formatTimestamp(incident.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
