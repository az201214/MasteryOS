import React, { useState } from 'react';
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

      {/* Footer */}
      <footer className="border-t border-slate-800 py-4 text-center text-xs text-slate-500">
        MasteryOS (built on AgisMastery by KumailQazi) | Google Gemini (google-genai) & SQLite
      </footer>
    </div>
  );
}
