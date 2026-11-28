"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { DraftCard } from "./DraftCard";
import { MicButton } from "./MicButton";
import { api } from "@/lib/api";
import { parseApi, toTaskCreate, type Clarification, type DraftTask, type Locale, type ParseResult } from "@/lib/parse";
import type { Contact, Language, Task } from "@/lib/types";
import { transcribe, useRecorder, VoiceError } from "@/lib/voice";
import styles from "./ParseSheet.module.css";

interface Props {
  contacts: Contact[];
  onClose: () => void;
  onSaved: (tasks: Task[]) => void;
  /** "Pay the vegetable vendor": open the saved payment for that contact, if there is one. */
  onPayRequest?: (contactId: number) => Promise<boolean>;
  /** A transcript from voice capture; shown editable before parsing. */
  initialText?: string;
  sttConfidence?: number;
}

const EXAMPLES: { label: string; text: string }[] = [
  { label: "Hinglish", text: "Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 rupaye dene hain" },
  { label: "Punjabi", text: "Ajj sabji wale nu 350 te Gurpreet nu panj sau rupaye dene ne" },
  { label: "Two Rahuls", text: "Rahul ko 500 bhejne hain" },
  { label: "English", text: "Pay the milkman 120 today and 4500 to Sunita on 1st" },
];

const LANG_LABEL: Record<Language, string> = { en: "English", hi: "Hindi", pa: "Punjabi", hinglish: "Hinglish" };

const CORRECTION_HINT: Record<Locale, string> = {
  en: "e.g. “make the salon payment 900, not 800”",
  hi_latn: "jaise “salon wala 800 nahi 900”",
  hi_deva: "जैसे “सैलून वाला 800 नहीं 900”",
  pa_latn: "jive “salon wali 800 nahi 900”",
  pa_guru: "ਜਿਵੇਂ “ਸੈਲੂਨ ਵਾਲੀ 800 ਨਹੀਂ 900”",
};

