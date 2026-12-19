"use client";

import { useEffect, useState } from "react";
import { ChevronRight, RefreshCw } from "lucide-react";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  Panel,
  SectionHeading,
  SeverityBadge,
  StatusBadge,
} from "@/components/ui";
import {
  getIncident,
  getIncidentEvents,
  getIncidents,
  updateIncidentStatus,
} from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import type { Event, Incident, IncidentStatus } from "@/lib/types";

const statusOptions: IncidentStatus[] = [
  "open",
  "acknowledged",
  "in_progress",
  "resolved",
  "closed",
];

export default function IncidentsPage() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedIncident, setSelectedIncident] = useState<Incident | null>(null);
  const [relatedEvents, setRelatedEvents] = useState<Event[]>([]);
  const [draftStatus, setDraftStatus] = useState<IncidentStatus>("open");
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [updating, setUpdating] = useState(false);
  const [updateError, setUpdateError] = useState<string | null>(null);
  const [listRevision, setListRevision] = useState(0);
  const [detailRevision, setDetailRevision] = useState(0);

  useEffect(() => {
    let active = true;
    void getIncidents(100)
      .then((result) => {
        if (!active) return;
        setIncidents(result);
        setListError(null);
        if (result.length > 0) {
          setSelectedId((current) => current ?? result[0].id);
        }
      })
      .catch((loadError: unknown) => {
        if (!active) return;
        setListError(
          loadError instanceof Error ? loadError.message : "Unexpected API error.",
        );
      })
      .finally(() => {
        if (active) setListLoading(false);
      });

    return () => {
      active = false;
    };
  }, [listRevision]);

  useEffect(() => {
    if (selectedId === null) {
      return;
    }

    let active = true;

    void Promise.all([getIncident(selectedId), getIncidentEvents(selectedId)])
      .then(([incident, events]) => {
        if (!active) return;
        setSelectedIncident(incident);
        setRelatedEvents(events);
        setDraftStatus(incident.status);
      })
      .catch((loadError: unknown) => {
        if (!active) return;
        setDetailError(
          loadError instanceof Error ? loadError.message : "Unexpected API error.",
        );
      })
      .finally(() => {
        if (active) setDetailLoading(false);
      });

    return () => {
      active = false;
    };
  }, [selectedId, detailRevision]);

  async function saveStatus() {
    if (selectedId === null) return;
    setUpdating(true);
    setUpdateError(null);
    try {
      const updated = await updateIncidentStatus(selectedId, draftStatus);
      setSelectedIncident(updated);
      setDraftStatus(updated.status);
      setIncidents((current) =>
        current.map((incident) =>
          incident.id === updated.id ? updated : incident,
        ),
      );
      setListLoading(true);
      setDetailLoading(true);
      setDetailError(null);
      setListRevision((current) => current + 1);
      setDetailRevision((current) => current + 1);
    } catch (saveError) {
      setUpdateError(
        saveError instanceof Error ? saveError.message : "Unable to update incident.",
      );
    } finally {
      setUpdating(false);
    }
  }

  function retryList() {
    setListLoading(true);
    setListError(null);
    setListRevision((current) => current + 1);
  }

  function retryDetails() {
    setDetailLoading(true);
    setDetailError(null);
    setDetailRevision((current) => current + 1);
  }

  function selectIncident(incidentId: number) {
    if (incidentId === selectedId) return;
    setSelectedId(incidentId);
    setDetailLoading(true);
    setDetailError(null);
    setUpdateError(null);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-[#c8f135]">
            Detection results
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-[28px]">
            Incidents
          </h1>
          <p className="mt-2 text-sm leading-6 text-slate-400">
            Review detections, inspect correlated events, and update incident status.
          </p>
        </div>
        <button
          type="button"
          onClick={retryList}
          disabled={listLoading}
          className="inline-flex w-fit items-center gap-2 rounded-xl border border-[#2a3850] bg-[#111a2b] px-3.5 py-2.5 text-xs font-medium text-slate-200 transition hover:border-[#42516b] hover:bg-[#172235] disabled:opacity-60"
        >
          <RefreshCw size={14} className={listLoading ? "animate-spin" : ""} />
          Refresh
        </button>
      </div>

      {listError && incidents.length === 0 ? (
        <ErrorState message={listError} onRetry={retryList} />
      ) : (
        <>
          {listError && (
            <p role="alert" className="text-xs text-rose-300">
              {listError}
            </p>
          )}
          <div className="grid gap-5 xl:grid-cols-[minmax(300px,0.8fr)_minmax(0,1.5fr)]">
            <Panel className="overflow-hidden">
              <div className="border-b border-[#202c40] px-5 py-4">
                <SectionHeading
                  title="Incident queue"
                  detail={`${incidents.length} shown · newest first`}
                />
              </div>
              {listLoading && incidents.length === 0 ? (
                <div className="space-y-3 p-4">
                  {Array.from({ length: 4 }, (_, index) => (
                    <div
                      key={index}
                      className="h-20 animate-pulse rounded-xl bg-[#151f30]"
                    />
                  ))}
                </div>
              ) : incidents.length === 0 ? (
                <EmptyState
                  title="No incidents found"
                  detail="Detection incidents created by the backend will appear here."
                />
              ) : (
                <div className="max-h-[720px] divide-y divide-[#202c40] overflow-y-auto">
                  {incidents.map((incident) => {
                    const active = selectedId === incident.id;
                    return (
                      <button
                        key={incident.id}
                        type="button"
                        onClick={() => selectIncident(incident.id)}
                        aria-current={active ? "true" : undefined}
                        className={`w-full px-4 py-4 text-left transition ${
                          active
                            ? "bg-[#c8f135]/[0.06]"
                            : "hover:bg-white/[0.025]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="line-clamp-2 text-xs font-semibold leading-5 text-slate-200">
                              {incident.title}
                            </p>
                            <p className="mt-1 truncate text-[11px] text-slate-500">
                              {incident.source} · {incident.rule_name}
                            </p>
                          </div>
                          <ChevronRight
                            size={15}
                            className={`mt-1 shrink-0 ${
                              active ? "text-[#c8f135]" : "text-slate-600"
                            }`}
                          />
                        </div>
                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <SeverityBadge severity={incident.severity} />
                          <StatusBadge status={incident.status} />
                          <time className="ml-auto text-[10px] text-slate-600">
                            {formatTimestamp(incident.created_at)}
                          </time>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </Panel>

            <Panel className="min-w-0 p-5 sm:p-6">
              {selectedId === null ? (
                <EmptyState
                  title="Select an incident"
                  detail="Choose an incident from the queue to view its details and related events."
                />
              ) : detailError ? (
                <ErrorState message={detailError} onRetry={retryDetails} />
              ) : detailLoading ||
                (selectedId !== null && selectedIncident?.id !== selectedId) ? (
                <LoadingState label="Loading incident details" />
              ) : selectedIncident ? (
                <div className="space-y-6">
                  <div className="flex flex-col justify-between gap-4 border-b border-[#202c40] pb-5 sm:flex-row sm:items-start">
                    <div className="min-w-0">
                      <p className="mb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">
                        Incident #{selectedIncident.id}
                      </p>
                      <h2 className="text-lg font-semibold leading-7 text-white">
                        {selectedIncident.title}
                      </h2>
                      <p className="mt-2 text-xs leading-5 text-slate-400">
                        {selectedIncident.description}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-2">
                      <SeverityBadge severity={selectedIncident.severity} />
                      <StatusBadge status={selectedIncident.status} />
                    </div>
                  </div>

                  <div className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
                    <div>
                      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                        Source
                      </p>
                      <p className="mt-1.5 break-all text-xs text-slate-200">
                        {selectedIncident.source}
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                        Rule
                      </p>
                      <p className="mt-1.5 text-xs text-slate-200">
                        {selectedIncident.rule_name}
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                        Created
                      </p>
                      <p className="mt-1.5 text-xs text-slate-200">
                        {formatTimestamp(selectedIncident.created_at)}
                      </p>
                    </div>
                    <div>
                      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                        Last updated
                      </p>
                      <p className="mt-1.5 text-xs text-slate-200">
                        {formatTimestamp(selectedIncident.updated_at)}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-xl border border-[#263249] bg-[#0c1422] p-4">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                      <label className="flex-1">
                        <span className="mb-1.5 block text-[11px] font-medium text-slate-400">
                          Update status
                        </span>
                        <select
                          value={draftStatus}
                          onChange={(event) =>
                            setDraftStatus(event.target.value as IncidentStatus)
                          }
                          className="w-full rounded-lg border border-[#2a3850] bg-[#101827] px-3 py-2.5 text-xs text-slate-200 outline-none focus:border-[#8da52d]"
                        >
                          {statusOptions.map((status) => (
                            <option key={status} value={status}>
                              {status.replaceAll("_", " ")}
                            </option>
                          ))}
                        </select>
                      </label>
                      <button
                        type="button"
                        onClick={() => void saveStatus()}
                        disabled={updating || draftStatus === selectedIncident.status}
                        className="rounded-lg bg-[#c8f135] px-4 py-2.5 text-xs font-semibold text-[#111827] transition hover:bg-[#d8f970] disabled:cursor-not-allowed disabled:opacity-45"
                      >
                        {updating ? "Saving…" : "Save status"}
                      </button>
                    </div>
                    {updateError && (
                      <p role="alert" className="mt-3 text-xs text-rose-300">
                        {updateError}
                      </p>
                    )}
                  </div>

                  <div>
                    <SectionHeading
                      title="Related events"
                      detail={`${relatedEvents.length} associated event${relatedEvents.length === 1 ? "" : "s"}`}
                    />
                    {relatedEvents.length === 0 ? (
                      <EmptyState
                        title="No related events"
                        detail="This incident has no associated events."
                      />
                    ) : (
                      <div className="divide-y divide-[#202c40] rounded-xl border border-[#202c40]">
                        {relatedEvents.map((event) => (
                          <article
                            key={event.id}
                            className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-start"
                          >
                            <div className="min-w-0">
                              <p className="text-xs font-semibold text-slate-200">
                                {event.event_type}
                              </p>
                              <p className="mt-1 text-[11px] text-slate-500">
                                {event.source}
                              </p>
                              <p className="mt-2 break-words text-xs leading-5 text-slate-400">
                                {event.message}
                              </p>
                            </div>
                            <div className="flex shrink-0 items-center gap-2 sm:flex-col sm:items-end">
                              <SeverityBadge severity={event.severity} />
                              <time className="text-[10px] text-slate-600">
                                {formatTimestamp(event.created_at)}
                              </time>
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <EmptyState
                  title="Incident unavailable"
                  detail="The selected incident could not be loaded."
                />
              )}
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
