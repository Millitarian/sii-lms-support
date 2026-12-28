import { useState, useRef, useEffect, type ReactNode } from "react";
import { X, ExternalLink } from "lucide-react";
import { roles, routes, topics, type Ticket } from "./desk";

type Example = Pick<
  Ticket,
  "id" | "role" | "priority" | "category" | "route" | "title"
> & { message: string };
type Detail = Example & {
  context: string;
  article: string | null;
  reason: string;
  citation: { href: string; version: number; title: string } | null;
};
const pairs = [
  ["14", "17", "Назначение на группу"],
  ["15", "16", "Права на черновик"],
  ["01", "06", "Порядок курсов"],
];
function useApi<T>(url: string) {
  const [data, set] = useState<T>();
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetch(url, { signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((res) => {
        if (!controller.signal.aborted) set(res);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [url]);
  return { data, error };
}
function Loading({ error }: { error: boolean }) {
  return error ? (
    <div role="alert" className="empty">
      Стенд недоступен.{" "}
      <button className="btn" onClick={() => location.reload()}>
        Повторить
      </button>
    </div>
  ) : (
    <p className="empty" role="status">
      Загружаем обращения…
    </p>
  );
}
export function Modal({
  title,
  close,
  children,
  variant = "",
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  variant?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className={variant}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">
        <div className="modalHead">
          <h2>{title}</h2>
          <button className="icon" aria-label="Закрыть" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
function Badges({ t }: { t: Example }) {
  return (
    <>
      <span className={"pill " + t.role}>{roles[t.role]}</span>
      <span className={"pill " + t.route}>{routes[t.route]}</span>
      <span className={"urgency " + t.priority}>
        {t.priority === "high" ? "Высокая" : "Обычная"}
      </span>
    </>
  );
}

function TicketBody({ id }: { id: string }) {
  const { data: t, error } = useApi<Detail>("/api/examples/" + id);
  if (!t) return <Loading error={error} />;
  return (
    <section className="detail">
      <div className="badges">
        <Badges t={t} />
      </div>
      <div>
        <h3>{topics[t.category]}</h3>
        <p className="quote">{t.message}</p>
      </div>
      <div>
        <h3>Сведения платформы</h3>
        <p>{t.context}</p>
      </div>
      <div className="recommend">
        <h3>
          {t.route === "answer"
            ? "Ответ заявителю"
            : t.route === "clarify"
              ? "Уточняющий вопрос"
              : "Сводка для администратора"}
        </h3>
        <p>{t.article || t.reason}</p>
        {t.citation && (
          <a href={t.citation.href} target="_blank" rel="noreferrer">
            <ExternalLink size={15} />
            {t.citation.title} · v{t.citation.version}
          </a>
        )}
      </div>
    </section>
  );
}
export function Comparison() {
  const [pair, pick] = useState(0);
  return (
    <>
      <label className="select full">
        <select
          aria-label="Условие сравнения"
          value={pair}
          onChange={(e) => pick(+e.target.value)}
        >
          {pairs.map(([, , name], i) => (
            <option value={i} key={i}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <div className="compare">
        {pairs[pair].slice(0, 2).map((id) => (
          <article key={id}>
            <h3>Обращение № {id}</h3>
            <TicketBody id={id} />
          </article>
        ))}
      </div>
    </>
  );
}
