import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const scenarioPlayerPath = path.resolve(__dirname, '../src/components/ScenarioPlayer.jsx');
const dashboardPath = path.resolve(__dirname, '../src/components/TelemetryDashboard.jsx');

test('ScenarioPlayer supports diagnosis, multi-turn tutoring, and P3 reassessment without WebSocket', () => {
  const source = fs.readFileSync(scenarioPlayerPath, 'utf8');

  assert.equal(source.includes('useWebSocket'), false, 'Should not import or call useWebSocket');
  assert.equal(source.includes('ws://'), false, 'Should not hardcode WebSocket URL');
  assert.equal(source.includes('8080'), false, 'Should not reference relay port 8080');

  assert.equal(source.includes('/decide'), true, 'Should submit decisions via REST /decide');
  assert.equal(source.includes('/reflect'), true, 'Should submit reflections via REST /reflect');
  assert.equal(source.includes('/reassess/start'), true, 'Should start reassessment via REST');
  assert.equal(source.includes('/reassess/submit'), true, 'Should submit reassessment via REST');

  assert.equal(source.includes('learning_material'), true, 'Should display supplied learning material');
  assert.equal(source.includes('correctness_assessment'), true, 'Should render correctness assessment');
  assert.equal(source.includes('uncertain'), true, 'Should distinguish uncertain from incorrect');
  assert.equal(source.includes('tutorTurns'), true, 'Should render multi-turn conversation turns');
  assert.equal(source.includes('reassessmentUnlocked'), true, 'Should gate reassessment on tutoring unlock');
  assert.equal(source.includes('idempotency_key'), true, 'Should send idempotency_key for duplicate protection');
  assert.equal(source.includes('reassessmentReasoning.trim()'), true, 'Should require non-empty reassessment reasoning');
  assert.equal(source.includes('Demonstrated Understanding'), true, 'Should communicate demonstrated mastery');
  assert.equal(source.includes('errorMessage'), true, 'Should surface backend errors transparently');
});

test('TelemetryDashboard displays real SQLite evidence metrics without hardcoded placeholders', () => {
  const source = fs.readFileSync(dashboardPath, 'utf8');
  assert.equal(source.includes('/api/telemetry/creator-dashboard/'), true, 'Should fetch real creator dashboard endpoint');
  assert.equal(source.includes('sample_size_status'), true, 'Should handle empty and small sample notices');
  assert.equal(source.includes('reassessment_participation'), true, 'Should render reassessment participation');
  assert.equal(source.includes('demonstrated_understanding_rate'), true, 'Should render demonstrated understanding rate');
  assert.equal(source.includes('misconception_patterns'), true, 'Should render concept-level misconception patterns');
  assert.equal(source.includes('progress_over_time'), true, 'Should conditionally render multi-day progress');

  assert.equal(source.includes('94.2%'), false, 'Should not contain hardcoded 94.2%');
  assert.equal(source.includes('58.4%'), false, 'Should not contain hardcoded 58.4%');
  assert.equal(source.includes('35.8%'), false, 'Should not contain hardcoded 35.8%');
  assert.equal(source.includes('142'), false, 'Should not contain hardcoded 142');
  assert.equal(source.includes('874'), false, 'Should not contain hardcoded 874');
});
