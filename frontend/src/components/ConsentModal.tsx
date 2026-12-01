import React, { useState } from 'react';
import { ShieldAlert, Check, X, FileText } from 'lucide-react';

interface ConsentModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: (declarationText: string, verificationPhrase: string) => void;
  voiceName: string;
}

export const ConsentModal: React.FC<ConsentModalProps> = ({
  isOpen,
  onClose,
  onConfirm,
  voiceName,
}) => {
  const [ownsVoice, setOwnsVoice] = useState(false);
  const [noImpersonation, setNoImpersonation] = useState(false);
  const [agreedTerms, setAgreedTerms] = useState(false);
  const [verificationPhrase, setVerificationPhrase] = useState('');

  if (!isOpen) return null;

  const defaultPhrase = `I hereby authorize VoiceVerse AI to clone and synthesize my voice for profile "${voiceName}".`;

  const isValid = ownsVoice && noImpersonation && agreedTerms;

  const handleConfirm = () => {
    if (!isValid) return;
    const declaration = `I declare under penalty of perjury that I own this voice or possess explicit legal authorization to create an AI voice profile for '${voiceName}'. I prohibit unauthorized impersonation and adhere to safety standards.`;
    onConfirm(declaration, verificationPhrase || defaultPhrase);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm animate-fadeIn">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-lg w-full p-6 shadow-2xl relative">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-slate-400 hover:text-slate-200 transition"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-3 mb-4">
          <div className="p-2.5 rounded-xl bg-brand-500/10 border border-brand-500/20 text-brand-400">
            <ShieldAlert className="w-6 h-6" />
          </div>
          <div>
            <h3 className="text-lg font-bold text-slate-100">Voice Ownership & Consent</h3>
            <p className="text-xs text-slate-400">Mandatory verification to prevent unauthorized cloning</p>
          </div>
        </div>

        <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-4 mb-4 text-xs text-slate-300 leading-relaxed space-y-2">
          <p>
            VoiceVerse AI strictly enforces responsible AI principles. You must either own this voice or possess unambiguous written consent from the voice owner.
          </p>
          <p className="text-amber-400 font-medium">
            Cloning celebrities, public figures, or third parties without explicit authorization is strictly prohibited and subject to account suspension.
          </p>
        </div>

        {/* Verification phrase */}
        <div className="mb-4">
          <label className="block text-xs font-semibold text-slate-300 mb-1.5 flex items-center gap-1.5">
            <FileText className="w-3.5 h-3.5 text-brand-400" />
            Verification Statement (Spoken or Written)
          </label>
          <input
            type="text"
            value={verificationPhrase || defaultPhrase}
            onChange={(e) => setVerificationPhrase(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-slate-200 focus:outline-none focus:border-brand-500 transition"
          />
        </div>

        {/* Declarations */}
        <div className="space-y-3 mb-6">
          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={ownsVoice}
              onChange={(e) => setOwnsVoice(e.target.checked)}
              className="mt-0.5 rounded border-slate-700 bg-slate-950 text-brand-500 focus:ring-brand-500/20"
            />
            <span className="text-xs text-slate-300">
              I certify that I am the owner of this voice or have explicit written permission from the owner.
            </span>
          </label>

          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={noImpersonation}
              onChange={(e) => setNoImpersonation(e.target.checked)}
              className="mt-0.5 rounded border-slate-700 bg-slate-950 text-brand-500 focus:ring-brand-500/20"
            />
            <span className="text-xs text-slate-300">
              I will not use this voice clone for fraudulent, deceptive, or defamatory impersonation.
            </span>
          </label>

          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={agreedTerms}
              onChange={(e) => setAgreedTerms(e.target.checked)}
              className="mt-0.5 rounded border-slate-700 bg-slate-950 text-brand-500 focus:ring-brand-500/20"
            />
            <span className="text-xs text-slate-300">
              I agree to the Voice Cloning Terms of Service and acknowledge that my voice profile is private by default.
            </span>
          </label>
        </div>

        {/* Action buttons */}
        <div className="flex items-center justify-end gap-3">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-300 transition"
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            disabled={!isValid}
            className={`flex items-center gap-1.5 px-5 py-2.5 rounded-xl text-xs font-bold transition shadow-lg ${
              isValid
                ? 'bg-brand-600 hover:bg-brand-500 text-white shadow-brand-600/30 cursor-pointer'
                : 'bg-slate-800 text-slate-500 cursor-not-allowed shadow-none'
            }`}
          >
            <Check className="w-4 h-4" />
            Accept & Clone Voice
          </button>
        </div>
      </div>
    </div>
  );
};

