import React, { useState } from 'react';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { Navbar } from './components/Navbar';
import { Sidebar } from './components/Sidebar';
import { Dashboard } from './pages/Dashboard';
import { MyVoices } from './pages/MyVoices';
import { CreateVoice } from './pages/CreateVoice';
import { TextToSpeech } from './pages/TextToSpeech';
import { VideoVoiceover } from './pages/VideoVoiceover';
import { AudioLibrary } from './pages/AudioLibrary';
import { VideoLibrary } from './pages/VideoLibrary';
import { UsageCredits } from './pages/UsageCredits';
import { Settings } from './pages/Settings';
import { Login } from './pages/Login';
import { Register } from './pages/Register';
import { ForgotPassword } from './pages/ForgotPassword';

const MainApp: React.FC = () => {
  const { user, loading } = useAuth();
  const [authView, setAuthView] = useState<'login' | 'register' | 'forgot'>('login');
  const [currentTab, setCurrentTab] = useState<string>('dashboard');
  const [navMeta, setNavMeta] = useState<any>(null);

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center text-slate-400">
        <div className="w-10 h-10 rounded-full border-2 border-brand-500 border-t-transparent animate-spin mb-4" />
        <span className="text-xs font-semibold tracking-wider uppercase font-mono">
          Loading VoiceVerse Studio...
        </span>
      </div>
    );
  }

  if (!user) {
    if (authView === 'register') {
      return <Register onSwitchToLogin={() => setAuthView('login')} />;
    }
    if (authView === 'forgot') {
      return <ForgotPassword onBackToLogin={() => setAuthView('login')} />;
    }
    return (
      <Login
        onSwitchToRegister={() => setAuthView('register')}
        onSwitchToForgot={() => setAuthView('forgot')}
      />
    );
  }

  const handleNavigate = (tab: string, meta?: any) => {
    setCurrentTab(tab);
    setNavMeta(meta || null);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      <Navbar />

      <div className="flex-1 flex overflow-hidden">
        <Sidebar currentTab={currentTab} onSelectTab={(t) => handleNavigate(t)} />

        <main className="flex-1 p-6 md:p-8 overflow-y-auto max-h-[calc(100vh-4rem)]">
          {currentTab === 'dashboard' && <Dashboard onNavigate={handleNavigate} />}
          {currentTab === 'voices' && <MyVoices onNavigate={handleNavigate} createdVoiceId={navMeta?.createdVoiceId} />}
          {currentTab === 'create-voice' && <CreateVoice onNavigate={handleNavigate} />}
          {currentTab === 'tts' && (
            <TextToSpeech
              onNavigate={handleNavigate}
              initialVoiceId={navMeta?.voiceId}
            />
          )}
          {currentTab === 'video' && (
            <VideoVoiceover
              key={navMeta?.projectId || 'new'}
              onNavigate={handleNavigate}
              initialVoiceId={navMeta?.voiceId}
              initialProjectId={navMeta?.projectId}
            />
          )}
          {currentTab === 'audio-library' && <AudioLibrary />}
          {currentTab === 'video-library' && <VideoLibrary onOpenProject={(id) => handleNavigate('video', { projectId: id })} />}
          {currentTab === 'credits' && <UsageCredits />}
          {currentTab === 'settings' && <Settings />}
        </main>
      </div>
    </div>
  );
};

export function App() {
  return (
    <AuthProvider>
      <MainApp />
    </AuthProvider>
  );
}

export default App;

