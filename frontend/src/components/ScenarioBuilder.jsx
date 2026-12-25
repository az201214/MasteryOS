import React, { useState } from 'react';

export function ScenarioBuilder() {
  const [context, setContext] = useState('');
  const [decisionPoint, setDecisionPoint] = useState('');
  const [branches, setBranches] = useState([
    { choice_text: '', consequence: '', is_optimal: true },
    { choice_text: '', consequence: '', is_optimal: false },
  ]);

  const addBranch = () => {
    setBranches([...branches, { choice_text: '', consequence: '', is_optimal: false }]);
  };

  const handleBranchChange = (index, field, value) => {
    const next = [...branches];
    next[index][field] = value;
    setBranches(next);
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-2xl space-y-6">
      <div className="bg-amber-950/30 border border-amber-500/40 rounded-xl p-4 text-xs text-amber-200">
        <strong>Prototype Preview Only:</strong> Scenario authoring persistence is not implemented in this MVP.
        Scenarios are currently seeded directly in SQLite (<code>backend/app/main.py</code>).
      </div>

      <div>
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <span>🛠️</span> Scenario Studio (Prototype Preview)
        </h2>
        <p className="text-xs text-slate-400">Preview layout for designing decision points and branches</p>
      </div>

      <div className="space-y-4">
        <div>
          <label className="block text-xs font-semibold text-slate-300 mb-1">Scenario Workplace Context:</label>
          <textarea
            rows="3"
            value={context}
            onChange={(e) => setContext(e.target.value)}
            placeholder="e.g. 10 minutes before launch, customer VP requests a security check override..."
            className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-sm text-slate-200 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-300 mb-1">Critical Decision Point Question:</label>
          <input
            type="text"
            value={decisionPoint}
            onChange={(e) => setDecisionPoint(e.target.value)}
            placeholder="e.g. How do you respond to the emergency escalation?"
            className="w-full bg-slate-800 border border-slate-700 rounded-xl p-3 text-sm text-slate-200 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <label className="text-xs font-semibold text-slate-300">Decision Branches & Consequence Paths:</label>
            <button
              type="button"
              onClick={addBranch}
              className="text-xs text-indigo-400 hover:text-indigo-300 font-semibold"
            >
              + Add Branch
            </button>
          </div>

          {branches.map((branch, idx) => (
            <div key={idx} className="p-4 bg-slate-800/60 rounded-xl border border-slate-700 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-400">Branch #{idx + 1}</span>
                <label className="flex items-center gap-2 text-xs text-emerald-400 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={branch.is_optimal}
                    onChange={(e) => handleBranchChange(idx, 'is_optimal', e.target.checked)}
                    className="rounded bg-slate-900 border-slate-700 text-indigo-600"
                  />
                  Optimal Choice
                </label>
              </div>

              <input
                type="text"
                value={branch.choice_text}
                onChange={(e) => handleBranchChange(idx, 'choice_text', e.target.value)}
                placeholder="Learner choice option text..."
                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-xs text-slate-200"
              />

              <textarea
                rows="2"
                value={branch.consequence}
                onChange={(e) => handleBranchChange(idx, 'consequence', e.target.value)}
                placeholder="Realistic downstream consequence..."
                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2 text-xs text-slate-200"
              />
            </div>
          ))}
        </div>
      </div>

      <button
        type="button"
        disabled
        className="w-full py-3 bg-slate-800 text-slate-400 font-semibold rounded-xl border border-slate-700 cursor-not-allowed"
      >
        Scenario Authoring Persistence Not Enabled in MVP
      </button>
    </div>
  );
}
