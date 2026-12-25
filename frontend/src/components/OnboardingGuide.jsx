import React, { useEffect } from 'react';
import {
  BarChart3,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  KeyRound,
  Sparkles,
  X,
} from 'lucide-react';
import {
  CREATOR_METRIC_GUIDES,
  ONBOARDING_STEPS,
  getNextStepIndex,
  getPreviousStepIndex,
  isLastStep,
} from './onboardingState';

export function OnboardingGuide({
  isOpen,
  stepIndex,
  onStepChange,
  onSkip,
  onFinish,
  onNavigate,
}) {
  useEffect(() => {
    if (!isOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        onSkip();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onSkip]);

  if (!isOpen) return null;

  const totalSteps = ONBOARDING_STEPS.length;
  const currentStep = ONBOARDING_STEPS[stepIndex] || ONBOARDING_STEPS[0];
  const onFinalStep = isLastStep(stepIndex, totalSteps);
  const progressPercent = Math.round(((stepIndex + 1) / totalSteps) * 100);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-3 sm:p-6 overflow-y-auto"
    >
      <div className="w-full max-w-3xl bg-slate-900 border border-slate-700/80 rounded-2xl shadow-2xl overflow-hidden my-auto">
        {/* Top Bar & Progress Indicator */}
        <div className="px-5 py-4 sm:px-6 border-b border-slate-800 bg-slate-900/95 space-y-3">
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                  {currentStep.badge}
                </span>
                <span className="text-xs text-slate-400">
                  Step {stepIndex + 1} of {totalSteps}
                </span>
              </div>
              <h2 id="onboarding-title" className="text-lg sm:text-xl font-bold text-white">
                {currentStep.title}
              </h2>
              <p className="text-xs sm:text-sm text-slate-400">{currentStep.subtitle}</p>
            </div>

            <button
              type="button"
              onClick={onSkip}
              aria-label="Close guide"
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors shrink-0"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Step Dots + Progress Bar */}
          <div className="space-y-2">
            <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-indigo-500 to-emerald-400 transition-all duration-300"
                style={{ width: `${progressPercent}%` }}
              />
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {ONBOARDING_STEPS.map((step, idx) => {
                const isActive = idx === stepIndex;
                const isDone = idx < stepIndex;
                return (
                  <button
                    key={step.id}
                    type="button"
                    onClick={() => onStepChange(idx)}
                    className={`text-left px-2.5 py-1.5 rounded-lg border text-[11px] font-medium transition-all truncate ${
                      isActive
                        ? 'bg-indigo-600/20 border-indigo-500 text-indigo-200'
                        : isDone
                          ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300 hover:bg-emerald-500/15'
                          : 'bg-slate-800/50 border-slate-800 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {idx + 1}. {step.badge}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Step Body */}
        <div className="p-5 sm:p-6 max-h-[65vh] overflow-y-auto space-y-4 text-xs sm:text-sm text-slate-300">
          {currentStep.id === 'welcome' && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-indigo-300 font-semibold text-xs">
                    <BookOpen className="w-4 h-4" /> Learner Scenario
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Solve a high-stakes scenario, receive grounded misconception diagnosis, practice with a Socratic tutor, and verify transfer on a new context.
                  </p>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-emerald-300 font-semibold text-xs">
                    <BarChart3 className="w-4 h-4" /> Creator Studio
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Inspect real SQLite evidence metrics, sample sizes, misconception patterns, and multi-day progress without fabricated analytics.
                  </p>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                  <div className="flex items-center gap-2 text-amber-300 font-semibold text-xs">
                    <Sparkles className="w-4 h-4" /> Admin Governance
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Verify live SQLite record counts, PII redaction before AI & DB writes, and whether a Gemini API key is configured.
                  </p>
                </div>
              </div>

              <div className="bg-amber-950/30 border border-amber-500/40 rounded-xl p-4 flex items-start gap-3">
                <KeyRound className="w-5 h-5 text-amber-300 shrink-0 mt-0.5" />
                <div className="space-y-1 text-xs">
                  <p className="font-semibold text-amber-200">
                    Live AI Features Require a Configured Gemini API Key
                  </p>
                  <p className="text-amber-100/80 leading-relaxed">
                    Diagnosis, Socratic tutoring, reassessment generation, and mastery evaluation call Google Gemini via{' '}
                    <code className="bg-slate-950/80 px-1.5 py-0.5 rounded text-amber-200">GEMINI_API_KEY</code>{' '}
                    in <code className="bg-slate-950/80 px-1.5 py-0.5 rounded text-amber-200">backend/.env</code>.
                    Without a valid key, MasteryOS fails closed with an HTTP 503 message and never fabricates AI output or learner stats.
                  </p>
                </div>
              </div>

              <p className="text-xs text-slate-400">
                You can skip this walkthrough at any time and reopen it later from the persistent{' '}
                <strong className="text-slate-200">Help</strong> button in the top navigation bar.
              </p>
            </div>
          )}

          {currentStep.id === 'learner-diagnosis' && (
            <div className="space-y-3">
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                <h3 className="text-xs sm:text-sm font-bold text-white">
                  1. Open a Scenario & Review Supplied Material
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  On the <strong>Learner Scenario</strong> tab (<code>/</code>), read the{' '}
                  <strong>Supplied Learning Material</strong> card (such as the{' '}
                  <em>Zero-Trust Launch Governance Standard</em>) and the scenario crisis prompt.
                  Expected answers stay strictly server-side.
                </p>
              </div>

              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                <h3 className="text-xs sm:text-sm font-bold text-white">
                  2. Submit Your Initial Answer & Reasoning
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Click one decision branch, explain your trade-offs in{' '}
                  <strong>Explain Your Reasoning</strong>, and click{' '}
                  <strong>Commit Decision &amp; Diagnose Misconception</strong>. PII such as emails, phone
                  numbers, SSNs, or card numbers is redacted before AI calls or database storage.
                </p>
              </div>

              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                <h3 className="text-xs sm:text-sm font-bold text-white">
                  3. Understand the Grounded AI Diagnosis
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Gemini classifies your response as <strong>Correct</strong>,{' '}
                  <strong>Uncertain</strong> (low confidence or explicit uncertainty), or{' '}
                  <strong>Incorrect — Misconception Detected</strong>, cites a verbatim{' '}
                  <strong>Material Reference</strong> quote verified on the server, and sets progress to{' '}
                  <strong>Developing</strong>—initial answers never grant mastery.
                </p>
              </div>
            </div>
          )}

          {currentStep.id === 'learner-mastery' && (
            <div className="space-y-3">
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                <h3 className="text-xs sm:text-sm font-bold text-white">
                  4. Continue Multi-Turn Socratic Tutoring
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Reply in <strong>Respond to Tutor</strong> to work through the trade-off. The tutor
                  adapts scaffolding without leaking answers or inflating mastery scores, and your full
                  session restores from SQLite if you refresh the browser. Once substantive dialogue
                  completes, state moves to <strong>Reassessment required</strong>.
                </p>
              </div>

              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-1.5">
                <h3 className="text-xs sm:text-sm font-bold text-white">
                  5. Complete a Distinct Transfer Reassessment
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Click <strong>Start Concept Verification Reassessment</strong>. MasteryOS generates a
                  new transfer context testing the same learning objective (rejecting duplicates,
                  superficial paraphrases, and unrelated questions). Enter both your decision and your
                  conceptual reasoning, then submit.
                </p>
              </div>

              <div className="bg-emerald-950/25 border border-emerald-500/30 rounded-xl p-4 space-y-1.5">
                <h3 className="text-xs sm:text-sm font-bold text-emerald-300 flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4" /> 6. Understanding Mastery Results
                </h3>
                <p className="text-xs text-slate-200 leading-relaxed">
                  <strong>Demonstrated understanding</strong> is granted <strong>only</strong> when all
                  four evidence checks pass: evaluation outcome is <code>demonstrated</code>,{' '}
                  <code>conceptual_reasoning_valid</code> is true,{' '}
                  <code>misconception_corrected</code> is true, and a verified{' '}
                  <strong>Material Reference</strong> supports the judgment. AI confidence is shown
                  separately as metadata.
                </p>
              </div>
            </div>
          )}

          {currentStep.id === 'creator-dashboard' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-300 leading-relaxed">
                Open <strong>Creator Studio</strong> (<code>/creator</code>) to inspect live SQLite
                evidence metrics. Empty datasets display <code>—</code> instead of misleading
                percentages, small cohorts (<code>n &lt; 5</code>) show a sample-size warning, and
                learner PII, API keys, and expected answers are never exposed.
              </p>

              <div className="overflow-x-auto border border-slate-800 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950/80 text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2.5 px-3">Metric</th>
                      <th className="py-2.5 px-3">Numerator / Source</th>
                      <th className="py-2.5 px-3">Denominator &amp; Rule</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {CREATOR_METRIC_GUIDES.map((item) => (
                      <tr key={item.metric} className="bg-slate-900/60">
                        <td className="py-2.5 px-3 font-semibold text-white align-top whitespace-nowrap">
                          {item.metric}
                        </td>
                        <td className="py-2.5 px-3 text-slate-300 align-top">{item.formula}</td>
                        <td className="py-2.5 px-3 text-slate-400 align-top">{item.denominator}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {onNavigate && (
                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => {
                      onFinish();
                      onNavigate('/');
                    }}
                    className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-indigo-600/20 text-indigo-300 border border-indigo-500/40 hover:bg-indigo-600/30"
                  >
                    Go to Learner Scenario
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      onFinish();
                      onNavigate('/creator');
                    }}
                    className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-emerald-600/20 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-600/30"
                  >
                    Go to Creator Dashboard
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer Navigation Controls */}
        <div className="px-5 py-4 sm:px-6 border-t border-slate-800 bg-slate-900/95 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={onSkip}
            className="text-xs font-semibold px-3.5 py-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            Skip Guide
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onStepChange(getPreviousStepIndex(stepIndex, totalSteps))}
              disabled={stepIndex === 0}
              className="text-xs font-semibold px-3.5 py-2 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
            >
              <ChevronLeft className="w-4 h-4" /> Back
            </button>

            {onFinalStep ? (
              <button
                type="button"
                onClick={onFinish}
                className="text-xs font-semibold px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white shadow-md shadow-emerald-600/20 flex items-center gap-1.5 transition-colors"
              >
                <CheckCircle2 className="w-4 h-4" /> Finish
              </button>
            ) : (
              <button
                type="button"
                onClick={() => onStepChange(getNextStepIndex(stepIndex, totalSteps))}
                className="text-xs font-semibold px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white shadow-md shadow-indigo-600/20 flex items-center gap-1.5 transition-colors"
              >
                Next <ChevronRight className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
