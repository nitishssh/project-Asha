import { useEffect, useState } from "react";
import { AlertTriangle, RefreshCw, ShieldCheck, ShieldOff } from "lucide-react";

import { BACKEND_URL } from "../lib/backendClient";

interface TaskStatusData {
  simulation_only: boolean;
  clusters_scoped: string[];
  total_visits: number;
  visits_by_status: Record<string, number>;
  visits_by_programme: Record<string, number>;
  reporting_completeness_pct: number;
  sync_jobs: Record<string, number>;
}

interface GapItem {
  gap_type: string;
  severity: string;
  programme: string;
  worker_id: string;
  cluster_id: string;
  count: number;
  remediation_hint: string;
}

interface AuditEvent {
  id: string;
  actor_id: string;
  visit_id: string | null;
  cluster_id: string | null;
  reason: string;
  outcome: "granted" | "denied";
  created_at: string;
}

export function SupervisorView() {
  const [clusterScope, setClusterScope] = useState("cluster_rural_north");
  const [grantCasePermission, setGrantCasePermission] = useState(false);
  const [accessReason, setAccessReason] = useState("Verify unconfirmed measurement gap");
  const [visitId, setVisitId] = useState("V002");

  const [backendError, setBackendError] = useState<string | null>(null);
  const [taskStatus, setTaskStatus] = useState<TaskStatusData | null>(null);
  const [gaps, setGaps] = useState<GapItem[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [caseResult, setCaseResult] = useState<{
    status: number;
    body: unknown;
  } | null>(null);

  const baseHeaders = {
    "X-Actor-Id": "sup_demo_01",
    "X-Actor-Role": "supervisor",
    "X-Cluster-Scope": clusterScope,
  };

  const loadDashboard = async () => {
    setBackendError(null);
    try {
      const [tsRes, gapRes, audRes] = await Promise.all([
        fetch(`${BACKEND_URL}/api/v1/supervisor/task-status`, { headers: baseHeaders }),
        fetch(`${BACKEND_URL}/api/v1/supervisor/documentation-gaps`, {
          headers: baseHeaders,
        }),
        fetch(`${BACKEND_URL}/api/v1/supervisor/audit-events`, { headers: baseHeaders }),
      ]);

      if (!tsRes.ok || !gapRes.ok || !audRes.ok) {
        throw new Error("Supervisor API returned an error status.");
      }

      const tsJson = (await tsRes.json()) as TaskStatusData;
      const gapJson = (await gapRes.json()) as { gaps: GapItem[] };
      const audJson = (await audRes.json()) as { events: AuditEvent[] };

      setTaskStatus(tsJson);
      setGaps(gapJson.gaps);
      setAuditEvents(audJson.events);
    } catch {
      setBackendError(
        `FastAPI backend not reachable at ${BACKEND_URL}. Start it with: uvicorn backend.main:app --port 8080`
      );
    }
  };

  useEffect(() => {
    void loadDashboard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clusterScope]);

  const handleFetchCaseDetail = async () => {
    setBackendError(null);
    try {
      const headers: Record<string, string> = {
        ...baseHeaders,
        "X-Access-Reason": accessReason,
      };
      if (grantCasePermission) {
        headers["X-Permissions"] = "case_detail:read";
      }
      const res = await fetch(
        `${BACKEND_URL}/api/v1/supervisor/cases/${encodeURIComponent(visitId)}`,
        { headers }
      );
      const body = (await res.json()) as unknown;
      setCaseResult({ status: res.status, body });
      await loadDashboard();
    } catch {
      setBackendError(
        `FastAPI backend not reachable at ${BACKEND_URL}. Start it with: uvicorn backend.main:app --port 8080`
      );
    }
  };

  return (
    <section className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Supervisor Aggregate &amp; Audit View (Live Backend)
            </h2>
            <p className="text-xs text-slate-600">
              Zero patient PII in aggregates; individual case detail requires explicit permission + access reason.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              aria-label="Supervisor cluster scope"
              value={clusterScope}
              onChange={(e) => setClusterScope(e.target.value)}
              className="min-h-[44px] rounded-lg border border-slate-300 px-3 text-xs font-semibold"
            >
              <option value="cluster_rural_north">cluster_rural_north</option>
              <option value="cluster_urban_kochi">cluster_urban_kochi</option>
            </select>
            <button
              type="button"
              onClick={() => void loadDashboard()}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-xs font-bold text-white"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </div>
        </div>

        {backendError && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{backendError}</span>
          </div>
        )}
      </div>

      {taskStatus && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">Total Visits</div>
            <div className="text-2xl font-bold text-slate-900">{taskStatus.total_visits}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">Completeness</div>
            <div className="text-2xl font-bold text-teal-700">
              {taskStatus.reporting_completeness_pct}%
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">SSBSK / NCD</div>
            <div className="text-2xl font-bold text-slate-900">
              {taskStatus.visits_by_programme.ssbsk ?? 0} /{" "}
              {taskStatus.visits_by_programme.ncd ?? 0}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">Failed Syncs</div>
            <div className="text-2xl font-bold text-rose-700">
              {taskStatus.sync_jobs.failed ?? 0}
            </div>
          </div>
        </div>
      )}

      {/* Documentation Gaps */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-2">
        <h3 className="text-base font-bold text-slate-900">
          Documentation Gaps ({gaps.length} groups)
        </h3>
        {gaps.length === 0 ? (
          <p className="text-xs text-slate-500">No gaps loaded.</p>
        ) : (
          <div className="space-y-2">
            {gaps.map((g, i) => (
              <div
                key={`${g.gap_type}-${g.worker_id}-${i}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-2.5 text-xs"
              >
                <div>
                  <span className="font-mono font-bold text-slate-800">{g.gap_type}</span> ·{" "}
                  <span className="uppercase">{g.programme}</span> · {g.worker_id} (x{g.count})
                  <div className="text-slate-600">{g.remediation_hint}</div>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 font-bold uppercase ${
                    g.severity === "high"
                      ? "bg-rose-100 text-rose-900"
                      : g.severity === "medium"
                      ? "bg-amber-100 text-amber-900"
                      : "bg-slate-100 text-slate-800"
                  }`}
                >
                  {g.severity}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Permission-controlled Case Detail Demo */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <h3 className="text-base font-bold text-slate-900">
          Permission-Controlled Case Detail Demo
        </h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-semibold text-slate-600">Visit ID</label>
            <input
              type="text"
              value={visitId}
              onChange={(e) => setVisitId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600">
              X-Access-Reason
            </label>
            <input
              type="text"
              value={accessReason}
              onChange={(e) => setAccessReason(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div className="flex items-end">
            <label className="flex min-h-[40px] items-center gap-2 text-xs font-semibold text-slate-800">
              <input
                type="checkbox"
                checked={grantCasePermission}
                onChange={(e) => setGrantCasePermission(e.target.checked)}
                className="h-4 w-4"
              />
              Include <code>case_detail:read</code>
            </label>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void handleFetchCaseDetail()}
          className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-indigo-700 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-800"
        >
          {grantCasePermission ? (
            <ShieldCheck className="h-4 w-4" />
          ) : (
            <ShieldOff className="h-4 w-4" />
          )}
          Fetch Case Detail ({grantCasePermission ? "Authorized" : "Test 403 Denied"})
        </button>

        {caseResult && (
          <pre className="max-h-56 overflow-auto rounded-lg bg-slate-900 p-3 text-[11px] text-emerald-200">
            HTTP {caseResult.status}
            {"\n"}
            {JSON.stringify(caseResult.body, null, 2)}
          </pre>
        )}

        {/* Audit Events */}
        <div className="pt-2">
          <h4 className="text-xs font-bold uppercase text-slate-600">
            Recent Audit Events ({auditEvents.length})
          </h4>
          <div className="mt-1.5 space-y-1.5">
            {auditEvents.map((ev) => (
              <div
                key={ev.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 px-3 py-1.5 text-xs"
              >
                <span>
                  <strong>{ev.actor_id}</strong> → <code>{ev.visit_id}</code> ({ev.reason})
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 font-bold ${
                    ev.outcome === "granted"
                      ? "bg-emerald-100 text-emerald-900"
                      : "bg-rose-100 text-rose-900"
                  }`}
                >
                  {ev.outcome}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
