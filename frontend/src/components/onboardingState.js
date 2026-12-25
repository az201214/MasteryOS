export const ONBOARDING_STORAGE_KEY = 'masteryos.onboarding.v1';

export const ONBOARDING_STEPS = [
  {
    id: 'welcome',
    badge: 'Welcome',
    title: 'Welcome to MasteryOS',
    subtitle: 'Evidence-based decision learning — never mistaking clicks or chat turns for mastery.',
  },
  {
    id: 'learner-diagnosis',
    badge: 'Learner Guide (1/2)',
    title: 'Scenarios, Reasoning & Grounded AI Diagnosis',
    subtitle: 'Commit to a decision, explain why, and review evidence-checked misconception feedback.',
  },
  {
    id: 'learner-mastery',
    badge: 'Learner Guide (2/2)',
    title: 'Socratic Tutoring, Reassessment & Mastery Results',
    subtitle: 'How tutoring unlocks transfer reassessment and what earns Demonstrated understanding.',
  },
  {
    id: 'creator-dashboard',
    badge: 'Creator & Judge Guide',
    title: 'Creator Evidence Dashboard Metrics',
    subtitle: 'Every dashboard number is computed from SQLite with explicit numerators and denominators.',
  },
];

export const CREATOR_METRIC_GUIDES = [
  {
    metric: 'Total Learners',
    formula: 'Distinct active learner_id across interactions, assessed mastery records, tutoring sessions, and reassessments',
    denominator: 'Count (0 when no activity exists)',
  },
  {
    metric: 'Total Attempts',
    formula: 'COUNT(LearnerInteraction) across all scenarios in the course',
    denominator: 'Count (passive /telemetry/event logs do not inflate accuracy)',
  },
  {
    metric: 'Reassessment Participation',
    formula: 'Distinct learners with >= 1 evaluated reassessment (status = "evaluated")',
    denominator: 'Total active learners in the course (displays "—" when 0)',
  },
  {
    metric: 'Demonstrated Understanding Rate',
    formula: 'MasteryProgress records in state "Demonstrated understanding"',
    denominator: 'All assessed MasteryProgress records (excludes "Not assessed"; displays "—" when 0)',
  },
  {
    metric: 'Developing & Reassessment Required',
    formula: 'Exact record and distinct-learner counts currently in Developing or Reassessment required',
    denominator: 'Shown alongside total assessed records',
  },
  {
    metric: 'Concept-Level Misconception Patterns',
    formula: 'Grouped TutoringSession.diagnosed_misconception occurrences and verified corrections',
    denominator: 'Share = occurrences / total diagnosed sessions; Corrections = demonstrated / evaluated reassessments',
  },
  {
    metric: 'Learning Progress Over Time',
    formula: 'Daily initial attempts and demonstrated reassessments from persisted timestamps',
    denominator: 'Shown only when >= 2 distinct calendar dates exist in SQLite; never fabricated',
  },
];

export function clampStepIndex(index, totalSteps = ONBOARDING_STEPS.length) {
  if (totalSteps <= 0) return 0;
  return Math.max(0, Math.min(index, totalSteps - 1));
}

export function getNextStepIndex(currentIndex, totalSteps = ONBOARDING_STEPS.length) {
  return clampStepIndex(currentIndex + 1, totalSteps);
}

export function getPreviousStepIndex(currentIndex, totalSteps = ONBOARDING_STEPS.length) {
  return clampStepIndex(currentIndex - 1, totalSteps);
}

export function isLastStep(currentIndex, totalSteps = ONBOARDING_STEPS.length) {
  return totalSteps > 0 && clampStepIndex(currentIndex, totalSteps) === totalSteps - 1;
}

export function readOnboardingState(storage) {
  if (!storage) return null;
  try {
    const raw = storage.getItem(ONBOARDING_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed && (parsed.status === 'completed' || parsed.status === 'skipped')) {
      return parsed;
    }
    return null;
  } catch {
    return null;
  }
}

export function writeOnboardingState(storage, status) {
  if (!storage) return null;
  const safeStatus = status === 'completed' ? 'completed' : 'skipped';
  const payload = {
    status: safeStatus,
    version: 1,
    updatedAt: new Date().toISOString(),
  };
  try {
    storage.setItem(ONBOARDING_STORAGE_KEY, JSON.stringify(payload));
  } catch {
    // Ignore storage quota/privacy mode errors without blocking app usage
  }
  return payload;
}

export function shouldAutoOpenOnboarding(storage) {
  return readOnboardingState(storage) === null;
}

export function createInitialGuideSession(storage) {
  return {
    isOpen: shouldAutoOpenOnboarding(storage),
    stepIndex: 0,
  };
}

export function reopenOnboardingGuide() {
  return {
    isOpen: true,
    stepIndex: 0,
  };
}

export function skipOnboardingGuide(storage) {
  writeOnboardingState(storage, 'skipped');
  return {
    isOpen: false,
    stepIndex: 0,
  };
}

export function finishOnboardingGuide(storage) {
  writeOnboardingState(storage, 'completed');
  return {
    isOpen: false,
    stepIndex: 0,
  };
}
