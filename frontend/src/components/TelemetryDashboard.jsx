import React, { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  CartesianGrid,
  LineChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

function formatPercent(metric) {
  if (!metric || metric.rate_percent === null || metric.rate_percent === undefined) {
    return '—';
  }
  return `${metric.rate_percent}%`;
}

export function TelemetryDashboard({ courseId = 1 }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadDashboard = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/telemetry/creator-dashboard/${courseId}`);
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(body?.detail || `Failed to load dashboard (${res.status})`);
      }
      setData(body);
    } catch (err) {
      setError(err.message || 'Unable to load creator evidence dashboard.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, [courseId]);

  if (loading) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 text-sm text-slate-300">
        Loading persisted SQLite evidence metrics...
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-rose-950/40 border border-rose-500/40 rounded-2xl p-6 space-y-3">
        <p className="text-sm text-rose-300">⚠️ {error}</p>
        <button
          type="button"
          onClick={loadDashboard}
          className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700"
        >
          Retry
        </button>
      </div>
    );
  }

  if (!data) return null;

  const {
    course_title: courseTitle,
    total_learners: totalLearners,
    total_attempts: totalAttempts,
    sample_size_status: sampleStatus,
    reassessment_participation: reassessmentMetric,
    demonstrated_understanding_rate: demonstratedMetric,
    state_breakdown: states,
    misconception_patterns: misconceptions,
    progress_over_time: trend,
    scenario_metrics: scenarioMetrics,
  } = data;

  const stateChartData = [
    { name: 'Developing', count: states.developing_records },
    { name: 'Reassess Req.', count: states.reassessment_required_records },
    { name: 'Demonstrated', count: states.demonstrated_records },
  ];

  return (
    <div className="space-y-6">
      {/* Header + Refresh */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold text-white">{courseTitle}</h3>
          <p className="text-xs text-slate-400">
            All metrics computed live from persisted SQLite records (Course #{data.course_id}).
          </p>
        </div>
        <button
          type="button"
          onClick={loadDashboard}
          className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
        >
          Refresh Evidence
        </button>
      </div>

      {/* Empty or Small Sample Notice */}
      {(sampleStatus.is_empty || sampleStatus.small_sample) && sampleStatus.note && (
        <div
          className={`rounded-xl p-4 border text-xs ${
            sampleStatus.is_empty
              ? 'bg-slate-900 border-slate-700 text-slate-300'
              : 'bg-amber-950/30 border-amber-500/40 text-amber-200'
          }`}
        >
          <strong>{sampleStatus.is_empty ? 'Empty Dataset:' : 'Small Sample Notice:'}</strong>{' '}
          {sampleStatus.note}
        </div>
      )}

      {/* Top Evidence KPI Tiles */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-1">
          <span className="text-xs text-slate-400 font-semibold">Total Learners</span>
          <div className="text-3xl font-extrabold text-white">{totalLearners}</div>
          <p className="text-[11px] text-slate-500">
            Distinct active learners in course ({totalAttempts} initial attempt{totalAttempts === 1 ? '' : 's'})
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-1">
          <span className="text-xs text-slate-400 font-semibold">Reassessment Participation</span>
          <div className="text-3xl font-extrabold text-indigo-400">
            {formatPercent(reassessmentMetric)}
          </div>
          <p className="text-[11px] text-slate-400">
            n = {reassessmentMetric.numerator}/{reassessmentMetric.denominator} learners (
            {reassessmentMetric.total_evaluated_reassessments} evaluated)
          </p>
          <p className="text-[11px] text-slate-500">{reassessmentMetric.definition}</p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-1">
          <span className="text-xs text-slate-400 font-semibold">Demonstrated Understanding</span>
          <div className="text-3xl font-extrabold text-emerald-400">
            {formatPercent(demonstratedMetric)}
          </div>
          <p className="text-[11px] text-slate-400">
            n = {demonstratedMetric.numerator}/{demonstratedMetric.denominator} assessed records
          </p>
          <p className="text-[11px] text-slate-500">{demonstratedMetric.definition}</p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-1">
          <span className="text-xs text-slate-400 font-semibold">In Progress / Needs Reassessment</span>
          <div className="text-2xl font-extrabold text-amber-400">
            {states.developing_learners} Dev / {states.reassessment_required_learners} Reassess
          </div>
          <p className="text-[11px] text-slate-400">
            Records: {states.developing_records} Developing, {states.reassessment_required_records} Reassessment required
          </p>
        </div>
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
          <h4 className="text-sm font-bold text-slate-200 mb-1">
            Mastery State Distribution (Records)
          </h4>
          <p className="text-xs text-slate-400 mb-4">
            Assessed learner-scenario records: n = {states.total_assessed_records}
          </p>
          {states.total_assessed_records === 0 ? (
            <div className="h-56 flex items-center justify-center text-xs text-slate-500 border border-dashed border-slate-800 rounded-xl">
              No assessed records yet.
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stateChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="name" stroke="#94a3b8" />
                  <YAxis stroke="#94a3b8" allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                  <Bar dataKey="count" fill="#6366f1" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl">
          <h4 className="text-sm font-bold text-slate-200 mb-1">
            Learning Progress Over Time
          </h4>
          <p className="text-xs text-slate-400 mb-4">
            Daily initial attempts and demonstrated reassessments across persisted timestamps
          </p>
          {!trend.available ? (
            <div className="h-56 flex items-center justify-center text-center px-6 text-xs text-slate-400 border border-dashed border-slate-800 rounded-xl">
              {trend.reason}
            </div>
          ) : (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trend.points}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                  <XAxis dataKey="date" stroke="#94a3b8" />
                  <YAxis stroke="#94a3b8" allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                  <Line type="monotone" dataKey="initial_attempts" name="Initial Attempts" stroke="#6366f1" strokeWidth={2} />
                  <Line type="monotone" dataKey="demonstrated_reassessments" name="Demonstrated" stroke="#10b981" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Concept-Level Misconception Patterns */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <div>
          <h4 className="text-sm font-bold text-slate-200">
            Concept-Level Misconception Patterns
          </h4>
          <p className="text-xs text-slate-400">
            Aggregated across diagnosed tutoring sessions (PII and raw learner text excluded).
          </p>
        </div>
        {misconceptions.length === 0 ? (
          <p className="text-xs text-slate-500">No misconception diagnoses recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-4">Concept / Diagnosis</th>
                  <th className="py-2 pr-4">Occurrences</th>
                  <th className="py-2 pr-4">Share</th>
                  <th className="py-2 pr-4">Unique Learners</th>
                  <th className="py-2">Verified Corrections</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {misconceptions.map((m) => (
                  <tr key={m.concept}>
                    <td className="py-2.5 pr-4 font-medium">{m.concept}</td>
                    <td className="py-2.5 pr-4">
                      {m.occurrences} / {m.sample_size}
                    </td>
                    <td className="py-2.5 pr-4">{m.share_percent !== null ? `${m.share_percent}%` : '—'}</td>
                    <td className="py-2.5 pr-4">{m.unique_learners}</td>
                    <td className="py-2.5">
                      {m.corrected_count} / {m.evaluated_reassessments}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Per-Scenario Evidence Table */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-xl space-y-4">
        <h4 className="text-sm font-bold text-slate-200">Scenario Evidence Breakdown</h4>
        {scenarioMetrics.length === 0 ? (
          <p className="text-xs text-slate-500">No scenarios found for this course.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-4">Scenario</th>
                  <th className="py-2 pr-4">Initial Attempts</th>
                  <th className="py-2 pr-4">Optimal Initial</th>
                  <th className="py-2 pr-4">Avg Time</th>
                  <th className="py-2 pr-4">Evaluated Reassessments</th>
                  <th className="py-2">Demonstrated Records</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {scenarioMetrics.map((s) => (
                  <tr key={s.scenario_id}>
                    <td className="py-2.5 pr-4 font-medium">#{s.scenario_id}: {s.title}</td>
                    <td className="py-2.5 pr-4">{s.initial_attempts}</td>
                    <td className="py-2.5 pr-4">{s.optimal_initial_count}</td>
                    <td className="py-2.5 pr-4">
                      {s.avg_time_seconds !== null ? `${s.avg_time_seconds}s` : '—'}
                    </td>
                    <td className="py-2.5 pr-4">{s.reassessments_evaluated}</td>
                    <td className="py-2.5 text-emerald-400 font-semibold">{s.demonstrated_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
