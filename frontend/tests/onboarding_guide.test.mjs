import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  CREATOR_METRIC_GUIDES,
  ONBOARDING_STEPS,
  ONBOARDING_STORAGE_KEY,
  createInitialGuideSession,
  finishOnboardingGuide,
  getNextStepIndex,
  getPreviousStepIndex,
  isLastStep,
  readOnboardingState,
  reopenOnboardingGuide,
  shouldAutoOpenOnboarding,
  skipOnboardingGuide,
} from '../src/components/onboardingState.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const appPath = path.resolve(__dirname, '../src/App.jsx');
const guidePath = path.resolve(__dirname, '../src/components/OnboardingGuide.jsx');

function createMockStorage() {
  const store = new Map();
  return {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  };
}

test('Onboarding navigation controls step forward/back safely within bounds', () => {
  assert.equal(ONBOARDING_STEPS.length, 4);
  assert.equal(getPreviousStepIndex(0), 0, 'Back at step 0 stays at 0');
  assert.equal(getNextStepIndex(0), 1, 'Next advances from 0 to 1');
  assert.equal(getNextStepIndex(1), 2, 'Next advances from 1 to 2');
  assert.equal(getNextStepIndex(2), 3, 'Next advances from 2 to 3');
  assert.equal(getNextStepIndex(3), 3, 'Next at last step stays clamped');
  assert.equal(getPreviousStepIndex(3), 2, 'Back steps from 3 to 2');
  assert.equal(isLastStep(2), false);
  assert.equal(isLastStep(3), true);
});

test('Onboarding auto-opens on first visit, skips non-blockingly, completes, and reopens cleanly', () => {
  const storage = createMockStorage();

  // First visit: opens automatically
  const firstSession = createInitialGuideSession(storage);
  assert.equal(firstSession.isOpen, true);
  assert.equal(firstSession.stepIndex, 0);

  // Skip persists locally without sensitive data and closes modal
  const afterSkip = skipOnboardingGuide(storage);
  assert.equal(afterSkip.isOpen, false);
  assert.equal(shouldAutoOpenOnboarding(storage), false);
  const savedSkip = readOnboardingState(storage);
  assert.equal(savedSkip.status, 'skipped');
  assert.equal(Object.keys(savedSkip).includes('apiKey'), false);
  assert.equal(Object.keys(savedSkip).includes('email'), false);

  // Subsequent visit stays non-blocking
  const secondVisit = createInitialGuideSession(storage);
  assert.equal(secondVisit.isOpen, false);

  // Reopen via Help button resets to step 0 and opens
  const reopened = reopenOnboardingGuide();
  assert.equal(reopened.isOpen, true);
  assert.equal(reopened.stepIndex, 0);

  // Finish persists completion status
  const afterFinish = finishOnboardingGuide(storage);
  assert.equal(afterFinish.isOpen, false);
  assert.equal(shouldAutoOpenOnboarding(storage), false);
  assert.equal(readOnboardingState(storage).status, 'completed');
  assert.equal(storage.getItem(ONBOARDING_STORAGE_KEY).includes('completed'), true);
});

test('OnboardingGuide UI covers welcome, 6 learner stages, creator metric denominators, Gemini key note, and controls', () => {
  const guideSource = fs.readFileSync(guidePath, 'utf8');
  const appSource = fs.readFileSync(appPath, 'utf8');

  // Persistent Help button in App shell
  assert.equal(appSource.includes('Help / Guide'), true);
  assert.equal(appSource.includes('Open MasteryOS Guide'), true);
  assert.equal(appSource.includes('<OnboardingGuide'), true);

  // Controls & progress indicators
  assert.equal(guideSource.includes('Skip Guide'), true);
  assert.equal(guideSource.includes('Back'), true);
  assert.equal(guideSource.includes('Next'), true);
  assert.equal(guideSource.includes('Finish'), true);
  assert.equal(guideSource.includes('Step {stepIndex + 1} of {totalSteps}'), true);
  assert.equal(guideSource.includes('role="dialog"'), true);

  // Learner walkthrough coverage (6 topics)
  assert.equal(guideSource.includes('Open a Scenario'), true);
  assert.equal(guideSource.includes('Submit Your Initial Answer & Reasoning'), true);
  assert.equal(guideSource.includes('Understand the Grounded AI Diagnosis'), true);
  assert.equal(guideSource.includes('Continue Multi-Turn Socratic Tutoring'), true);
  assert.equal(guideSource.includes('Complete a Distinct Transfer Reassessment'), true);
  assert.equal(guideSource.includes('Understanding Mastery Results'), true);

  // Live Gemini API key requirement and non-fabrication
  assert.equal(guideSource.includes('GEMINI_API_KEY'), true);
  assert.equal(guideSource.includes('never fabricates AI output'), true);

  // Creator dashboard metrics & denominators
  const metricNames = CREATOR_METRIC_GUIDES.map((m) => m.metric);
  assert.equal(metricNames.includes('Total Learners'), true);
  assert.equal(metricNames.includes('Total Attempts'), true);
  assert.equal(metricNames.includes('Reassessment Participation'), true);
  assert.equal(metricNames.includes('Demonstrated Understanding Rate'), true);
  assert.equal(metricNames.includes('Concept-Level Misconception Patterns'), true);
  assert.equal(metricNames.includes('Learning Progress Over Time'), true);
});
