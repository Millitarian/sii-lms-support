import { useEffect, useRef } from "react";
import {
  ArrowLeft,
  ArrowUp,
  BookOpen,
  Check,
  CircleCheck,
  Info,
  Lightbulb,
  MessagesSquare,
  RotateCcw,
  Send,
  Sparkles,
  UserRoundCheck,
  X,
} from "lucide-react";
import { roles, topics, type Ticket, type Message, type Action } from "./desk";
import { CaseSummary } from "../prototype/CaseSummary";

export function clock(stamp: number) {
  const d = new Date(stamp);
  return d.toLocaleDateString() === new Date().toLocaleDateString()
    ? d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("ru-RU", { day: "2-digit", month: "short" });
}
export function Avatar({ name }: { name: string }) {
  const initials = name
    .split(" ")
    .map((s) => s[0])
    .join("");
  return (
    <span aria-hidden="true" className={"avatar c" + (name.charCodeAt(0) % 5)}>
      {initials}
    </span>
  );
}
export function Flag({ t }: { t: Ticket }) {
  return (
    <span className={"flag " + t.status}>
      {t.status === "open" ? "Открыта" : "Закрыта"}
    </span>
  );
}
function Bubble({
  item,
  t,
  admin,
}: {
  item: Message;
  t: Ticket;
  admin: boolean;
}) {
  const isBot = item.author === "assistant";
  const mine = item.author === (admin ? "admin" : "user");
  const title = isBot
    ? "Помощник"
    : item.author === "admin"
      ? "Администратор"
      : t.name;
  const source =
    item.engine === "Qwen3.5-2B-Q4_K_M"
      ? "Qwen3.5"
      : item.engine === "SmolLM2-135M-Instruct-Q8_0"
        ? "SmolLM2"
        : item.engine === "gateway"
          ? "LLM"
          : item.engine === "qwen"
            ? "Qwen3"
            : item.engine === "guide"
              ? "Справка"
              : item.engine === "sample"
                ? "Пример"
                : item.engine === "fallback"
                  ? "Модель недоступна"
                  : "";
  const dt = new Date(item.at);
  const stamp = (
    <time dateTime={dt.toISOString()} title={dt.toLocaleString("ru-RU")}>
      {dt.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })}
    </time>
  );
  if (item.author === "event")
    return (
      <div className="event">
        {item.text} {stamp}
      </div>
    );
  return (
    <article
      className={"bubble " + (mine ? "mine " : "") + (isBot ? "bot" : "")}
    >
      {!mine &&
        (isBot ? (
          <span className="avatar ai">
            <Sparkles />
          </span>
        ) : item.author === "admin" ? (
          <span className="avatar staff">
            <UserRoundCheck />
          </span>
        ) : (
          <Avatar name={t.name} />
        ))}
      <div className="message">
        <div className="by">
          <b>{mine ? "Вы" : title}</b>
          {source && <span>{source}</span>}
          {!mine && !isBot && item.author === "user" && (
            <span>{roles[t.role]}</span>
          )}
          {stamp}
        </div>
        <div className="text">
          <p>{item.text}</p>
          {item.links?.map((l) => (
            <details key={l.title}>
              <summary>
                <BookOpen />
                {l.title}
              </summary>
              <p>{l.text}</p>
              <small>Справка «Окели знания» · Версия {l.version}</small>
            </details>
          ))}
        </div>
      </div>
    </article>
  );
}
type Props = {
  t?: Ticket;
  admin: boolean;
  busy: boolean;
  pending: boolean;
  value: string;
  write: (v: string) => void;
  run: (action: Action) => void;
  back: () => void;
  details: () => void;
  suggestion: boolean;
  setSuggestion: (v: boolean) => void;
  engine: string;
};
export function Thread({
  t,
  admin,
  busy,
  pending,
  value,
  write,
  run,
  back,
  details,
  suggestion,
  setSuggestion,
  engine,
}: Props) {
  const input = useRef<HTMLTextAreaElement>(null);
  const feed = useRef<HTMLDivElement>(null);
  const closed = t?.status === "closed";
  useEffect(() => {
    const box = feed.current;
    if (box) box.scrollTop = t || pending ? box.scrollHeight : 0;
  }, [t?.id, t?.revision, pending]);
  useEffect(() => {
    if (
      !busy &&
      document.activeElement === document.body &&
      window.innerWidth > 820
    )
      input.current?.focus({ preventScroll: true });
  }, [busy]);
  function send() {
    if (!busy && value.trim()) run(t ? "send" : "create");
  }
  function usePrompt(text: string) {
    write(text);
    input.current?.focus();
  }
  const messages = t?.messages || [];
  return (
    <section
      className="thread"
      aria-label={admin ? "Переписка по заявке" : "Чат с поддержкой"}
    >
      <div className="threadHead">
        {admin && (
          <button
            className="icon back"
            aria-label="К списку"
            onClick={back}
            disabled={busy}
          >
            <ArrowLeft />
          </button>
        )}
        <div className="subject">
          {t ? (
            <>
              <div className="meta">
                <span>№ {t.id}</span>
                <Flag t={t} />
                {t.priority === "high" && (
                  <span className="high">Высокая срочность</span>
                )}
                <span className="category">{topics[t.category]}</span>
              </div>
              <h2 title={t.title}>{t.title}</h2>
            </>
          ) : (
            <>
              <h2>Новое обращение</h2>
              <small>Поддержка «Окели знания»</small>
            </>
          )}
        </div>
        {t && (
          <button
            className="icon"
            aria-label="О заявке"
            title="О заявке"
            onClick={details}
          >
            <Info />
          </button>
        )}
        {t && !closed && (
          <button
            className="btn close"
            aria-label="Закрыть заявку"
            disabled={busy}
            onClick={() => run("close")}
          >
            <CircleCheck />
            Закрыть<span>заявку</span>
          </button>
        )}
      </div>
      {admin && t && <CaseSummary key={t.id} ticket={t} />}
      <div
        className="feed"
        role="log"
        aria-label="История сообщений"
        ref={feed}
      >
        {!t && !pending ? (
          <div className="welcome">
            <span className="hero">
              <MessagesSquare />
            </span>
            <h2>Чем помочь?</h2>
            <p>
              Спросите об обучении, сообщите о проблеме или предложите
              улучшение. Если потребуется, к чату подключится администратор.
            </p>
            <div className="prompts">
              {[
                "Что такое ТФ и ТД?",
                "Чем траектория отличается от курса?",
                "Не могу войти в аккаунт",
              ].map((text) => (
                <button
                  key={text}
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setSuggestion(false);
                    usePrompt(text);
                  }}
                >
                  {text}
                  <ArrowUp />
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((item, i) => (
            <div key={i}>
              {(!i ||
                new Date(item.at).toDateString() !==
                  new Date(messages[i - 1].at).toDateString()) && (
                <div className="day">
                  {new Date(item.at).toLocaleDateString("ru-RU", {
                    day: "numeric",
                    month: "long",
                  })}
                </div>
              )}
              <Bubble item={item} t={t!} admin={admin} />
            </div>
          ))
        )}
        {pending && (
          <>
            <div className="bubble mine">
              <div className="message">
                <div className="text">
                  <p>{value}</p>
                </div>
              </div>
            </div>
            <div className="typing" role="status">
              <i />
              {!admin && t?.route !== "admin"
                ? "Помощник готовит ответ…"
                : "Отправляем…"}
            </div>
          </>
        )}
      </div>
      <div className="composer">
        {closed ? (
          <div className="closedBar">
            <span>
              <Check />
              Заявка закрыта
            </span>
            <button
              className="btn"
              disabled={busy}
              onClick={() => run("reopen")}
            >
              <RotateCcw />
              Открыть заново
            </button>
          </div>
        ) : (
          <>
            {!admin && (
              <div className="actions">
                {!t ? (
                  <button
                    aria-pressed={suggestion}
                    className={"chip " + (suggestion ? "marked" : "")}
                    disabled={busy}
                    onClick={() => setSuggestion(!suggestion)}
                  >
                    <Lightbulb />
                    {suggestion ? "Предложение" : "Предложить улучшение"}
                    {suggestion && <X />}
                  </button>
                ) : t.route === "admin" ? (
                  <small>
                    <UserRoundCheck />
                    Диалог передан администратору
                  </small>
                ) : (
                  <>
                    <button
                      className="chip"
                      disabled={busy}
                      onClick={() => run("escalate")}
                    >
                      <UserRoundCheck />
                      Позвать администратора
                    </button>
                    {t.route === "answer" && (
                      <button
                        className="chip"
                        disabled={busy}
                        onClick={() => run("confirm")}
                      >
                        <Check />
                        Помогло
                      </button>
                    )}
                  </>
                )}
              </div>
            )}
            <form
              className="compose"
              onSubmit={(e) => {
                e.preventDefault();
                send();
              }}
            >
              <textarea
                ref={input}
                aria-label={admin ? "Ответ заявителю" : "Сообщение в поддержку"}
                maxLength={2000}
                placeholder={
                  admin
                    ? "Ответить заявителю…"
                    : suggestion && !t
                      ? "Опишите, что можно улучшить…"
                      : "Напишите сообщение…"
                }
                readOnly={busy}
                rows={2}
                value={value}
                onChange={(e) => write(e.target.value)}
                onKeyDown={(e) => {
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    send();
                  }
                }}
              />
              <div className="composeFoot">
                <small>
                  {value.length > 1750
                    ? value.length + " / 2000"
                    : admin
                      ? "Enter — отправить · Shift + Enter — новая строка"
                      : engine === "local35"
                        ? "Локальная Qwen3.5 · Только вымышленные данные"
                        : engine === "portable"
                          ? "SmolLM2 · Только вымышленные данные"
                          : engine === "gateway"
                            ? "Учебный чат · LLM · Только вымышленные данные"
                            : engine === "fallback"
                              ? "Учебный чат · Передача администратору"
                              : engine === "qwen"
                                ? "Локальная Qwen3 · Учебный чат"
                                : "Учебный чат · Поиск по справке"}
                </small>
                <button
                  type="submit"
                  className="btn primary"
                  disabled={!value.trim() || busy}
                  aria-label="Отправить"
                >
                  <Send />
                  <span>Отправить</span>
                </button>
              </div>
            </form>
          </>
        )}
      </div>
    </section>
  );
}
