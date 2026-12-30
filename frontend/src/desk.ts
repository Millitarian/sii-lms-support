import { useEffect, useState, useRef } from "react";
export const roles = {
  student: "Студент",
  teacher: "Преподаватель",
  editor: "Редактор курса",
};
export const routes = {
  answer: "Ответ по справке",
  admin: "Администратору",
  clarify: "Уточнение",
};
export const topics: Record<string, string> = {
  other: "Общий вопрос",
  account: "Восстановление аккаунта",
  access: "Доступ",
  incident: "Техническая проблема",
  feedback: "Предложение",
  practice: "Практика",
  competency: "Компетенции",
  editing: "Редактор курса",
  learning: "Обучение",
  about: "О платформе",
};
export type Ticket = {
  request_id?: string;
  id: string;
  title: string;
  name: string;
  profile: string;
  status: "open" | "closed";
  revision: number;
  messages: Message[];
  context?: string;
  role: keyof typeof roles;
  route: keyof typeof routes;
  category: string;
  priority: "high" | "normal";
};

export type Message = {
  author: "user" | "assistant" | "admin" | "event";
  text: string;
  at: number;
  links?: { title: string; version: number; text: string }[];
  engine?:
    | "qwen"
    | "guide"
    | "sample"
    | "cache"
    | "fallback"
    | "gateway"
    | "Qwen3.5-2B-Q4_K_M"
    | "SmolLM2-135M-Instruct-Q8_0";
};
type Snapshot = {
  tickets: Ticket[];
  profiles: Record<string, { name: string; role: Ticket["role"] }>;
  engine: "local35" | "qwen" | "guide" | "gateway" | "portable" | "fallback";
};
export type Action =
  | "create"
  | "send"
  | "close"
  | "confirm"
  | "reopen"
  | "escalate";
export const last = (t: Ticket) => t.messages[t.messages.length - 1];
const deskKey = "lms-support.desk";
const signal = "lms-support.changed";
const headers = {
  "Content-Type": "application/json",
  "X-Demo-Desk":
    localStorage.getItem(deskKey) ||
    Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
      b.toString(16).padStart(2, "0"),
    ).join(""),
};
localStorage.setItem(deskKey, headers["X-Demo-Desk"]);

export function useDesk(viewer: string) {
  const [snapshot, setSnapshot] = useState<Snapshot & { viewer: string }>();
  const [error, setError] = useState("");
  const [pendingAction, setPendingAction] = useState<Action>();
  const busy = Boolean(pendingAction);
  const version = useRef(0);
  const creating = useRef<{ body: string; key: string } | null>(null);
  const [tick, refresh] = useState(0);
  function reload() {
    refresh((i) => i + 1);
  }
  useEffect(() => {
    const sync = (e: StorageEvent) => {
      if (e.key === signal) reload();
    };
    window.addEventListener("storage", sync);
    window.addEventListener("pageshow", reload);
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener("pageshow", reload);
    };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const seq = ++version.current;
    fetch("/api/desk?viewer=" + encodeURIComponent(viewer), {
      headers,
      signal: controller.signal,
      cache: "no-store",
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        if (seq === version.current) setSnapshot({ ...data, viewer });
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Не удалось обновить обращения.");
      });
    return () => controller.abort();
  }, [viewer, tick]);
  async function perform(
    action: Action,
    t?: Ticket,
    text?: string,
    suggestion?: boolean,
  ) {
    if (busy) return;
    setPendingAction(action);
    setError("");
    try {
      if (action === "create") {
        const body = JSON.stringify([viewer, text, suggestion]);
        if (creating.current?.body !== body) {
          creating.current = { body, key: crypto.randomUUID() };
        }
      }
      const response = await fetch("/api/desk", {
        method: "POST",
        headers,
        body: JSON.stringify({
          viewer,
          action,
          client_key: action === "create" ? creating.current?.key : undefined,
          key: t?.id,
          revision: t?.revision,
          text,
          suggestion,
        }),
      });
      if (!response.ok) {
        if (response.status === 409) reload();
        const data = await response.json();
        setError(
          typeof data.detail === "string"
            ? data.detail
            : "Не удалось сохранить обращение.",
        );
        return;
      }
      const row: Ticket = await response.json();
      if (action === "create") creating.current = null;
      ++version.current;
      setSnapshot((s) =>
        s && s.viewer === viewer
          ? {
              ...s,
              tickets: [row, ...s.tickets.filter((r) => r.id !== row.id)],
            }
          : s,
      );
      localStorage.setItem(signal, Date.now().toString());
      return row;
    } catch {
      setError(
        "Нет связи со стендом. Проверьте историю перед повторной отправкой.",
      );
    } finally {
      setPendingAction(undefined);
    }
  }
  return {
    data: snapshot?.viewer === viewer ? snapshot : undefined,
    perform,
    busy,
    pendingAction,
    error,
    dismiss: () => setError(""),
    reload,
  };
}
