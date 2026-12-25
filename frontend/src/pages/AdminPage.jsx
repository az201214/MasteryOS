import React, { useEffect, useState } from 'react';

export function AdminPage() {
  const [overview, setOverview] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch('/api/admin/system-overview')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((data) => setOverview(data))
      .catch((err) => setError(err.message || 'Unable to load system overview.'));
  }, []);

  return (
    <div className="space-y-6">
      <div className="border-b border-slate-800 pb-4">
        <h2 className="text-xl font-bold text-white">System Status & Governance Overview</h2>
        <p className="text-xs text-slate-400">
          Live runtime status from SQLite persistence, PII redaction, and Gemini configuration
        </p>
      </div>

      {error && (
        <div className="bg-rose-950/40 border border-rose-500/40 rounded-xl p-4 text-xs text-rose-300">
          ⚠️ {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-3">
          <div className="flex items-center gap-2">
            <span className="text-xl">🛡️</span>
            <h4 className="text-sm font-bold text-white">PII Sanitization</h4>
          </div>
          <p className="text-xs text-slate-400">
            Active sanitizer: <code className="text-indigo-400">{overview?.pii_sanitizer || 'regex_model_armor_fallback'}</code>
          </p>
          <span className="inline-block text-xs bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 px-2.5 py-0.5 rounded-full font-semibold">
            Redacts emails, phones, SSNs, cards before AI & DB
          </span>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-3">
          <div className="flex items-center gap-2">
            <span className="text-xl">🧠</span>
            <h4 className="text-sm font-bold text-white">
              {overview?.llm_provider === 'openai' ? 'OpenAI Engine' : 'Google Gemini Engine'}
            </h4>
          </div>
          <p className="text-xs text-slate-400">
            Provider: <code className="text-indigo-400">{overview?.llm_provider || 'gemini'}</code> • Model:{' '}
            <code className="text-indigo-400">{overview?.llm_model || overview?.gemini_model || 'gemini-2.5-flash'}</code>
          </p>
          {overview ? (
            <span
              className={`inline-block text-xs border px-2.5 py-0.5 rounded-full font-semibold ${
                (overview.llm_configured ?? overview.gemini_configured)
                  ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
                  : 'bg-amber-500/20 text-amber-300 border-amber-500/30'
              }`}
            >
              {(overview.llm_configured ?? overview.gemini_configured)
                ? `${overview.llm_provider === 'openai' ? 'OPENAI_API_KEY' : 'GEMINI_API_KEY'} configured`
                : `${overview.llm_provider === 'openai' ? 'OPENAI_API_KEY' : 'GEMINI_API_KEY'} not configured (503 fail-closed)`}
            </span>
          ) : (
            <span className="inline-block text-xs text-slate-400">Checking configuration...</span>
          )}
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-3">
          <div className="flex items-center gap-2">
            <span className="text-xl">🗄️</span>
            <h4 className="text-sm font-bold text-white">SQLite Persistence</h4>
          </div>
          <p className="text-xs text-slate-400">
            Backend: <code className="text-indigo-400">{overview?.database_backend || 'sqlite'}</code>
          </p>
          {overview ? (
            <p className="text-xs text-slate-300">
              {overview.total_scenarios} scenarios • {overview.total_interactions_logged} interactions •{' '}
              {overview.total_tutoring_sessions} tutoring sessions • {overview.total_reassessments} reassessments
            </p>
          ) : (
            <span className="inline-block text-xs text-slate-400">Loading database counts...</span>
          )}
        </div>
      </div>
    </div>
  );
}
