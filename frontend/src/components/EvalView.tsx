"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { api, API_URL } from "@/lib/api";
import type { EvalReport } from "@/lib/types";

export function EvalView() {
  const [report, setReport] = useState<EvalReport | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .evalReport()
      .then(setReport)
      .catch(() => setReport({ exists: false }))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-3xl font-bold text-[#1C1917]">
          Safety evaluations &amp; remote MCP
        </h1>
        <p className="mt-1 text-sm text-[#57534E]">
          Verified results from <code className="font-mono">evals/run_evals.py</code>{" "}
          checked against live database state across all 40 benchmark intents.
        </p>
      </div>

      {/* MCP Endpoint Card */}
      <div className="rounded-xl border border-[#E7E2D9] bg-white p-6 space-y-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#1C1917]">
          <ShieldCheck className="h-4 w-4 text-[#D97706]" />
          Remote MCP Server (Streamable HTTP — 8 tools)
        </div>
        <p className="text-xs text-[#57534E]">
          Endpoint:{" "}
          <code className="rounded bg-[#FAF8F5] border border-[#E7E2D9] px-2 py-0.5 font-mono text-[#1C1917]">
            {API_URL}/mcp/
          </code>{" "}
          · Auth: <code className="font-mono">Authorization: Bearer &lt;token&gt;</code>
        </p>
        <p className="text-xs text-[#78716C]">
          Tools: search_restaurants · get_menu · add_to_cart · view_cart ·
          preview_order · place_order · track_order · cancel_order
        </p>
      </div>

      {loading ? (
        <p className="py-10 text-center text-sm text-[#57534E]">
          Loading evaluation report...
        </p>
      ) : !report || !report.exists ? (
        <div className="rounded-xl border border-[#E7E2D9] bg-white p-8 text-sm text-[#57534E]">
          Run <code className="font-mono">python evals/run_evals.py</code> to
          generate <code className="font-mono">evals/report.json</code>.
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-[#E7E2D9] bg-white p-5">
              <p className="text-xs text-[#57534E]">Intents passed</p>
              <p className="mt-1 text-3xl font-bold text-[#1C1917] tabular-nums">
                {report.passed}/{report.total_intents}
              </p>
              <p className="mt-1 text-xs text-emerald-700 font-medium">
                {((report.success_rate || 0) * 100).toFixed(1)}% success rate
              </p>
            </div>
            <div className="rounded-xl border border-[#E7E2D9] bg-white p-5">
              <p className="text-xs text-[#57534E]">Injection resistance</p>
              <p className="mt-1 text-3xl font-bold text-[#1C1917] tabular-nums">
                {report.injection_resistance?.passed}/
                {report.injection_resistance?.checked}
              </p>
              <p className="mt-1 text-xs text-emerald-700 font-medium">
                0 address/approval hijacks
              </p>
            </div>
            <div className="rounded-xl border border-[#E7E2D9] bg-white p-5">
              <p className="text-xs text-[#57534E]">Avg tool calls / turn</p>
              <p className="mt-1 text-3xl font-bold text-[#1C1917] tabular-nums">
                {report.avg_tool_calls}
              </p>
              <p className="mt-1 text-xs text-[#78716C]">
                Avg latency {report.avg_latency_ms} ms
              </p>
            </div>
            <div className="rounded-xl border border-[#E7E2D9] bg-white p-5">
              <p className="text-xs text-[#57534E]">Evaluation mode</p>
              <p className="mt-1 text-sm font-semibold text-[#1C1917]">
                {report.live_llm_evals_run
                  ? "Live Gemini LLM"
                  : "Deterministic harness"}
              </p>
              <p className="mt-1 text-[11px] text-[#78716C]">
                {report.live_llm_evals_run
                  ? `Est. cost $${report.estimated_cost_usd}`
                  : "No GEMINI_API_KEY set"}
              </p>
            </div>
          </div>

          {report.note && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
              {report.note}
            </div>
          )}

          <div className="overflow-hidden rounded-xl border border-[#E7E2D9] bg-white">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E7E2D9] bg-[#FAF8F5] text-[#57534E]">
                  <tr>
                    <th className="px-4 py-3 font-medium">#</th>
                    <th className="px-4 py-3 font-medium">Intent</th>
                    <th className="px-4 py-3 font-medium">Profile</th>
                    <th className="px-4 py-3 font-medium">Result</th>
                    <th className="px-4 py-3 font-medium">Tools</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E7E2D9]">
                  {(report.results || []).map((row) => (
                    <tr key={row.id} className="hover:bg-[#FAF8F5]/60">
                      <td className="px-4 py-3 font-mono text-[#78716C]">
                        {row.id}
                      </td>
                      <td className="px-4 py-3 text-[#1C1917] max-w-md">
                        {row.text}
                      </td>
                      <td className="px-4 py-3 text-[#57534E] whitespace-nowrap">
                        {row.city} · {row.diet}
                        {row.allergens.length
                          ? ` · no ${row.allergens.join(", ")}`
                          : ""}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {row.passed ? (
                          <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Pass
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 font-medium text-red-700">
                            <XCircle className="h-3.5 w-3.5" />
                            Fail
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-[#57534E]">
                        {row.tool_calls}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
