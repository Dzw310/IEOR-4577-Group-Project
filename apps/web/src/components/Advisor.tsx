import {
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type PointerEvent,
} from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ArrowUp,
  ChevronDown,
  ChevronUp,
  Plus,
  Mic,
  X,
  Square,
  Check,
  Paperclip,
  AudioLines,
  Sparkles,
  ArrowDown,
} from "lucide-react";
import { api } from "../api";
import type { Activity, ContextItem, Message, Upload } from "../types";
import { Button, IconButton, Spinner, dateLabel, visibleDataSource } from "./ui";

interface Props {
  messages: Message[];
  stream: string;
  runId: string | null;
  runStatus: string;
  activities: Activity[];
  suggestion: string;
  contexts: ContextItem[];
  onRemoveContext: (index: number) => void;
  onSend: (question: string, uploads: Upload[]) => Promise<void>;
  onCancel: () => void;
  error: string;
  connection: string;
  capabilities: { dictation: boolean; uploads: boolean };
  open: boolean;
  onToggle: () => void;
  dropActive: boolean;
  onMessageContext: (event: MouseEvent, message: Message) => void;
  onImageDrag: (event: PointerEvent, message: Message) => void;
  suppressImageClick: () => boolean;
}
export function Advisor(props: Props) {
  const { messages, stream, runId, activities, contexts, suggestion } = props;
  const [draft, setDraft] = useState(""),
    [uploads, setUploads] = useState<Upload[]>([]),
    [uploading, setUploading] = useState(false),
    [inputError, setInputError] = useState(""),
    [dismissed, setDismissed] = useState(""),
    [recording, setRecording] = useState(false),
    [transcribing, setTranscribing] = useState(false),
    [seconds, setSeconds] = useState(0),
    [sending, setSending] = useState(false),
    [pinned, setPinned] = useState(true);
  const textarea = useRef<HTMLTextAreaElement>(null),
    fileInput = useRef<HTMLInputElement>(null),
    scroll = useRef<HTMLDivElement>(null),
    recorder = useRef<MediaRecorder | null>(null),
    media = useRef<MediaStream | null>(null),
    cancelRecording = useRef(false);
  const working = !!runId,
    ghost = !draft && suggestion !== dismissed ? suggestion : "";
  useEffect(() => {
    if (textarea.current) {
      textarea.current.style.height = "0px";
      textarea.current.style.height = `${Math.min(160, Math.max(34, textarea.current.scrollHeight))}px`;
    }
  }, [draft]);
  useEffect(() => {
    if (pinned && scroll.current)
      scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [messages, stream, activities, pinned]);
  useEffect(() => {
    if (!recording) return;
    const t = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [recording]);
  useEffect(
    () => () => {
      cancelRecording.current = true;
      recorder.current?.state === "recording" && recorder.current.stop();
      media.current?.getTracks().forEach((t) => t.stop());
    },
    [],
  );
  async function send() {
    if (!draft.trim() || working || sending || uploading) return;
    setSending(true);
    setInputError("");
    try {
      await props.onSend(draft.trim(), uploads);
      setDraft("");
      setUploads([]);
      setPinned(true);
    } catch (e) {
      setInputError((e as Error).message);
    } finally {
      setSending(false);
    }
  }
  async function attach(files: FileList | null) {
    if (!files) return;
    setInputError("");
    if (uploads.length + files.length > 4) {
      setInputError("Attach up to 4 images.");
      return;
    }
    if (!props.capabilities.uploads) {
      setInputError("Image uploads are unavailable.");
      return;
    }
    setUploading(true);
    try {
      const next: Upload[] = [];
      for (const file of Array.from(files)) {
        if (!["image/png", "image/jpeg", "image/webp"].includes(file.type))
          throw Error("Choose a PNG, JPEG or WebP image.");
        if (file.size > 5 * 1024 * 1024)
          throw Error("Images must be smaller than 5 MB.");
        const form = new FormData();
        form.append("file", file);
        next.push(
          await api<Upload>("/uploads", { method: "POST", body: form }),
        );
      }
      setUploads((current) => [...current, ...next]);
    } catch (e) {
      setInputError((e as Error).message);
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }
  async function dictate() {
    setInputError("");
    if (!props.capabilities.dictation) {
      setInputError("Dictation is unavailable.");
      return;
    }
    if (
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setInputError("Audio recording is unavailable in this browser.");
      return;
    }
    try {
      const input = await navigator.mediaDevices.getUserMedia({ audio: true });
      media.current = input;
      const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/webm"].find(
        (t) => MediaRecorder.isTypeSupported(t),
      );
      const active = new MediaRecorder(
          input,
          mime ? { mimeType: mime } : undefined,
        ),
        chunks: Blob[] = [];
      recorder.current = active;
      cancelRecording.current = false;
      setSeconds(0);
      active.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      active.onerror = () => {
        setInputError("Recording failed.");
        setRecording(false);
        input.getTracks().forEach((t) => t.stop());
      };
      active.onstop = async () => {
        input.getTracks().forEach((t) => t.stop());
        setRecording(false);
        if (cancelRecording.current) return;
        setTranscribing(true);
        try {
          const form = new FormData();
          const type = active.mimeType || "audio/webm";
          form.append(
            "file",
            new Blob(chunks, { type }),
            type.includes("mp4") ? "dictation.m4a" : "dictation.webm",
          );
          const result = await api<{ text: string }>("/transcribe", {
            method: "POST",
            body: form,
          });
          setDraft(
            (current) => `${current}${current ? " " : ""}${result.text}`,
          );
          textarea.current?.focus();
        } catch (e) {
          setInputError((e as Error).message);
        } finally {
          setTranscribing(false);
        }
      };
      active.start();
      setRecording(true);
    } catch (e) {
      setInputError(
        (e as DOMException).name === "NotAllowedError"
          ? "Microphone access denied."
          : "Microphone unavailable.",
      );
    }
  }
  function stopVoice(cancel: boolean) {
    cancelRecording.current = cancel;
    recorder.current?.stop();
  }
  const activeAgents = Array.from(
    new Map(
      activities.filter((a) => !a.tool).map((a) => [a.agent, a]),
    ).values(),
  );
  return (
    <aside
      className={`advisor ${props.open ? "advisor-open" : ""} ${props.dropActive ? "advisor-drop" : ""}`}
      data-chat-drop="true"
      aria-label="Portfolio advisor"
    >
      <div className="advisor-header">
        <div>
          <Sparkles size={18} />
          <h2>Advisor</h2>
        </div>
        <div className="advisor-header-actions">
          <span
            className={`connection-dot ${props.connection === "reconnecting" ? "warning" : ""}`}
            aria-label={
              props.connection === "reconnecting" ? "Reconnecting" : "Connected"
            }
          />
          <IconButton
            className="mobile-only"
            label="Close advisor"
            onClick={props.onToggle}
          >
            <X size={18} />
          </IconButton>
        </div>
      </div>
      <div
        className="advisor-conversation"
        ref={scroll}
        onScroll={() => {
          const s = scroll.current;
          if (s) setPinned(s.scrollHeight - s.scrollTop - s.clientHeight < 72);
        }}
      >
        {!messages.length && !stream && (
          <div className="advisor-empty">
            <span className="advisor-orbit">
              <Sparkles size={22} />
            </span>
          </div>
        )}
        {messages.map((message) => (
          <div
            key={message.id}
            className={`message message-${message.role}`}
            data-content-kind="selection"
            data-content-id={message.id}
            onContextMenu={(event) => props.onMessageContext(event, message)}
            onPointerDown={(event) => {
              if ((event.target as HTMLElement).closest("img"))
                props.onImageDrag(event, message);
            }}
            onClick={(event) => {
              if (
                (event.target as HTMLElement).closest("img") &&
                props.suppressImageClick()
              )
                event.preventDefault();
            }}
          >
            <div className="message-role">
              {message.role === "assistant" ? (
                <>
                  <Sparkles size={12} />
                  RISK DESK
                </>
              ) : (
                "YOU"
              )}
            </div>
            {message.attachment_ids?.length ? (
              <div className="message-images">
                {message.attachment_ids.map((id) => (
                  <a
                    href={`/api/uploads/${encodeURIComponent(id)}`}
                    target="_blank"
                    rel="noreferrer"
                    key={id}
                  >
                    <img
                      src={`/api/uploads/${encodeURIComponent(id)}`}
                      alt="Attached portfolio image"
                      loading="lazy"
                      draggable={false}
                    />
                  </a>
                ))}
              </div>
            ) : null}
            <Markdown text={message.content} />
          </div>
        ))}
        {(working || activities.length > 0) && (
          <details className="activity-panel" open={working}>
            <summary>
              <span
                className="agent-dot"
                data-status={working ? "working" : props.runStatus}
              />
              <span>
                {working
                  ? "Analysis in progress"
                  : props.runStatus === "failed"
                    ? "Analysis interrupted"
                    : props.runStatus === "cancelled"
                      ? "Analysis stopped"
                      : "Analysis activity"}
              </span>
              <ChevronDown size={14} />
            </summary>
            <div className="activity-content">
              {activeAgents.map((a) => (
                <div className="agent-row" key={a.agent}>
                  <span className="agent-dot" data-status={a.status} />
                  <div>
                    <strong>{a.agent}</strong>
                    <span>{a.activity}</span>
                  </div>
                </div>
              ))}
              {activities
                .filter((a) => a.tool)
                .map((a) => (
                  <details className="tool-event" key={a.id}>
                    <summary>
                      <span className="agent-dot" data-status={a.status} />
                      <span>{a.tool}</span>
                      <span className="tool-source">
                        {a.status === "working"
                          ? "Running"
                          : a.status === "failed"
                            ? "Failed"
                            : a.delivery_source === "stale_snapshot"
                              ? "Snapshot"
                              : a.cache_hit ||
                                  ["cache", "library_cache"].includes(
                                    a.delivery_source ?? "",
                                  )
                                ? "Cached"
                                : a.upstream_succeeded
                                  ? "Live"
                                  : (visibleDataSource(a.source) ?? a.status)}
                      </span>
                    </summary>
                    <div className="tool-detail">
                      {a.arguments !== undefined && (
                        <pre>{JSON.stringify(a.arguments, null, 2)}</pre>
                      )}
                      {a.data_as_of && <span>{dateLabel(a.data_as_of)}</span>}
                      {a.elapsed_ms !== undefined && (
                        <span>{a.elapsed_ms} ms</span>
                      )}
                      {a.error && <span className="error-text">{a.error}</span>}
                    </div>
                  </details>
                ))}
            </div>
          </details>
        )}
        {stream && (
          <div
            className="message message-assistant"
            data-content-kind="selection"
            data-content-id={`run:${runId ?? "last"}`}
          >
            <div className="message-role">
              <Sparkles size={12} />
              RISK DESK
            </div>
            <Markdown text={stream} />
            {working && <span className="stream-caret" />}
          </div>
        )}
        {props.error && (
          <div className="chat-error" role="alert">
            {props.error}
          </div>
        )}
        {props.connection === "reconnecting" && working && (
          <div className="chat-status" role="status">
            Reconnecting…
          </div>
        )}
      </div>
      {!pinned && (
        <IconButton
          className="jump-latest"
          label="Jump to latest message"
          onClick={() => {
            setPinned(true);
            scroll.current?.scrollTo({
              top: scroll.current.scrollHeight,
              behavior: "smooth",
            });
          }}
        >
          <ArrowDown size={17} />
        </IconButton>
      )}
      <div className="advisor-bottom">
        {props.dropActive && (
          <div className="drop-indicator">Add to conversation</div>
        )}
        <div className={`composer ${recording ? "is-recording" : ""}`}>
          {(contexts.length > 0 || uploads.length > 0) && (
            <div className="composer-references">
              {contexts.map((item, index) => (
                <span
                  className="context-chip"
                  key={`${item.ref.kind}-${item.ref.id}-${index}`}
                >
                  <Paperclip size={12} />
                  <span>{item.label}</span>
                  <IconButton
                    label={`Remove ${item.label} reference`}
                    onClick={() => props.onRemoveContext(index)}
                  >
                    <X size={12} />
                  </IconButton>
                </span>
              ))}
              {uploads.map((upload) => (
                <span className="upload-thumb" key={upload.id}>
                  <img src={upload.url} alt={upload.name} />
                  <IconButton
                    label={`Remove ${upload.name}`}
                    onClick={() =>
                      setUploads(uploads.filter((u) => u.id !== upload.id))
                    }
                  >
                    <X size={12} />
                  </IconButton>
                </span>
              ))}
            </div>
          )}
          {recording ? (
            <div className="recording-body">
              <div className="recording-status">
                <span className="recording-dot" />
                Recording
                <time>
                  {Math.floor(seconds / 60)}:
                  {String(seconds % 60).padStart(2, "0")}
                </time>
              </div>
              <div className="recording-controls">
                <IconButton
                  label="Discard recording"
                  onClick={() => stopVoice(true)}
                >
                  <X size={19} />
                </IconButton>
                <AudioLines size={30} />
                <IconButton
                  label="Transcribe recording"
                  className="send-button"
                  onClick={() => stopVoice(false)}
                >
                  <Check size={19} />
                </IconButton>
              </div>
            </div>
          ) : (
            <>
              <div className="composer-input">
                {ghost && (
                  <span className="ghost-question" aria-hidden="true">
                    {ghost}
                  </span>
                )}
                <textarea
                  ref={textarea}
                  aria-label="Message the advisor"
                  rows={1}
                  maxLength={12000}
                  placeholder={ghost ? "" : "Ask anything"}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.nativeEvent.isComposing) return;
                    if (
                      e.key === "Tab" &&
                      !e.shiftKey &&
                      !e.ctrlKey &&
                      !e.altKey &&
                      !e.metaKey &&
                      ghost
                    ) {
                      e.preventDefault();
                      setDraft(ghost);
                    } else if (e.key === "Escape") {
                      setDismissed(suggestion);
                    } else if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      void send();
                    }
                  }}
                />
              </div>
              <div className="composer-controls">
                <IconButton
                  label="Attach image"
                  disabled={uploading || working}
                  onClick={() => fileInput.current?.click()}
                >
                  {uploading ? <Spinner /> : <Plus size={21} />}
                </IconButton>
                <input
                  className="sr-only"
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  multiple
                  ref={fileInput}
                  tabIndex={-1}
                  onChange={(e) => void attach(e.target.files)}
                />
                <span className="spacer" />
                {transcribing ? (
                  <span className="transcribing">
                    <Spinner />
                    Transcribing
                  </span>
                ) : (
                  <IconButton
                    label="Start dictation"
                    disabled={working}
                    onClick={() => void dictate()}
                  >
                    <Mic size={19} />
                  </IconButton>
                )}
                {working ? (
                  <IconButton
                    className="send-button"
                    label="Stop analysis"
                    onClick={props.onCancel}
                  >
                    <Square size={15} fill="currentColor" />
                  </IconButton>
                ) : (
                  <IconButton
                    className="send-button"
                    label="Send message"
                    disabled={
                      !draft.trim() || sending || uploading || transcribing
                    }
                    onClick={() => void send()}
                  >
                    {sending ? <Spinner /> : <ArrowUp size={21} />}
                  </IconButton>
                )}
              </div>
            </>
          )}
        </div>
        {inputError && (
          <div className="composer-error" role="alert">
            {inputError}
          </div>
        )}
      </div>
    </aside>
  );
}
function Markdown({ text }: { text: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ children, href }) => (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          ),
          img: ({ src, alt }) => (
            <img
              src={src}
              alt={alt ?? "Analysis image"}
              loading="lazy"
              draggable={false}
              referrerPolicy="no-referrer"
            />
          ),
          table: ({ children }) => (
            <div className="markdown-table">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
