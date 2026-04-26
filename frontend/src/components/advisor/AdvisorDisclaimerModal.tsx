"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";

const LS_KEY = "advisor_disclaimer_accepted_at";

export function AdvisorDisclaimerModal() {
  const [open, setOpen] = useState(false);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    const accepted = localStorage.getItem(LS_KEY);
    if (!accepted) {
      setOpen(true);
    }
  }, []);

  const handleContinue = () => {
    localStorage.setItem(LS_KEY, new Date().toISOString());
    // TODO(backend): persist user.advisor_disclaimer_accepted_at via PATCH /api/profile
    setOpen(false);
  };

  return (
    <Dialog.Root open={open} onOpenChange={() => {}}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content
          className="fixed left-1/2 top-1/2 z-50 w-full max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-xl border bg-card p-6 shadow-xl focus:outline-none"
          onPointerDownOutside={(e) => e.preventDefault()}
          onEscapeKeyDown={(e) => e.preventDefault()}
        >
          <div className="flex items-start gap-3 mb-5">
            <AlertTriangle className="mt-0.5 h-6 w-6 shrink-0 text-yellow-500" />
            <Dialog.Title className="text-lg font-semibold leading-tight">
              Before you use the AI Advisor
            </Dialog.Title>
          </div>

          <div className="space-y-4 text-sm text-muted-foreground mb-6">
            <p>
              The AI Advisor uses a large language model (LLM) to answer
              questions about your retirement plan. LLMs can make mistakes,
              misinterpret data, or generate plausible-sounding but incorrect
              responses.
            </p>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-lg border border-green-500/20 bg-green-500/5 p-3">
                <p className="mb-2 flex items-center gap-1.5 font-medium text-green-600 dark:text-green-400">
                  <CheckCircle2 className="h-4 w-4" />
                  What it CAN do
                </p>
                <ul className="space-y-1 text-xs">
                  <li>• Explain simulation results</li>
                  <li>• Describe withdrawal strategies</li>
                  <li>• Summarize risk factors</li>
                  <li>• Answer general retirement questions</li>
                </ul>
              </div>
              <div className="rounded-lg border border-red-500/20 bg-red-500/5 p-3">
                <p className="mb-2 flex items-center gap-1.5 font-medium text-red-600 dark:text-red-400">
                  <XCircle className="h-4 w-4" />
                  What it CANNOT do
                </p>
                <ul className="space-y-1 text-xs">
                  <li>• Provide financial advice</li>
                  <li>• Provide tax guidance</li>
                  <li>• Provide legal counsel</li>
                  <li>• Guarantee accuracy of numbers</li>
                </ul>
              </div>
            </div>

            <p className="text-xs">
              Always verify important figures in the Simulation results and
              consult a licensed financial advisor, tax professional, or
              attorney before making decisions.
            </p>
          </div>

          <label className="flex cursor-pointer items-start gap-3 rounded-lg border p-3 mb-5 hover:bg-muted/50 transition-colors">
            <input
              type="checkbox"
              checked={checked}
              onChange={(e) => setChecked(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-primary"
            />
            <span className="text-sm font-medium">
              I understand this is not financial, tax, or legal advice
            </span>
          </label>

          <Button
            className="w-full"
            disabled={!checked}
            onClick={handleContinue}
          >
            Continue to AI Advisor
          </Button>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
