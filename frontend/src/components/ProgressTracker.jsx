import React from 'react';

const STATE_BADGE_STYLES = {
  'Not assessed': 'bg-slate-800 text-slate-300 border-slate-700',
  Developing: 'bg-sky-500/20 text-sky-300 border-sky-500/30',
  'Reassessment required': 'bg-amber-500/20 text-amber-300 border-amber-500/30',
  'Demonstrated understanding': 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30',
};

export function ProgressTracker({ masteryStatus }) {
  const state = masteryStatus?.mastery_state || 'Not assessed';
  const attempts = masteryStatus?.attempts ?? 0;
  const reassessAttempts = masteryStatus?.reassessment_attempts_count ?? 0;
  const verifiedCount = masteryStatus?.verified_reassessments ?? 0;
  const badgeClass = STATE_BADGE_STYLES[state] || STATE_BADGE_STYLES['Not assessed'];

  return (
    <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-4">
      <div className="flex justify-between items-center gap-2">
        <h4 className="text-sm font-bold text-slate-200 flex items-center gap-2">
          <span>🏆</span> Mastery Verification State
        </h4>
        <span className={`text-xs px-2.5 py-0.5 rounded-full font-semibold border ${badgeClass}`}>
          {state}
        </span>
      </div>

      <div className="grid grid-cols-3 gap-2 text-center">
        <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5">
          <div className="text-base font-bold text-white">{attempts}</div>
          <div className="text-[11px] text-slate-400">Initial Attempts</div>
        </div>
        <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5">
          <div className="text-base font-bold text-white">{reassessAttempts}</div>
          <div className="text-[11px] text-slate-400">Reassessments</div>
        </div>
        <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5">
          <div className="text-base font-bold text-emerald-400">{verifiedCount}</div>
          <div className="text-[11px] text-slate-400">Verified</div>
        </div>
      </div>
    </div>
  );
}
