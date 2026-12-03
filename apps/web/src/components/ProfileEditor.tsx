import { useEffect, useRef, useState } from "react";
import { Check, ArrowRight, ArrowLeft, X } from "lucide-react";
import { api, json } from "../api";
import type { Answer, Profile, Question, Questionnaire } from "../types";
import { Button, ErrorNotice, IconButton, Modal, Spinner } from "./ui";
import { EntryShell } from "./Entry";

export function ProfileEditor({
  profile,
  questionnaire,
  onClose,
  onSaved,
  onboard = false,
}: {
  profile: Profile;
  questionnaire: Questionnaire;
  onClose: () => void;
  onSaved: (profile: Profile) => void;
  onboard?: boolean;
}) {
  const [answers, setAnswers] = useState({ ...profile.answers }),
    [page, setPage] = useState(0),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const sectionHeading = useRef<HTMLHeadingElement>(null);
  const previousPage = useRef(page);
  useEffect(() => {
    if (previousPage.current !== page) {
      sectionHeading.current?.focus();
      sectionHeading.current?.scrollIntoView({ block: "nearest" });
      previousPage.current = page;
    }
  }, [page]);
  const sections = onboard
    ? questionnaire.sections.slice(page, page + 1)
    : questionnaire.sections;
  const update = (id: string, value: Answer) =>
    setAnswers((previous) => ({ ...previous, [id]: value }));
  const visible = (question: Question) =>
    !question.show_if ||
    (Array.isArray(answers[question.show_if.field])
      ? (answers[question.show_if.field] as string[]).includes(
          String(question.show_if.value),
        )
      : answers[question.show_if.field] === question.show_if.value);
  function validateSection() {
    const missing = sections
      .flatMap((section) => section.questions)
      .find((question) => {
        const value = answers[question.id];
        return (
          visible(question) &&
          question.required &&
          (value == null ||
            value === "" ||
            (Array.isArray(value) && value.length === 0))
        );
      });
    if (missing) {
      setError(`Choose an answer: ${missing.title}`);
      return false;
    }
    setError("");
    return true;
  }
  async function save() {
    setBusy(true);
    setError("");
    try {
      const next = await api<Profile>(
        "/profile",
        json("PATCH", { expected_version: profile.version, answers }),
      );
      onSaved(next);
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const content = (
    <div className="profile-editor">
      <div className="profile-meta">
        <span>PROFILE / V{profile.version}</span>
        {onboard && (
          <span>
            {page + 1} / {questionnaire.sections.length}
          </span>
        )}
      </div>
      {onboard && (
        <div
          className="entry-progress"
          aria-label={`Step ${page + 1} of ${questionnaire.sections.length}`}
        >
          {questionnaire.sections.map((section, index) => (
            <span
              key={section.id}
              className={
                index === page
                  ? "is-current"
                  : index < page
                    ? "is-complete"
                    : ""
              }
            />
          ))}
        </div>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!validateSection()) return;
          if (onboard && page < questionnaire.sections.length - 1)
            setPage(page + 1);
          else void save();
        }}
      >
        <div className="profile-sections">
          {sections.map((section) => (
            <section className="profile-section" key={section.id}>
              <h3 ref={onboard ? sectionHeading : undefined} tabIndex={-1}>
                {section.title}
              </h3>
              {section.questions.filter(visible).map((q) => (
                <fieldset className="question" key={q.id}>
                  <legend>
                    {q.title}
                    {q.required && (
                      <span className="required-dot" aria-label="Required">
                        {"\u00a0*"}
                      </span>
                    )}
                  </legend>
                  {q.type === "number" ? (
                    <input
                      type="number"
                      step="any"
                      min={0}
                      required={q.required}
                      aria-label={q.title}
                      value={answers[q.id] == null ? "" : String(answers[q.id])}
                      onChange={(e) =>
                        update(
                          q.id,
                          e.target.value === "" ? null : Number(e.target.value),
                        )
                      }
                    />
                  ) : (
                    <div
                      className={`choice-grid ${q.type === "multi" ? "choice-grid-multi" : ""}`}
                    >
                      {(q.type === "boolean"
                        ? [
                            { value: "true", label: "Yes" },
                            { value: "false", label: "No" },
                          ]
                        : (q.options ?? [])
                      ).map((option) => {
                        const selected =
                          q.type === "multi"
                            ? Array.isArray(answers[q.id]) &&
                              (answers[q.id] as string[]).includes(option.value)
                            : q.type === "boolean"
                              ? answers[q.id] === (option.value === "true")
                              : answers[q.id] === option.value;
                        return (
                          <button
                            key={option.value}
                            type="button"
                            className={`choice ${selected ? "selected" : ""}`}
                            aria-pressed={selected}
                            onClick={() => {
                              if (q.type === "multi") {
                                const current = Array.isArray(answers[q.id])
                                  ? (answers[q.id] as string[])
                                  : [];
                                update(
                                  q.id,
                                  selected
                                    ? current.filter((v) => v !== option.value)
                                    : [...current, option.value],
                                );
                              } else
                                update(
                                  q.id,
                                  q.type === "boolean"
                                    ? option.value === "true"
                                    : option.value,
                                );
                            }}
                          >
                            <span>{option.label}</span>
                            <span className="choice-check">
                              {selected && <Check size={13} />}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </fieldset>
              ))}
            </section>
          ))}
        </div>
        {error && <ErrorNotice error={error} />}
        <div className="modal-footer">
          {onboard && page > 0 && (
            <Button onClick={() => setPage(page - 1)}>
              <ArrowLeft size={15} />
              Back
            </Button>
          )}
          <span className="spacer" />
          {onboard && page < questionnaire.sections.length - 1 ? (
            <Button className="primary" type="submit">
              Continue
              <ArrowRight size={15} />
            </Button>
          ) : (
            <Button className="primary" type="submit" disabled={busy}>
              {busy ? <Spinner /> : <Check size={15} />}Save preferences
            </Button>
          )}
        </div>
      </form>
    </div>
  );
  if (onboard)
    return (
      <EntryShell
        variant="onboard"
        action={
          <IconButton
            className="entry-close"
            label="Close profile setup"
            onClick={onClose}
          >
            <X size={20} />
          </IconButton>
        }
      >
        <div className="entry-form-surface rd-surface rd-beam" data-spotlight>
          <div className="entry-eyebrow">YOUR WORKSPACE</div>
          <h1 className="entry-form-title">Your investment profile</h1>
          {content}
        </div>
      </EntryShell>
    );
  return (
    <Modal title="Investment preferences" onClose={onClose} wide>
      {content}
    </Modal>
  );
}
