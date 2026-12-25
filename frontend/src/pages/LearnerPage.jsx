import React, { useState, useEffect } from 'react';
import { ScenarioPlayer } from '../components/ScenarioPlayer';
import { ProgressTracker } from '../components/ProgressTracker';

export function LearnerPage() {
  const [scenario, setScenario] = useState(null);
  const [learningState, setLearningState] = useState(null);
  const [masteryStatus, setMasteryStatus] = useState({
    attempts: 0,
    success_rate: 0,
    mastery_state: 'Not assessed',
    reassessment_attempts_count: 0,
    verified_reassessments: 0,
    mastery_achieved: false,
  });

  useEffect(() => {
    fetch('/api/scenarios/1')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setScenario(data);
      })
      .catch(() => {});

    fetch('/api/scenarios/1/learning-state?learner_id=1')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) {
          setLearningState(data);
          if (data.mastery_status) {
            setMasteryStatus(data.mastery_status);
          }
        }
      })
      .catch(() => {});
  }, []);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <div className="lg:col-span-2">
        <ScenarioPlayer
          scenario={scenario}
          learnerId={1}
          initialLearningState={learningState}
          onMasteryUpdate={(nextStatus) => {
            if (nextStatus) setMasteryStatus(nextStatus);
          }}
        />
      </div>
      <div className="space-y-6">
        <ProgressTracker masteryStatus={masteryStatus} />

        {/* Evidence-Based Mastery Rules Card */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-3">
          <h4 className="text-sm font-bold text-slate-200 flex items-center gap-2">
            <span>💡</span> Verification & Mastery Rules
          </h4>
          <ul className="text-xs text-slate-400 space-y-2 leading-relaxed">
            <li>• Initial answers alone place progress in <strong>Developing</strong>—never Mastery.</li>
            <li>• Socratic tutoring unlocks concept verification without inflating mastery.</li>
            <li>• <strong>Demonstrated understanding</strong> requires passing a distinct transfer reassessment with sound conceptual reasoning.</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
