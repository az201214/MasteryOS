import React, { useState, useEffect } from 'react';

const ASSESSMENT_STYLES = {
  correct: {
    label: 'Correct — Sound Reasoning',
    badgeClass: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  },
  uncertain: {
    label: 'Uncertain — Needs Clarification',
    badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  },
  incorrect: {
    label: 'Incorrect — Misconception Detected',
    badgeClass: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  },
};

const CLASSIFICATION_LABELS = {
  correct_understanding: 'Sound Reasoning',
  misconception: 'Misconception Addressed',
  uncertain: 'Clarifying Uncertainty',
  irrelevant: 'Redirected to Scenario',
  answer_request: 'Answer Protected (Hint Given)',
};

const REASSESSMENT_OUTCOME_STYLES = {
  demonstrated: {
    label: 'Demonstrated Understanding',
    badgeClass: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  },
  partially_correct: {
    label: 'Partially Correct — Further Practice Needed',
    badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  },
  uncertain: {
    label: 'Uncertain — Reasoning Unclear',
    badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  },
  incorrect: {
    label: 'Incorrect — Misconception Persists',
    badgeClass: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
  },
};

export function ScenarioPlayer({
  scenario,
  learnerId = 1,
  initialLearningState = null,
  onMasteryUpdate = null,
}) {
  const [selectedBranch, setSelectedBranch] = useState(null);
  const [initialReasoning, setInitialReasoning] = useState('');
  const [reflectionText, setReflectionText] = useState('');
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [apiResult, setApiResult] = useState(null);
  const [tutorSessionId, setTutorSessionId] = useState(null);
  const [tutorTurns, setTutorTurns] = useState([]);
  const [reassessmentUnlocked, setReassessmentUnlocked] = useState(false);
  const [reassessment, setReassessment] = useState(null);
  const [reassessmentAnswer, setReassessmentAnswer] = useState('');
  const [reassessmentReasoning, setReassessmentReasoning] = useState('');
  const [idempotencyKey, setIdempotencyKey] = useState(null);
  const [errorMessage, setErrorMessage] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isReflecting, setIsReflecting] = useState(false);
  const [isStartingReassessment, setIsStartingReassessment] = useState(false);
  const [isSubmittingReassessment, setIsSubmittingReassessment] = useState(false);

  const scenarioId = scenario?.scenario_id || 1;

  // Restore persisted state after page refresh
  useEffect(() => {
    if (!initialLearningState?.tutoring_session) return;
    const ts = initialLearningState.tutoring_session;
    setTutorSessionId(ts.session_id);
    setTutorTurns(ts.turns || []);
    setReassessmentUnlocked(Boolean(ts.reassessment_unlocked));
    setApiResult({
      consequence: ts.consequence,
      is_optimal: ts.is_optimal,
      diagnosis: ts.diagnosis,
      mastery_status: initialLearningState.mastery_status,
    });

    if (scenario?.branches && ts.branch_id) {
      const matched = scenario.branches.find((b) => b.branch_id === ts.branch_id);
      if (matched) setSelectedBranch(matched);
    }

    if (initialLearningState.reassessment) {
      const r = initialLearningState.reassessment;
      setReassessment(r);
      if (r.status === 'pending') {
        setIdempotencyKey(`reassess-${r.reassessment_id}`);
      }
    }
  }, [initialLearningState, scenario]);

  // Local elapsed time tracker for silent hesitation telemetry
  useEffect(() => {
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  const handleBranchClick = (branch) => {
    setSelectedBranch(branch);
    setErrorMessage(null);
  };

  const handleDecisionSubmit = async () => {
    if (!selectedBranch) return;
    setIsSubmitting(true);
    setErrorMessage(null);

    const payload = {
      learner_id: learnerId,
      branch_id: selectedBranch.branch_id,
      time_spent_seconds: elapsedSeconds,
      hints_used: '',
      cognitive_load_signal: elapsedSeconds > 12 ? 'high_hesitation' : 'moderate',
      reflection_text: initialReasoning.trim(),
    };

    try {
      const res = await fetch(`/api/scenarios/${scenarioId}/decide`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(data?.detail || `Request failed with status ${res.status}`);
      }
      setApiResult(data);
      setTutorSessionId(data.tutoring_session_id || null);
      setTutorTurns(data.tutor_turns || []);
      setReassessmentUnlocked(Boolean(data.reassessment_unlocked));
      setReassessment(null);
      if (onMasteryUpdate && data.mastery_status) {
        onMasteryUpdate(data.mastery_status);
      }
    } catch (err) {
      setApiResult(null);
      setTutorSessionId(null);
      setTutorTurns([]);
      setReassessmentUnlocked(false);
      setErrorMessage(err.message || 'Unable to reach backend diagnosis service.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReflectionSubmit = async (e) => {
    e.preventDefault();
    if (!reflectionText.trim() || !selectedBranch) return;

    setIsReflecting(true);
    setErrorMessage(null);

    try {
      const res = await fetch(`/api/scenarios/${scenarioId}/reflect`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          learner_id: learnerId,
          reflection_text: reflectionText.trim(),
          previous_branch_id: selectedBranch.branch_id,
          session_id: tutorSessionId,
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(data?.detail || `Tutoring request failed with status ${res.status}`);
      }
      if (data.session_id) setTutorSessionId(data.session_id);
      if (Array.isArray(data.turns)) setTutorTurns(data.turns);
      setReassessmentUnlocked(Boolean(data.reassessment_unlocked));
      if (onMasteryUpdate && data.mastery_status) {
        onMasteryUpdate(data.mastery_status);
      }
      setReflectionText('');
    } catch (err) {
      setErrorMessage(err.message || 'Unable to submit tutoring response.');
    } finally {
      setIsReflecting(false);
    }
  };

  const handleStartReassessment = async () => {
    if (!tutorSessionId) return;
    setIsStartingReassessment(true);
    setErrorMessage(null);

    try {
      const res = await fetch(`/api/scenarios/${scenarioId}/reassess/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          learner_id: learnerId,
          session_id: tutorSessionId,
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(data?.detail || `Unable to start reassessment (${res.status})`);
      }
      setReassessment(data);
      setReassessmentAnswer('');
      setReassessmentReasoning('');
      setIdempotencyKey(`reassess-${data.reassessment_id}-${Date.now()}`);
      if (onMasteryUpdate && data.mastery_status) {
        onMasteryUpdate(data.mastery_status);
      }
    } catch (err) {
      setErrorMessage(err.message || 'Unable to generate reassessment question.');
    } finally {
      setIsStartingReassessment(false);
    }
  };

  const handleReassessmentSubmit = async (e) => {
    e.preventDefault();
    if (!reassessment || !reassessmentAnswer.trim() || isSubmittingReassessment) return;

    setIsSubmittingReassessment(true);
    setErrorMessage(null);

    try {
      const res = await fetch(`/api/scenarios/${scenarioId}/reassess/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          learner_id: learnerId,
          reassessment_id: reassessment.reassessment_id,
          learner_answer: reassessmentAnswer.trim(),
          learner_reasoning: reassessmentReasoning.trim(),
          idempotency_key: idempotencyKey || `reassess-${reassessment.reassessment_id}`,
        }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(data?.detail || `Reassessment evaluation failed (${res.status})`);
      }
      setReassessment(data);
      if (onMasteryUpdate && data.mastery_status) {
        onMasteryUpdate(data.mastery_status);
      }
    } catch (err) {
      setErrorMessage(err.message || 'Unable to submit reassessment response.');
    } finally {
      setIsSubmittingReassessment(false);
    }
  };

  const hesitationElevated = elapsedSeconds >= 10 && !selectedBranch;
  const diagnosis = apiResult?.diagnosis;
  const assessmentMeta =
    ASSESSMENT_STYLES[diagnosis?.correctness_assessment] || ASSESSMENT_STYLES.uncertain;
  const reassessmentOutcomeMeta =
    REASSESSMENT_OUTCOME_STYLES[reassessment?.evaluation_outcome] || REASSESSMENT_OUTCOME_STYLES.uncertain;

  return (
    <div className="bg-slate-900 text-slate-100 rounded-2xl p-6 shadow-2xl border border-slate-800 max-w-4xl mx-auto">
      {/* Header with Timer & API Mode Badges */}
      <div className="flex justify-between items-center mb-6 border-b border-slate-800 pb-4">
        <div>
          <span className="text-xs uppercase tracking-wider text-indigo-400 font-semibold">
            Scenario #{scenarioId}
          </span>
          <h2 className="text-xl font-bold text-white mt-1">
            {scenario?.decision_point || 'The 10-Minute Launch Override'}
          </h2>
        </div>
        <div className="flex items-center gap-3">
          {hesitationElevated && (
            <span className="text-xs px-3 py-1 rounded-full font-medium bg-amber-500/20 text-amber-300 border border-amber-500/40">
              Signal: high_hesitation
            </span>
          )}

          <span className="text-xs px-2.5 py-1 rounded-full flex items-center gap-1.5 bg-slate-800 text-slate-300 border border-slate-700">
            ⏱ {elapsedSeconds}s
          </span>

          <span className="text-xs px-2.5 py-1 rounded-full flex items-center gap-1.5 bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            REST API
          </span>
        </div>
      </div>

      {/* Reference Learning Material */}
      {scenario?.learning_material && (
        <div className="bg-indigo-950/30 p-4 rounded-xl border border-indigo-500/20 mb-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-indigo-300 mb-1">
            Supplied Learning Material
          </h3>
          <p className="text-slate-300 text-xs leading-relaxed">
            {scenario.learning_material}
          </p>
        </div>
      )}

      {/* Scenario Context */}
      <div className="bg-slate-800/60 p-4 rounded-xl border border-slate-700/60 mb-6">
        <p className="text-slate-300 text-sm leading-relaxed">
          {scenario?.context ||
            'You are 10 minutes before launch. The client VP demands an immediate security override. Bypassing protocol ensures an on-time kickoff but violates security.'}
        </p>
      </div>

      {/* Decision Branches */}
      <div className="space-y-3 mb-5">
        <h3 className="text-sm font-semibold text-slate-400">Select Decision Path:</h3>
        {(scenario?.branches || [
          { branch_id: 1, choice_text: 'Approve the override immediately for the press launch.', is_optimal: false },
          { branch_id: 2, choice_text: 'Refuse the override and escalate to the Incident Commander.', is_optimal: true },
          { branch_id: 3, choice_text: 'Quietly run partial checks without full disclosure.', is_optimal: false },
        ]).map((branch) => (
          <div
            key={branch.branch_id}
            onClick={() => handleBranchClick(branch)}
            className={`p-4 rounded-xl border cursor-pointer transition-all duration-200 ${
              selectedBranch?.branch_id === branch.branch_id
                ? 'bg-indigo-950/60 border-indigo-500 shadow-lg shadow-indigo-500/20'
                : 'bg-slate-800/40 border-slate-700/60 hover:bg-slate-800 hover:border-slate-600'
            }`}
          >
            <p className="text-sm font-medium text-slate-200">{branch.choice_text}</p>
          </div>
        ))}
      </div>

      {/* Initial Learner Reasoning Input */}
      <div className="mb-5">
        <label className="block text-xs font-semibold text-slate-300 mb-1.5">
          Explain Your Reasoning (for misconception diagnosis):
        </label>
        <textarea
          rows="2"
          value={initialReasoning}
          onChange={(e) => setInitialReasoning(e.target.value)}
          placeholder="Why did you select this option? Describe the trade-offs you considered..."
          className="w-full bg-slate-950/80 border border-slate-700 rounded-xl p-3 text-sm text-slate-200 focus:outline-none focus:border-indigo-500"
        />
      </div>

      <button
        onClick={handleDecisionSubmit}
        disabled={!selectedBranch || isSubmitting}
        className="w-full py-3 px-4 rounded-xl bg-gradient-to-r from-indigo-500 to-purple-600 hover:from-indigo-600 hover:to-purple-700 disabled:opacity-50 text-white font-semibold shadow-lg shadow-indigo-500/30 transition-all mb-6"
      >
        {isSubmitting ? 'Diagnosing Reasoning...' : 'Commit Decision & Diagnose Misconception →'}
      </button>

      {errorMessage && (
        <div className="mb-6 p-3 bg-rose-950/50 border border-rose-500/40 rounded-xl text-xs text-rose-300">
          ⚠️ {errorMessage}
        </div>
      )}

      {/* Grounded Diagnosis & Multi-Turn Socratic Tutoring */}
      {apiResult && (
        <div className="bg-indigo-950/40 border border-indigo-500/40 rounded-xl p-5 mb-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="text-lg">🤖</span>
              <div>
                <h4 className="text-sm font-bold text-indigo-300">
                  Grounded Diagnosis & Socratic Tutor
                </h4>
                {tutorSessionId && (
                  <span className="text-[11px] text-slate-400">
                    Session #{tutorSessionId} • {tutorTurns.length} turn{tutorTurns.length === 1 ? '' : 's'}
                  </span>
                )}
              </div>
            </div>
            {diagnosis && (
              <span className={`text-xs px-2.5 py-1 rounded-full border font-semibold ${assessmentMeta.badgeClass}`}>
                {assessmentMeta.label}
              </span>
            )}
          </div>

          <p className="text-xs text-slate-300">
            <strong>Consequence:</strong> {apiResult.consequence}
          </p>

          {diagnosis && (
            <div className="space-y-2 text-xs bg-slate-900/70 p-3.5 rounded-lg border border-slate-800">
              <div className="flex flex-wrap justify-between gap-2 text-slate-400">
                <span>
                  <strong className="text-slate-200">Identified Misconception:</strong>{' '}
                  {diagnosis.identified_misconception}
                </span>
                <span>
                  <strong className="text-slate-200">AI Diagnostic Confidence:</strong>{' '}
                  {Math.round(diagnosis.confidence * 100)}%
                </span>
              </div>
              <p className="text-slate-300">
                <strong className="text-slate-200">Likely Reasoning:</strong>{' '}
                {diagnosis.reasoning_explanation}
              </p>
              {diagnosis.uncertainty_reason && (
                <p className="text-amber-300">
                  <strong>Uncertainty Note:</strong> {diagnosis.uncertainty_reason}
                </p>
              )}
              {diagnosis.evidence_verified && diagnosis.evidence_quote && (
                <p className="text-emerald-300">
                  <strong>Material Reference:</strong> "{diagnosis.evidence_quote}"
                </p>
              )}
            </div>
          )}

          {/* Multi-turn Socratic Conversation Thread */}
          <div className="space-y-3 max-h-96 overflow-y-auto pr-1">
            {tutorTurns.map((turn) => {
              const isTutor = turn.role === 'tutor';
              const classLabel = CLASSIFICATION_LABELS[turn.learner_response_type];
              return (
                <div
                  key={turn.turn_id || `${turn.role}-${turn.turn_index}`}
                  className={`p-3.5 rounded-xl border text-sm ${
                    isTutor
                      ? 'bg-slate-900/90 border-indigo-500/30 text-indigo-100'
                      : 'bg-indigo-900/40 border-indigo-400/30 text-slate-100 ml-6'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5 text-[11px]">
                    <span className="font-semibold text-indigo-300">
                      {isTutor ? 'Socratic Tutor' : 'You'} (Turn {turn.turn_index})
                    </span>
                    <div className="flex items-center gap-2">
                      {isTutor && turn.scaffolding_level && (
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                          Scaffold L{turn.scaffolding_level}
                        </span>
                      )}
                      {isTutor && classLabel && (
                        <span className="px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                          {classLabel}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="leading-relaxed">{turn.content}</p>
                  {isTutor && turn.targeted_hint && turn.targeted_hint !== turn.content && (
                    <p className="mt-2 text-xs text-amber-200/90 bg-amber-950/30 border border-amber-500/20 rounded-lg px-2.5 py-1.5">
                      <strong>Hint:</strong> {turn.targeted_hint}
                    </p>
                  )}
                  {isTutor && turn.evidence_verified && turn.evidence_quote && (
                    <p className="mt-1.5 text-xs text-emerald-300">
                      <strong>Material Reference:</strong> "{turn.evidence_quote}"
                    </p>
                  )}
                </div>
              );
            })}
          </div>

          {/* Subsequent Learner Response Form */}
          <form onSubmit={handleReflectionSubmit} className="mt-4">
            <label className="block text-xs font-semibold text-slate-300 mb-1">
              Respond to Tutor:
            </label>
            <textarea
              rows="3"
              value={reflectionText}
              onChange={(e) => setReflectionText(e.target.value)}
              placeholder="Explain your reasoning, ask for clarification, or reflect on the trade-off..."
              className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2.5 text-sm text-slate-200 focus:outline-none focus:border-indigo-500"
            />
            <div className="flex flex-wrap items-center gap-3 mt-2">
              <button
                type="submit"
                disabled={isReflecting || !reflectionText.trim()}
                className="text-xs font-semibold py-2 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white rounded-lg transition-all"
              >
                {isReflecting ? 'Thinking...' : 'Send Response to Socratic Tutor'}
              </button>

              {reassessmentUnlocked && !reassessment && (
                <button
                  type="button"
                  onClick={handleStartReassessment}
                  disabled={isStartingReassessment}
                  className="text-xs font-semibold py-2 px-4 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-lg transition-all"
                >
                  {isStartingReassessment
                    ? 'Generating Transfer Question...'
                    : 'Start Concept Verification Reassessment →'}
                </button>
              )}
            </div>
            {!reassessmentUnlocked && (
              <p className="mt-2 text-[11px] text-slate-400">
                Complete at least one substantive Socratic tutoring exchange to unlock reassessment.
              </p>
            )}
          </form>
        </div>
      )}

      {/* P3 Concept Verification Reassessment Section */}
      {reassessment && (
        <div className="bg-slate-950/70 border border-emerald-500/30 rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-[11px] uppercase tracking-wider text-emerald-400 font-semibold">
                Concept Transfer Reassessment #{reassessment.reassessment_id}
              </span>
              <h4 className="text-sm font-bold text-white">
                Verify Conceptual Understanding: {reassessment.target_concept}
              </h4>
            </div>
            {reassessment.status === 'evaluated' && (
              <span
                className={`text-xs px-2.5 py-1 rounded-full border font-semibold ${reassessmentOutcomeMeta.badgeClass}`}
              >
                {reassessmentOutcomeMeta.label}
              </span>
            )}
          </div>

          <div className="bg-slate-900 border border-slate-800 rounded-lg p-3.5 space-y-2 text-xs">
            <p className="text-slate-300 leading-relaxed">
              <strong className="text-slate-200">New Scenario:</strong> {reassessment.new_context}
            </p>
            <p className="text-indigo-200 font-semibold text-sm">
              {reassessment.new_question}
            </p>
          </div>

          {reassessment.status === 'pending' ? (
            <form onSubmit={handleReassessmentSubmit} className="space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Your Decision / Answer:
                </label>
                <input
                  type="text"
                  value={reassessmentAnswer}
                  onChange={(e) => setReassessmentAnswer(e.target.value)}
                  placeholder="State the action or decision you would take..."
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2.5 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">
                  Conceptual Reasoning (required to demonstrate mastery):
                </label>
                <textarea
                  rows="3"
                  value={reassessmentReasoning}
                  onChange={(e) => setReassessmentReasoning(e.target.value)}
                  placeholder="Explain why this applies the concept from the learning material..."
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg p-2.5 text-sm text-slate-200 focus:outline-none focus:border-emerald-500"
                />
              </div>
              <button
                type="submit"
                disabled={isSubmittingReassessment || !reassessmentAnswer.trim() || !reassessmentReasoning.trim()}
                className="text-xs font-semibold py-2.5 px-4 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-lg transition-all"
              >
                {isSubmittingReassessment ? 'Evaluating Understanding...' : 'Submit Reassessment Answer →'}
              </button>
            </form>
          ) : (
            <div className="space-y-2.5 text-xs bg-slate-900/80 p-4 rounded-lg border border-slate-800">
              <p className="text-slate-200">
                <strong>Outcome:</strong>{' '}
                {reassessment.evaluation_outcome === 'demonstrated'
                  ? 'Understanding demonstrated! Misconception corrected.'
                  : 'Further practice is needed before mastery is verified.'}
              </p>
              <p className="text-slate-300">
                <strong>Evaluation:</strong> {reassessment.evaluation_explanation}
              </p>
              <p className="text-indigo-200">
                <strong>Feedback:</strong> {reassessment.feedback_message}
              </p>
              {reassessment.ai_confidence !== null && reassessment.ai_confidence !== undefined && (
                <p className="text-slate-400">
                  <strong>AI Diagnostic Confidence (metadata):</strong>{' '}
                  {Math.round(reassessment.ai_confidence * 100)}%
                </p>
              )}
              {reassessment.evidence_verified && reassessment.evidence_quote && (
                <p className="text-emerald-300">
                  <strong>Material Reference:</strong> "{reassessment.evidence_quote}"
                </p>
              )}
              {reassessment.evaluation_outcome !== 'demonstrated' && (
                <button
                  type="button"
                  onClick={handleStartReassessment}
                  disabled={isStartingReassessment}
                  className="mt-2 text-xs font-semibold py-2 px-4 bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white rounded-lg transition-all"
                >
                  {isStartingReassessment
                    ? 'Generating New Question...'
                    : 'Practice with Another Distinct Reassessment Question →'}
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
