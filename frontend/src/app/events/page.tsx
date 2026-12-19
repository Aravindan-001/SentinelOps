"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Filter, RotateCcw } from "lucide-react";
import { EmptyState, ErrorState, Panel, SeverityBadge } from "@/components/ui";
import { getEvents } from "@/lib/api";
import { formatTimestamp } from "@/lib/format";
import type { Event, EventQuery } from "@/lib/types";

const PAGE_SIZE = 25;

type EventFilters = Pick<
  EventQuery,
  "severity" | "source" | "event_type" | "event_outcome"
>;

const emptyFilters: EventFilters = {
  severity: "",
  source: "",
  event_type: "",
  event_outcome: undefined,
};

export default function EventsPage() {
  const [events, setEvents] = useState<Event[]>([]);
  const [draftFilters, setDraftFilters] = useState<EventFilters>(emptyFilters);
  const [query, setQuery] = useState({
    skip: 0,
    filters: emptyFilters,
    revision: 0,
  });
  const [loading, setLoading] = useState(true);
  const [hasMore, setHasMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    void getEvents({
      skip: query.skip,
      limit: PAGE_SIZE,
      ...query.filters,
    })
      .then((result) => {
        if (!active) return;
        setEvents((current) =>
          query.skip === 0 ? result : [...current, ...result],
        );
        setHasMore(result.length === PAGE_SIZE);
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
  }, [query]);

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    const filters = {
      severity: draftFilters.severity?.trim() || undefined,
      source: draftFilters.source?.trim() || undefined,
      event_type: draftFilters.event_type?.trim() || undefined,
      event_outcome: draftFilters.event_outcome,
    };
    setEvents([]);
    setHasMore(false);
    setQuery((current) => ({
      skip: 0,
      filters,
      revision: current.revision + 1,
    }));
  }

  function resetFilters() {
    setLoading(true);
    setError(null);
    setDraftFilters(emptyFilters);
    setEvents([]);
    setHasMore(false);
    setQuery((current) => ({
      skip: 0,
      filters: emptyFilters,
      revision: current.revision + 1,
    }));
  }

  function retry() {
    setLoading(true);
    setError(null);
    setQuery((current) => ({ ...current, revision: current.revision + 1 }));
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-[#c8f135]">
          Event stream
        </p>
        <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-[28px]">
          Security events
        </h1>
        <p className="mt-2 text-sm leading-6 text-slate-400">
          Browse events received by the ingestion API and narrow results by event attributes.
        </p>
      </div>

      <Panel className="p-4 sm:p-5">
        <form
          onSubmit={applyFilters}
          className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[1fr_1.2fr_1.2fr_1fr_auto_auto]"
        >
          <label className="block">
            <span className="mb-1.5 block text-[11px] font-medium text-slate-400">
              Severity
            </span>
            <select
              value={draftFilters.severity ?? ""}
              onChange={(event) =>
                setDraftFilters((current) => ({
                  ...current,
                  severity: event.target.value,
                }))
              }
              className="w-full rounded-lg border border-[#2a3850] bg-[#0c1422] px-3 py-2.5 text-xs text-slate-200 outline-none transition focus:border-[#8da52d]"
            >
              <option value="">All severities</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </label>
          <label className="block">
            <span className="mb-1.5 block text-[11px] font-medium text-slate-400">
              Source
            </span>
            <input
              value={draftFilters.source ?? ""}
              onChange={(event) =>
                setDraftFilters((current) => ({
                  ...current,
                  source: event.target.value,
                }))
              }
              placeholder="Filter by source"
              className="w-full rounded-lg border border-[#2a3850] bg-[#0c1422] px-3 py-2.5 text-xs text-slate-200 outline-none placeholder:text-slate-600 transition focus:border-[#8da52d]"
            />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-[11px] font-medium text-slate-400">
              Event type
            </span>
            <input
              value={draftFilters.event_type ?? ""}
              onChange={(event) =>
                setDraftFilters((current) => ({
                  ...current,
                  event_type: event.target.value,
                }))
              }
              placeholder="Filter by event type"
              className="w-full rounded-lg border border-[#2a3850] bg-[#0c1422] px-3 py-2.5 text-xs text-slate-200 outline-none placeholder:text-slate-600 transition focus:border-[#8da52d]"
            />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-[11px] font-medium text-slate-400">
              Outcome
            </span>
            <select
              value={draftFilters.event_outcome ?? ""}
              onChange={(event) =>
                setDraftFilters((current) => ({
                  ...current,
                  event_outcome:
                    event.target.value === ""
                      ? undefined
                      : (event.target.value as "success" | "failure"),
                }))
              }
              className="w-full rounded-lg border border-[#2a3850] bg-[#0c1422] px-3 py-2.5 text-xs text-slate-200 outline-none transition focus:border-[#8da52d]"
            >
              <option value="">All outcomes</option>
              <option value="success">Success</option>
              <option value="failure">Failure</option>
            </select>
          </label>
          <button
            type="submit"
            disabled={loading}
            className="mt-auto inline-flex items-center justify-center gap-2 rounded-lg bg-[#c8f135] px-4 py-2.5 text-xs font-semibold text-[#111827] transition hover:bg-[#d8f970] disabled:cursor-wait disabled:opacity-60"
          >
            <Filter size={14} />
            Apply
          </button>
          <button
            type="button"
            onClick={resetFilters}
            disabled={loading}
            className="mt-auto inline-flex items-center justify-center gap-2 rounded-lg border border-[#2a3850] px-3 py-2.5 text-xs font-medium text-slate-300 transition hover:bg-white/[0.04] disabled:cursor-wait disabled:opacity-60"
          >
            <RotateCcw size={13} />
            Reset
          </button>
        </form>
      </Panel>

      {error && events.length === 0 ? (
        <ErrorState message={error} onRetry={retry} />
      ) : (
        <Panel className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-[#202c40] px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Event records</h2>
              <p className="mt-1 text-xs text-slate-500">
                {events.length.toLocaleString()} shown · newest first
              </p>
            </div>
            {loading && (
              <span className="text-[11px] text-slate-500" role="status">
                Loading…
              </span>
            )}
          </div>
          {error && (
            <div className="border-b border-rose-400/20 bg-rose-400/[0.05] px-5 py-3 text-xs text-rose-200">
              {error}
              <button
                type="button"
                onClick={retry}
                className="ml-3 font-semibold underline underline-offset-2"
              >
                Retry
              </button>
            </div>
          )}
          {events.length === 0 && !loading ? (
            <EmptyState
              title="No matching events"
              detail="Try changing or clearing the filters, or submit events through the API."
            />
          ) : (
            <>
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full min-w-[780px] text-left">
                  <thead>
                    <tr className="border-b border-[#202c40] text-[10px] uppercase tracking-[0.14em] text-slate-500">
                      <th className="px-5 py-3 font-medium">Event</th>
                      <th className="px-4 py-3 font-medium">Source</th>
                      <th className="px-4 py-3 font-medium">Severity</th>
                      <th className="px-4 py-3 font-medium">Outcome</th>
                      <th className="px-5 py-3 text-right font-medium">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#202c40]">
                    {events.map((event) => (
                      <tr key={event.id} className="align-top text-xs">
                        <td className="max-w-[360px] px-5 py-4">
                          <p className="font-medium text-slate-200">
                            {event.event_type}
                          </p>
                          <p className="mt-1 line-clamp-2 text-[11px] leading-5 text-slate-500">
                            {event.message}
                          </p>
                        </td>
                        <td className="px-4 py-4 text-slate-300">{event.source}</td>
                        <td className="px-4 py-4">
                          <SeverityBadge severity={event.severity} />
                        </td>
                        <td className="px-4 py-4">
                          <span className="text-slate-400">
                            {event.event_outcome
                              ? event.event_outcome === "failure"
                                ? "Failure"
                                : "Success"
                              : "—"}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-5 py-4 text-right text-[11px] text-slate-500">
                          {formatTimestamp(event.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="divide-y divide-[#202c40] md:hidden">
                {events.map((event) => (
                  <article key={event.id} className="space-y-3 px-4 py-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h3 className="truncate text-xs font-semibold text-slate-200">
                          {event.event_type}
                        </h3>
                        <p className="mt-1 truncate text-[11px] text-slate-500">
                          {event.source}
                        </p>
                      </div>
                      <SeverityBadge severity={event.severity} />
                    </div>
                    <p className="text-xs leading-5 text-slate-400">{event.message}</p>
                    <div className="flex flex-wrap justify-between gap-2 text-[10px] text-slate-500">
                      <span>
                        Outcome:{" "}
                        {event.event_outcome
                          ? event.event_outcome === "failure"
                            ? "Failure"
                            : "Success"
                          : "—"}
                      </span>
                      <time>{formatTimestamp(event.created_at)}</time>
                    </div>
                  </article>
                ))}
              </div>
            </>
          )}
          {hasMore && (
            <div className="border-t border-[#202c40] px-5 py-4 text-center">
              <button
                type="button"
                disabled={loading}
                onClick={() =>
                  {
                    setLoading(true);
                    setError(null);
                    setQuery((current) => ({
                      ...current,
                      skip: current.skip + PAGE_SIZE,
                    }));
                  }
                }
                className="rounded-lg border border-[#2a3850] px-4 py-2 text-xs font-medium text-slate-200 transition hover:border-[#566783] hover:bg-white/[0.04] disabled:opacity-50"
              >
                Load more
              </button>
            </div>
          )}
        </Panel>
      )}
    </div>
  );
}