export function ParseSheet({ contacts, onClose, onSaved, onPayRequest, initialText = "", sttConfidence }: Props) {
  const [text, setText] = useState(initialText);
  const [drafts, setDrafts] = useState<DraftTask[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [questions, setQuestions] = useState<Clarification[]>([]);
  const [locale, setLocale] = useState<Locale>("en");
  const [language, setLanguage] = useState<Language | null>(null);
  const [followUp, setFollowUp] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string[]>([]);
  const [heardDemo, setHeardDemo] = useState(false);
  const target = useRef<"main" | "followUp">("main");
  const input = useRef<HTMLTextAreaElement>(null);
  const reviewing = drafts.length > 0 || message !== null;

  const mic = useRecorder(
    async (audio) => {
      try {
        const t = await transcribe(audio);
        setHeardDemo(t.demo);
        if (target.current === "main") {
          setText(t.text);
          await run(t.text, "auto");
        } else {
          setFollowUp(t.text);
          if (await run(t.text)) setFollowUp("");
        }
      } catch (e) {
        // Drafts stay; the user can speak again or type.
        setError(e instanceof VoiceError ? e.message : "Something went wrong. Your drafts are still here.");
      } finally {
        mic.settle();
      }
    },
    (msg) => setError(msg),
  );
  const listen = (where: "main" | "followUp") => {
    target.current = where;
    setError(null);
    mic.start();
  };
  const micBusy = mic.state !== "idle";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  useEffect(() => {
    if (!flash.length) return;
    const t = setTimeout(() => setFlash([]), 1600);
    return () => clearTimeout(t);
  }, [flash]);

  const apply = useCallback((r: ParseResult) => {
    setDrafts(r.tasks);
    setMessage(r.message);
    setQuestions(r.clarifications.filter((q) => q.kind !== "info"));
    setLocale(r.locale);
    setLanguage(r.language);
    setFlash([...r.new_task_ids, ...r.changed_task_ids]);
  }, []);

  async function run(utterance: string, mode: "auto" | "new" = "auto", confidence?: number) {
    setBusy(true);
    setError(null);
    try {
      const r = await parseApi.parse(utterance, drafts, { mode, stt_confidence: confidence });
      if (r.intent === "pay_request" && r.pay_target && drafts.length === 0 && onPayRequest) {
        if (await onPayRequest(r.pay_target.contact_id)) return true;
      }
      apply(r);
      return true;
    } catch (e) {
      // Drafts stay exactly as they were.
      setError(e instanceof Error ? e.message : "Something went wrong. Your drafts are still here.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function understand(e?: React.FormEvent) {
    e?.preventDefault();
    if (!text.trim()) {
      setError("Type or say what you need to pay.");
      return;
    }
    await run(text, "auto", sttConfidence);
  }

  async function sendFollowUp(e: React.FormEvent) {
    e.preventDefault();
    if (!followUp.trim()) return;
    if (await run(followUp)) setFollowUp("");
  }

  async function edit(d: DraftTask, revalidate: boolean) {
    setDrafts((ds) => ds.map((x) => (x.draft_id === d.draft_id ? d : x)));
    if (!revalidate) return;
    try {
      const r = await parseApi.refresh(d, locale);
      setDrafts((ds) => ds.map((x) => (x.draft_id === d.draft_id ? r.task : x)));
      setQuestions((qs) => [...qs.filter((q) => q.draft_id !== d.draft_id), ...r.clarifications.filter((q) => q.kind !== "info")]);
    } catch {
      /* keep the local edit; status is re-derived on save anyway */
    }
  }

  async function pick(d: DraftTask, contactId: number) {
    try {
      const r = await parseApi.select(d, contactId, locale);
      setDrafts((ds) => ds.map((x) => (x.draft_id === d.draft_id ? r.task : x)));
      setQuestions((qs) => qs.filter((q) => q.draft_id !== d.draft_id));
      setMessage(r.message);
      setFlash([d.draft_id]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not link that contact.");
    }
  }

  function remove(d: DraftTask) {
    setDrafts((ds) => ds.filter((x) => x.draft_id !== d.draft_id));
    setQuestions((qs) => qs.filter((q) => q.draft_id !== d.draft_id));
  }

  async function saveAll() {
    if (!drafts.length) return;
    setBusy(true);
    setError(null);
    try {
      const saved = await api.createMany(drafts.map(toTaskCreate));
      onSaved(saved);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save. Your drafts are still here.");
    } finally {
      setBusy(false);
    }
  }

  const pendingChoices = drafts.filter((d) => d.contact_id == null && d.candidates.length > 0).length;

  return (
    <div className="overlay" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`sheet ${styles.sheet}`} role="dialog" aria-modal="true" aria-labelledby="parse-title">
        <h2 id="parse-title">{reviewing ? "Check your payments" : "Say or type your payments"}</h2>

        {!reviewing ? (
          <div className={styles.micArea}>
            <MicButton
              state={target.current === "main" ? mic.state : "idle"}
              level={mic.level}
              onStart={() => listen("main")}
              onStop={mic.stop}
              disabled={busy}
            />
            <p className="muted">Say several payments in one go, in Hindi, English, Punjabi or Hinglish. Or type below.</p>
          </div>
        ) : null}

        <form onSubmit={understand} className={styles.compose}>
          <label className={styles.field}>
            <span className={styles.labelRow}>
              {reviewing ? "What you said" : "You can name several payments in one sentence"}
              <span className={styles.chips}>
                {heardDemo ? (
                  <span className="chip chip-mock" title="No speech key is set, so demo transcripts stand in for speech-to-text">
                    Demo transcript
                  </span>
                ) : null}
                {language ? <span className="chip chip-info">{LANG_LABEL[language]}</span> : null}
              </span>
            </span>
            <textarea
              ref={input}
              rows={reviewing ? 2 : 3}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 dene hain"
              lang="hi-Latn"
            />
          </label>
          {!reviewing ? (
            <div className={styles.examples} aria-label="Examples">
              {EXAMPLES.map((ex) => (
                <button key={ex.label} type="button" className={`chip chip-muted ${styles.example}`} onClick={() => setText(ex.text)}>
                  {ex.label}
                </button>
              ))}
            </div>
          ) : null}
          <button type="submit" className={`btn ${reviewing ? "btn-secondary" : "btn-primary"}`} disabled={busy || micBusy}>
            {busy && !reviewing ? "Understanding…" : reviewing ? "Read it again" : "Understand"}
          </button>
        </form>

        {message ? (
          <div className={styles.reply} role="status" aria-live="polite">
            <span aria-hidden className={styles.replyIcon}>
              🗣️
            </span>
            <p>{message}</p>
          </div>
        ) : null}
        {questions.length > 1 ? (
          <ul className={styles.questions}>
            {questions.slice(1).map((q, i) => (
              <li key={i}>{q.question}</li>
            ))}
          </ul>
        ) : null}

        {error ? (
          <p className="form-error" role="alert">
            {error}
          </p>
        ) : null}

        {drafts.length ? (
          <section className={styles.drafts} aria-label="Payments to review">
            {drafts.map((d, i) => (
              <DraftCard
                key={d.draft_id}
                draft={d}
                index={i}
                contacts={contacts}
                highlighted={flash.includes(d.draft_id)}
                onEdit={edit}
                onPick={pick}
                onRemove={remove}
              />
            ))}
          </section>
        ) : null}

        {reviewing ? (
          <form onSubmit={sendFollowUp} className={styles.followUp}>
            <label className={styles.field}>
              <span>Add more, answer, or correct</span>
              <input value={followUp} onChange={(e) => setFollowUp(e.target.value)} placeholder={CORRECTION_HINT[locale]} />
            </label>
            <MicButton
              size="small"
              state={target.current === "followUp" ? mic.state : "idle"}
              level={mic.level}
              onStart={() => listen("followUp")}
              onStop={mic.stop}
              disabled={busy || (micBusy && target.current !== "followUp")}
            />
            <button type="submit" className="btn btn-secondary" disabled={busy || micBusy || !followUp.trim()}>
              {busy ? "…" : "Send"}
            </button>
          </form>
        ) : null}

        <p className="muted">Nothing is paid here. You will review each payment again before it opens your UPI app.</p>

        <div className="sheet-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          {drafts.length ? (
            <button type="button" className="btn btn-primary" onClick={saveAll} disabled={busy}>
              {busy ? "Saving…" : `Save ${drafts.length === 1 ? "payment" : `${drafts.length} payments`}`}
            </button>
          ) : null}
        </div>
        {pendingChoices ? (
          <p className={`muted ${styles.center}`}>
            {pendingChoices === 1 ? "One payment still needs" : `${pendingChoices} payments still need`} a contact. You can save now and choose later.
          </p>
        ) : null}
      </div>
    </div>
  );
}
