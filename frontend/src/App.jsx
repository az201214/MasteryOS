import React, { useState, useEffect } from 'react';
import { Routes, Route, Link, useLocation, useNavigate } from 'react-router-dom';
import { HelpCircle } from 'lucide-react';
import { LearnerPage } from './pages/LearnerPage';
import { CreatorPage } from './pages/CreatorPage';
import { AdminPage } from './pages/AdminPage';
import { OnboardingGuide } from './components/OnboardingGuide';
import {
  createInitialGuideSession,
  finishOnboardingGuide,
  reopenOnboardingGuide,
  skipOnboardingGuide,
} from './components/onboardingState';

function getBrowserStorage() {
  if (typeof window === 'undefined') return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export default function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const [guideState, setGuideState] = useState(() =>
    createInitialGuideSession(getBrowserStorage())
  );
  const [isAiSettingsOpen, setIsAiSettingsOpen] = useState(false);
  const [geminiKey, setGeminiKey] = useState(() => {
    try { return window.sessionStorage.getItem('masteryos_gemini_api_key') || ''; }
    catch { return ''; }
  });
  const [keySaved, setKeySaved] = useState(false);

  useEffect(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = (input, init = {}) => {
      const url = typeof input === 'string' ? input : input?.url || '';
      const method = (init.method || 'GET').toUpperCase();
      let headers = init.headers || {};
      if (url.includes('/api/scenarios/') && method === 'POST') {
        let key = '';
        try { key = window.sessionStorage.getItem('masteryos_gemini_api_key') || ''; } catch {}
        if (key) headers = { ...headers, 'X-Gemini-API-Key': key };
      }
      return originalFetch(input, { ...init, headers });
    };
    return () => { window.fetch = originalFetch; };
  }, []);

  const saveGeminiKey = () => {
    try {
      const value = geminiKey.trim();
      if (value) window.sessionStorage.setItem('masteryos_gemini_api_key', value);
      else window.sessionStorage.removeItem('masteryos_gemini_api_key');
      setGeminiKey(value);
      setKeySaved(Boolean(value));
      setIsAiSettingsOpen(false);
    } catch {
      setKeySaved(false);
    }
  };

  const navLinks = [
    { path: '/', label: 'Learner Scenario', icon: '🎯' },
    { path: '/creator', label: 'Creator Studio', icon: '👩‍🏫' },
    { path: '/admin', label: 'Admin Governance', icon: '🛡️' },
  ];

  const handleOpenGuide = () => {
    setGuideState(reopenOnboardingGuide());
  };

  const handleSkipGuide = () => {
    setGuideState(skipOnboardingGuide(getBrowserStorage()));
  };

  const handleFinishGuide = () => {
    setGuideState(finishOnboardingGuide(getBrowserStorage()));
  };

  const handleStepChange = (nextIndex) => {
    setGuideState((prev) => ({ ...prev, stepIndex: nextIndex }));
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      {/* Navigation Header */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur-md sticky top-0 z-40 px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="text-2xl bg-gradient-to-r from-indigo-500 to-purple-500 p-2 rounded-xl text-white shadow-lg shadow-indigo-500/30">
            ⚡
          </span>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
              MasteryOS <span className="text-xs bg-indigo-500/20 text-indigo-400 px-2 py-0.5 rounded-full border border-indigo-500/30">MVP</span>
            </h1>
            <p className="text-xs text-slate-400">Grounded Socratic Tutoring & Evidence-Based Mastery</p>
          </div>
        </div>

        <nav className="flex flex-wrap items-center gap-1 bg-slate-800/60 p-1.5 rounded-xl border border-slate-700/60">
          {navLinks.map((link) => {
            const isActive = location.pathname === link.path;
            return (
              <Link
                key={link.path}
                to={link.path}
                className={`px-3 sm:px-4 py-2 rounded-lg text-xs sm:text-sm font-semibold transition-all flex items-center gap-2 ${
                  isActive
                    ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-700/40'
                }`}
              >
                <span>{link.icon}</span> {link.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2 sm:gap-3">
          <button
            type="button"
            onClick={() => setIsAiSettingsOpen(true)}
            className="text-xs font-semibold text-emerald-200 bg-emerald-600/15 hover:bg-emerald-600/25 border border-emerald-500/30 px-3 py-1.5 rounded-full transition-colors"
          >
            🔑 {geminiKey ? 'AI Key Set' : 'Add AI Key'}
          </button>

          <button
            type="button"
            onClick={handleOpenGuide}
            aria-label="Open MasteryOS Guide"
            className="text-xs font-semibold text-indigo-200 bg-indigo-600/20 hover:bg-indigo-600/35 border border-indigo-500/40 px-3 py-1.5 rounded-full flex items-center gap-1.5 transition-colors"
          >
            <HelpCircle className="w-3.5 h-3.5" /> Help / Guide
          </button>

          <span className="text-xs font-semibold text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-3 py-1.5 rounded-full flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" /> Telemetry Active
          </span>
        </div>
      </header>

      {/* Main View Routes */}
      <main className="flex-1 p-4 sm:p-6 max-w-7xl mx-auto w-full">
        <Routes>
          <Route path="/" element={<LearnerPage />} />
          <Route path="/creator" element={<CreatorPage />} />
          <Route path="/admin" element={<AdminPage />} />
        </Routes>
      </main>

      <OnboardingGuide
        isOpen={guideState.isOpen}
        stepIndex={guideState.stepIndex}
        onStepChange={handleStepChange}
        onSkip={handleSkipGuide}
        onFinish={handleFinishGuide}
        onNavigate={(path) => navigate(path)}
      />


      {isAiSettingsOpen && (
        <div className="fixed inset-0 z-[70] bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <section role="dialog" aria-modal="true" aria-labelledby="ai-settings-title" className="w-full max-w-lg rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
            <div className="flex items-start justify-between gap-4 mb-3">
              <div>
                <h2 id="ai-settings-title" className="text-lg font-bold text-white">Your Gemini API Key</h2>
                <p className="text-sm text-slate-400 mt-1">Use your own Google AI Studio key to enable AI diagnosis, tutoring, and reassessment.</p>
              </div>
              <button type="button" onClick={() => setIsAiSettingsOpen(false)} aria-label="Close" className="text-slate-400 hover:text-white text-xl">×</button>
            </div>
            <label htmlFor="gemini-api-key" className="block text-xs font-semibold text-slate-300 mb-2">Gemini API key</label>
            <input
              id="gemini-api-key"
              type="password"
              autoComplete="off"
              spellCheck="false"
              value={geminiKey}
              onChange={(e) => { setGeminiKey(e.target.value); setKeySaved(false); }}
              placeholder="Paste your Gemini API key"
              className="w-full rounded-xl bg-slate-950 border border-slate-700 px-4 py-3 text-sm text-white outline-none focus:border-indigo-500"
            />
            <p className="text-xs text-slate-500 mt-2">Kept in this browser tab's session storage. Sent over HTTPS only with AI requests. Never committed to the app or stored in the MasteryOS database. Clear it when finished on a shared device.</p>
            <div className="flex justify-between items-center gap-3 mt-5">
              <button type="button" onClick={() => { setGeminiKey(''); try { window.sessionStorage.removeItem('masteryos_gemini_api_key'); } catch {} setKeySaved(false); }} className="text-xs text-rose-300 hover:text-rose-200">Remove key</button>
              <div className="flex gap-2">
                <button type="button" onClick={() => setIsAiSettingsOpen(false)} className="px-4 py-2 rounded-lg text-sm text-slate-300 hover:bg-slate-800">Cancel</button>
                <button type="button" onClick={saveGeminiKey} className="px-4 py-2 rounded-lg text-sm font-semibold bg-indigo-600 hover:bg-indigo-500 text-white">Save key</button>
              </div>
            </div>
          </section>
        </div>
      )}

      {/* Footer */}
      <footer className="border-t border-slate-800 py-4 text-center text-xs text-slate-500">
        MasteryOS (built on AgisMastery by KumailQazi) | Google Gemini (google-genai) & SQLite
      </footer>
    </div>
  );
}
