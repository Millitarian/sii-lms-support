import { useEffect, useRef, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowLeftRight,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  CircleHelp,
  ExternalLink,
  Funnel,
  Inbox,
  Lightbulb,
  MessagesSquare,
  PanelLeft,
  RotateCcw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  UserRoundCheck,
  X,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "./style.css";

const roles = {
  student: "Студент",
  teacher: "Преподаватель",
  editor: "Редактор курса",
};
const routes = {
  answer: "Ответ по справке",
  admin: "Администратору",
  clarify: "Уточнение",
};
const topics: Record<string, string> = {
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
type Ticket = {
  id: string;
  title: string;
  message: string;
  role: keyof typeof roles;
  route: keyof typeof routes;
  category: string;
  priority: "high" | "normal";
};
type Detail = Ticket & {
  context: string;
  article: string | null;
  reason: string;
  citation: { href: string; version: number; title: string } | null;
};
const sections = [
  ["Обращения", Inbox],
  ["Администратору", UserRoundCheck],
  ["Предложения", Lightbulb],
  ["Справочные ответы", BookOpen],
  ["Роли и доступ", ShieldCheck],
] as const;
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
function Modal({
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
function Badges({ t }: { t: Ticket }) {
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
function TicketBody({
  id,
  compact = false,
}: {
  id: string;
  compact?: boolean;
}) {
  const { data: t, error } = useApi<Detail>("/api/examples/" + id);
  const [state, change] = useState<"initial" | "closed" | "sent" | "taken">(
    "initial",
  );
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
      {t.article && !compact && (
        <div>
          <h3>Что проверить перед ответом</h3>
          <p>{t.reason}</p>
        </div>
      )}
      {!compact && (
        <>
          <small aria-live="polite">
            {state === "closed"
              ? "Заявитель подтвердил решение. Обращение закрыто."
              : state === "sent"
                ? "Обращение и история переданы администратору."
                : state === "taken"
                  ? "Обращение у вас в работе."
                  : t.route === "admin"
                    ? "В очереди администратора."
                    : t.route === "answer"
                      ? "Ждём подтверждения заявителя."
                      : "Ждём ответа заявителя."}{" "}
            Учебная имитация до закрытия окна.
          </small>
          <div className="buttons">
            {state === "initial" && t.route === "answer" && (
              <button className="btn primary" onClick={() => change("closed")}>
                <Check />
                Помогло
              </button>
            )}
            {state === "initial" && t.route !== "admin" && (
              <button className="btn" onClick={() => change("sent")}>
                Передать администратору
              </button>
            )}
            {((state === "initial" && t.route === "admin") ||
              state === "sent") && (
              <button className="btn primary" onClick={() => change("taken")}>
                Взять в работу
              </button>
            )}
            {state === "closed" && (
              <button className="btn" onClick={() => change("sent")}>
                Открыть заново
              </button>
            )}
            {state !== "initial" && (
              <button className="btn" onClick={() => change("initial")}>
                <RotateCcw />
                Сначала
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}
function Comparison() {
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
            <TicketBody id={id} compact />
          </article>
        ))}
      </div>
    </>
  );
}
function App() {
  const { data, error } = useApi<Ticket[]>("/api/examples");
  const [section, go] = useState(0);
  const [pinned, pin] = useState(true);
  const [modal, open] = useState("");
  const [query, search] = useState("");
  const [role, chooseRole] = useState("");
  const [route, chooseRoute] = useState("");
  const [priority, choosePriority] = useState("");
  const [page, jump] = useState(1);
  const [count, resize] = useState(10);
  const [more, show] = useState(false);
  const [dark, setDark] = useState(false);
  const [glass, setGlass] = useState(true);
  const [active, select] = useState(
    location.hash.match(/^#ticket-(\d+)$/)?.[1] || "",
  );
  useEffect(() => {
    const onHash = () =>
      select(location.hash.match(/^#ticket-(\d+)$/)?.[1] || "");
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  function close() {
    open("");
    if (active) {
      select("");
      history.replaceState(null, "", location.pathname);
    }
  }
  function reset() {
    chooseRole("");
    chooseRoute("");
    choosePriority("");
    search("");
    jump(1);
  }
  function nav(i: number) {
    reset();
    go(i);
    open("");
    show(false);
  }
  const visible = (data || []).filter(
    (t) =>
      (!section ||
        (section === 1
          ? t.route === "admin"
          : section === 2
            ? t.category === "feedback"
            : section === 3
              ? t.route === "answer"
              : true)) &&
      (!role || t.role === role) &&
      (!route || route === t.route) &&
      (!priority || priority === t.priority) &&
      [t.title, t.message, t.id, topics[t.category]]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const pages = Math.max(1, Math.ceil(visible.length / count));
  const first = (page - 1) * count;
  const menu = (
    <nav aria-label="Разделы поддержки">
      {sections.map(([title, Icon], i) => (
        <div key={title}>
          {(i === 0 || i === 3) && (
            <div className="navLabel">
              {i === 0 ? "Поддержка" : "Материалы"}
            </div>
          )}
          <button
            aria-current={section === i ? "page" : undefined}
            aria-label={title}
            onClick={() => nav(i)}
          >
            <Icon />
            <span>{title}</span>
          </button>
        </div>
      ))}
    </nav>
  );
  const brand = (
    <div className="brand">
      <div className="mark">
        <MessagesSquare />
      </div>
      <div>
        <b>lms support</b>
        <small>Окели знания</small>
      </div>
    </div>
  );
  const filters = (
    <>
      <label className="select">
        <select
          aria-label="Роль заявителя"
          value={role}
          onChange={(e) => {
            chooseRole(e.target.value);
            jump(1);
          }}
        >
          <option value="">Все роли</option>
          {Object.entries(roles).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="select">
        <select
          aria-label="Решение"
          value={route}
          onChange={(e) => {
            chooseRoute(e.target.value);
            jump(1);
          }}
        >
          <option value="">Все решения</option>
          {Object.entries(routes).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </label>
    </>
  );
  return (
    <div
      className={
        "layout " +
        (pinned ? "fixed " : "") +
        (dark ? "dark " : "") +
        (glass ? "glass" : "")
      }
    >
      <aside>
        {brand}
        {menu}
        <div className="sideEnd">
          <button onClick={() => open("help")} aria-label="О стенде">
            <CircleHelp />
            <span>О стенде</span>
          </button>
        </div>
      </aside>
      <div className="body">
        <header>
          <button
            aria-label="Меню"
            className="icon"
            onClick={() =>
              window.innerWidth >= 1280 ? pin(!pinned) : open("menu")
            }
          >
            <PanelLeft />
          </button>
          <h1>{sections[section][0]}</h1>
          <small>Администратор</small>
          <button
            className="icon"
            aria-label="О стенде"
            onClick={() => open("help")}
          >
            <CircleHelp />
          </button>
          <button
            className="icon"
            aria-label="Оформление"
            onClick={() => open("settings")}
          >
            <SlidersHorizontal />
          </button>
        </header>
        <main>
          <div className="toolbar">
            <span>Учебный стенд</span>
            <button className="btn primary" onClick={() => open("compare")}>
              <ArrowLeftRight />
              Сравнить права
            </button>
          </div>
          {section === 4 ? (
            <article className="roles card">
              <h2>Права заявителя</h2>
              <p>
                Платформа определяет роль и разрешения для выбранного объекта.
                Сообщение пользователя их не меняет.
              </p>
              <h3>Студент</h3>
              <p>
                Свои зачисления, прогресс и сдачи. Только опубликованные
                материалы.
              </p>
              <h3>Преподаватель</h3>
              <p>
                Назначенные группы, их работы и прогресс в пределах полномочий.
              </p>
              <h3>Редактор курса</h3>
              <p>
                Черновики и публикация в разрешённом курсе. Редактирование не
                даёт доступа к чужим результатам.
              </p>
              <h3>Администратор</h3>
              <p>
                Принимает обращения и проверяет права. Восстановление аккаунта
                всегда требует участия человека.
              </p>
            </article>
          ) : (
            <>
              <div className="tools">
                <label className="search">
                  <Search />
                  <input
                    aria-label="Поиск обращений"
                    type="search"
                    value={query}
                    placeholder="Тема, текст или номер"
                    onChange={(e) => {
                      search(e.target.value);
                      jump(1);
                    }}
                  />
                </label>
                <div className="desktopFilters">{filters}</div>
                <button
                  aria-label="Фильтры"
                  aria-expanded={more}
                  className={
                    "btn filter " +
                    (more || role || route || priority ? "on" : "")
                  }
                  onClick={() => show(!more)}
                >
                  <Funnel />
                </button>
              </div>
              {more && (
                <div className="extra">
                  <div className="mobileFilters">{filters}</div>
                  <label className="select">
                    <select
                      aria-label="Срочность"
                      value={priority}
                      onChange={(e) => {
                        choosePriority(e.target.value);
                        jump(1);
                      }}
                    >
                      <option value="">Любая срочность</option>
                      <option value="high">Высокая</option>
                      <option value="normal">Обычная</option>
                    </select>
                  </label>
                  <button className="btn" onClick={reset}>
                    <RotateCcw />
                    Сбросить
                  </button>
                </div>
              )}
              {!data ? (
                <Loading error={error} />
              ) : visible.length === 0 ? (
                <div className="card empty">
                  Обращений по этим условиям нет.
                  <button className="btn" onClick={reset}>
                    Сбросить фильтры
                  </button>
                </div>
              ) : (
                <>
                  <div className="card grid">
                    <div className="row columns">
                      <span>Обращение</span>
                      <span>Заявитель</span>
                      <span>Решение</span>
                      <span>Срочность</span>
                      <span />
                    </div>
                    {visible.slice(first, first + count).map((t) => (
                      <button
                        className="row ticket"
                        key={t.id}
                        onClick={() => (location.hash = "ticket-" + t.id)}
                      >
                        <span className="summary">
                          <b>{t.title}</b>
                          <span>
                            № {t.id} · {t.message}
                          </span>
                        </span>
                        <Badges t={t} />
                        <ChevronRight className="next" />
                      </button>
                    ))}
                  </div>
                  <div className="pager">
                    <span aria-live="polite">
                      {first + 1}–{Math.min(first + count, visible.length)} из{" "}
                      {visible.length}
                    </span>
                    <button
                      className="icon edge"
                      aria-label="В начало"
                      disabled={page === 1}
                      onClick={() => jump(1)}
                    >
                      <ChevronsLeft />
                    </button>
                    <button
                      className="icon"
                      aria-label="Назад"
                      disabled={page === 1}
                      onClick={() => jump(page - 1)}
                    >
                      <ChevronLeft />
                    </button>
                    <b>
                      {page} / {pages}
                    </b>
                    <button
                      className="icon"
                      aria-label="Вперёд"
                      disabled={page === pages}
                      onClick={() => jump(page + 1)}
                    >
                      <ChevronRight />
                    </button>
                    <button
                      className="icon edge"
                      aria-label="В конец"
                      disabled={page === pages}
                      onClick={() => jump(pages)}
                    >
                      <ChevronsRight />
                    </button>
                    <select
                      aria-label="Строк на странице"
                      value={count}
                      onChange={(e) => {
                        resize(+e.target.value);
                        jump(1);
                      }}
                    >
                      {[5, 10, 20].map((n) => (
                        <option key={n} value={n}>
                          По {n}
                        </option>
                      ))}
                    </select>
                  </div>
                </>
              )}
              <footer>
                Примеры вымышлены. На стенде показаны эталонные решения.
                Действия не меняют данные платформы.
              </footer>
            </>
          )}
        </main>
      </div>
      {active && (
        <Modal title={"Обращение № " + active} close={close}>
          <TicketBody key={active} id={active} />
        </Modal>
      )}
      {modal === "menu" && (
        <Modal title="lms support" variant="drawer" close={close}>
          {menu}
        </Modal>
      )}
      {modal === "compare" && (
        <Modal
          title="Одинаковый вопрос, разные условия"
          variant="wide"
          close={close}
        >
          <Comparison />
        </Modal>
      )}
      {modal === "help" && (
        <Modal title="lms support" close={close}>
          <p>
            Учебный макет поддержки «Окели знания». Все обращения поступают
            администраторам или получают ответ по справке и запрос
            подтверждения. Есть также один шаг для уточнения.
          </p>
          <p>
            Откройте строку для разбора. «Сравнить права» показывает, как
            различаются решения для одинаковых вопросов. Срочность — признак
            обращения в общей очереди.
          </p>
        </Modal>
      )}
      {modal === "settings" && (
        <Modal title="Оформление" close={close}>
          <label className="check">
            <input
              type="checkbox"
              checked={dark}
              onChange={() => setDark(!dark)}
            />
            Тёмная тема
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={glass}
              onChange={() => setGlass(!glass)}
            />
            Полупрозрачные панели
          </label>
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
