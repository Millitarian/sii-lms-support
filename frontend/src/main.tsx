import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  ChevronDown,
  CircleCheck,
  CircleHelp,
  Inbox,
  Lightbulb,
  MessagesSquare,
  PanelLeft,
  Plus,
  Search,
  SlidersHorizontal,
  UserRound,
  X,
  Filter,
  CircleAlert,
  ArrowUpRight,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "./style.css";
import { Modal } from "./modal";
import { Thread, Avatar, clock, Flag } from "./thread";
import {
  roles,
  routes,
  topics,
  last,
  useDesk,
  type Action,
  type Ticket,
} from "./desk";

const folders = [
  ["inbox", "Входящие", Inbox],
  ["closed", "Закрытые", CircleCheck],
  ["ideas", "Предложения", Lightbulb],
] as const;
type Folder = (typeof folders)[number][0];
function belongs(t: Ticket, folder: Folder) {
  return folder === "closed"
    ? t.status === "closed"
    : t.status === "open" && (folder === "inbox" || t.category === "feedback");
}
function startingView() {
  const h = location.hash;
  const chat = h.match(/^#chat(?:-([a-z]+)(?:-(\d+))?)?$/);
  const admin = h.match(/^#(ticket|closed|ideas|inbox)(?:-(\d+))?$/);
  return {
    profile: chat?.[1] || "anna",
    admin: !chat,
    folder: (admin?.[1] === "closed"
      ? "closed"
      : admin?.[1] === "ideas"
        ? "ideas"
        : "inbox") as Folder,
    selected: chat?.[2] || admin?.[2] || "",
    legacy: admin?.[1] === "ticket",
  };
}
function App() {
  const [view, setView] = useState(startingView);
  const { admin, profile, selected } = view;
  const { data, busy, pendingAction, error, perform, dismiss, reload } =
    useDesk(admin ? "admin" : profile);
  const [pinned, pin] = useState(true);
  const [dark, setDark] = useState(
    localStorage.getItem("desk-dark") === "true",
  );
  const [glass, setGlass] = useState(true);
  const [modal, open] = useState("");
  const [query, search] = useState("");
  const [role, chooseRole] = useState("");
  const [route, chooseRoute] = useState("");
  const [priority, choosePriority] = useState("");
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [ideas, mark] = useState<Record<string, boolean>>({});
  const [toast, notify] = useState<Pick<Ticket, "id" | "status"> | null>(null);
  const [previous, remember] = useState("");
  const list = useRef<HTMLDivElement>(null);
  const tickets = (data?.tickets || [])
    .slice()
    .sort((a, b) => last(b).at - last(a).at);
  const folder =
    view.legacy && tickets.find((t) => t.id === selected)?.status === "closed"
      ? "closed"
      : view.folder;
  const filtered = Boolean(role || route || priority);
  const matches = tickets.filter(
    (t) =>
      !admin ||
      (belongs(t, folder) &&
        (!role || t.role === role) &&
        (!route || t.route === route) &&
        (!priority || t.priority === priority) &&
        [
          t.id,
          "№" + t.id,
          t.name,
          t.title,
          topics[t.category],
          ...t.messages.map((m) => m.text),
        ]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase())),
  );
  const t =
    matches.find((r) => r.id === selected) || (admin ? matches[0] : undefined);
  const focused = !!selected && selected === t?.id;
  const draftKey = (admin ? "admin" : profile) + "-" + (t?.id || "new");
  const draft = drafts[draftKey] || "";
  const suggestion = !!ideas[profile];
  function setSuggestion(v: boolean) {
    mark((prev) => ({ ...prev, [profile]: v }));
  }
  function write(text: string) {
    if (admin && t && !focused && text) go(true, folder, t.id);
    setDrafts((prev) => ({ ...prev, [draftKey]: text }));
  }
  function reset() {
    chooseRole("");
    chooseRoute("");
    choosePriority("");
    search("");
  }
  useEffect(() => {
    if (!toast) return;
    const changed = data?.tickets.find((r) => r.id === toast.id);
    if (changed && changed.status !== toast.status) {
      notify(null);
      return;
    }
    const timer = setTimeout(() => notify(null), 3200);
    return () => clearTimeout(timer);
  }, [toast, data]);
  useEffect(() => {
    function read() {
      setView(startingView());
      open("");
      reset();
    }
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  useEffect(() => {
    if (!data) return;
    if (!admin && !data.profiles[profile]) return;
    if (
      selected &&
      !tickets.some((r) => r.id === selected && (!admin || belongs(r, folder)))
    )
      go(admin, folder, "", profile);
  }, [data]);
  useEffect(() => {
    if (focused)
      list.current
        ?.querySelector('[aria-current="true"]')
        ?.scrollIntoView({ block: "nearest" });
  }, [selected, data]);
  function go(isAdmin: boolean, f: Folder, id = "", user = profile) {
    if (isAdmin !== admin || f !== folder || profile !== user) reset();
    open("");
    dismiss();
    setView({
      admin: isAdmin,
      folder: f,
      profile: user,
      selected: id,
      legacy: false,
    });
    const hash = isAdmin ? f : "chat-" + user;
    history.replaceState(null, "", "#" + hash + (id ? "-" + id : ""));
    if (!id) list.current?.scrollTo(0, 0);
  }
  function showSender(row?: Ticket) {
    const who = row?.profile || profile;
    const id = row?.id || previous;
    go(false, "inbox", id, who);
  }
  function showDesk() {
    remember(selected);
    go(true, t?.status === "closed" ? "closed" : "inbox", t?.id);
  }
  async function run(action: Action) {
    const row = await perform(
      action,
      t,
      action === "send" || action === "create" ? draft.trim() : undefined,
      suggestion,
    );
    if (!row) return;
    if (action === "create" || action === "send") {
      write("");
      if (!admin) setSuggestion(false);
    }
    const moved = action === "close" || action === "reopen";
    remember(row.id);
    if (admin && moved) {
      notify({ id: row.id, status: row.status });
      go(true, folder, "", row.profile);
    } else {
      go(admin, folder, row.id, row.profile);
    }
  }
  const menu = admin ? (
    <nav aria-label="Папки">
      <div className="navLabel">Заявки</div>
      {folders.map(([f, label, Icon]) => (
        <button
          key={f}
          title={label}
          aria-label={label}
          disabled={busy}
          aria-current={f === folder ? "page" : undefined}
          onClick={() => {
            reset();
            go(true, f);
          }}
        >
          <Icon />
          <span>{label}</span>
          <b>{tickets.filter((t) => belongs(t, f)).length}</b>
        </button>
      ))}
    </nav>
  ) : (
    <div className="history">
      <button
        className="btn primary new"
        onClick={() => go(false, "inbox", "")}
        disabled={busy}
      >
        <Plus />
        Новое обращение
      </button>
      <div className="navLabel">Мои обращения</div>
      {matches.map((r) => (
        <button
          disabled={busy}
          key={r.id}
          aria-current={r.id === selected ? "page" : undefined}
          onClick={() => go(false, "inbox", r.id)}
        >
          <span>{r.title}</span>
          <small>
            № {r.id} · {r.status === "open" ? "Открыта" : "Закрыта"}
          </small>
        </button>
      ))}
    </div>
  );
  const tools = (
    <div className="sideEnd">
      <button
        title="О стенде"
        aria-label="О стенде"
        onClick={() => open("help")}
      >
        <CircleHelp />
        <span>О стенде</span>
      </button>
    </div>
  );
  const activeProfile = data?.profiles[profile];
  const full = t && admin;
  return (
    <div
      className={
        "layout " +
        (admin ? "adminView " : "senderView ") +
        (pinned ? "fixed " : "") +
        (dark ? "dark " : "") +
        (glass ? "glass " : "") +
        (focused ? "focused" : "")
      }
    >
      <aside>
        <div className="brand">
          <div className="mark">
            <MessagesSquare />
          </div>
          <div>
            <b>lms support</b>
            <small>Окели знания</small>
          </div>
        </div>
        {menu}
        {tools}
      </aside>
      <div className="body">
        <header>
          <button
            className="icon"
            aria-label="Меню"
            onClick={() =>
              admin && window.innerWidth >= 1120 ? pin(!pinned) : open("menu")
            }
          >
            <PanelLeft />
          </button>
          <h1>
            {admin ? folders.find(([f]) => f === folder)![1] : "Чат поддержки"}
          </h1>
          <div className="switch" aria-label="Режим стенда">
            <button
              disabled={busy}
              aria-pressed={admin}
              onClick={() => !admin && showDesk()}
            >
              <Inbox />
              Администратор
            </button>
            <button
              disabled={busy}
              aria-pressed={!admin}
              onClick={() => admin && showSender()}
            >
              <UserRound />
              Заявитель
            </button>
          </div>
          <button
            className="icon"
            aria-label="Оформление"
            title="Оформление"
            onClick={() => open("settings")}
          >
            <SlidersHorizontal />
          </button>
        </header>
        {error && (
          <div role="alert" className="error">
            {error}
            <button
              onClick={() => {
                dismiss();
                if (data) reload();
                else go(true, "inbox", "", "anna");
              }}
            >
              Обновить
            </button>
            <button
              className="icon"
              onClick={dismiss}
              aria-label="Скрыть ошибку"
            >
              <X />
            </button>
          </div>
        )}
        {!data ? (
          <div className="empty" role="status">
            {error ? "Не удалось открыть обращения" : "Загружаем обращения…"}
          </div>
        ) : (
          <main>
            {!admin && activeProfile && (
              <div className="profileBar">
                <Avatar name={activeProfile.name} />
                <label className="profile">
                  <small>Учебный профиль</small>
                  <select
                    aria-label="Профиль заявителя"
                    value={profile}
                    disabled={busy}
                    onChange={(e) => {
                      remember("");
                      go(false, "inbox", "", e.target.value);
                    }}
                  >
                    {Object.entries(data.profiles).map(([v, u]) => (
                      <option key={v} value={v}>
                        {u.name} · {roles[u.role]}
                      </option>
                    ))}
                  </select>
                  <ChevronDown />
                </label>
                <button
                  className="btn mobileNew"
                  disabled={busy}
                  onClick={() => go(false, "inbox", "")}
                >
                  <Plus />
                  Новое
                </button>
              </div>
            )}
            {admin && <div className="mobileNav">{menu}</div>}
            <div className="mail">
              {admin && (
                <section className="mailbox" aria-label="Список заявок">
                  <div className="searchBar">
                    <label className="search">
                      <Search />
                      <input
                        type="search"
                        aria-label="Поиск заявок"
                        placeholder="Поиск по заявкам"
                        value={query}
                        disabled={busy}
                        onChange={(e) => {
                          search(e.target.value);
                          go(true, folder);
                        }}
                      />
                    </label>
                    <button
                      className={"icon filter " + (filtered ? "on" : "")}
                      aria-label="Фильтры"
                      disabled={busy}
                      onClick={() => open("filters")}
                    >
                      <Filter />
                    </button>
                  </div>
                  {filtered && (
                    <button className="chip clear" onClick={reset}>
                      Сбросить фильтры
                      <X />
                    </button>
                  )}
                  <div className="rows" ref={list}>
                    {matches.map((row) => {
                      const tail = last(row);
                      const description =
                        tail.author === "admin"
                          ? "Вы · " + tail.text
                          : tail.author === "user"
                            ? tail.text
                            : tail.author === "assistant" &&
                                tail.engine !== "sample"
                              ? "Помощник · " + tail.text
                              : row.messages[0].text;
                      return (
                        <button
                          key={row.id}
                          className="letter"
                          aria-current={row.id === t?.id ? "true" : undefined}
                          disabled={busy}
                          onClick={() => go(true, folder, row.id)}
                        >
                          <Avatar name={row.name} />
                          <div className="preview">
                            <div className="from">
                              <strong>{row.name}</strong>
                              <time>{clock(tail.at)}</time>
                            </div>
                            <div className="line">
                              <small>№ {row.id}</small>
                              {row.priority === "high" && (
                                <CircleAlert
                                  className="high"
                                  aria-label="Высокая срочность"
                                />
                              )}
                              {row.category === "feedback" && (
                                <Lightbulb
                                  className="idea"
                                  aria-label="Предложение"
                                />
                              )}
                              <b>{row.title}</b>
                            </div>
                            <span>{description}</span>
                          </div>
                        </button>
                      );
                    })}
                    {!t && (
                      <div className="empty">
                        <Inbox />
                        <p>
                          {query || filtered
                            ? "По этим условиям заявок нет"
                            : "Здесь пока нет заявок"}
                        </p>
                        {(query || filtered) && (
                          <button className="btn" onClick={reset}>
                            Очистить поиск
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </section>
              )}
              {admin && !t ? (
                <div className="empty blank">
                  <MessagesSquare />
                  <p>Выберите заявку для просмотра переписки</p>
                </div>
              ) : (
                <Thread
                  t={t}
                  admin={admin}
                  busy={busy}
                  value={draft}
                  write={write}
                  pending={
                    pendingAction === "send" || pendingAction === "create"
                  }
                  run={run}
                  back={() => go(true, folder)}
                  details={() => open("details")}
                  suggestion={suggestion}
                  setSuggestion={setSuggestion}
                  engine={data.engine}
                />
              )}
            </div>
          </main>
        )}
      </div>
      {toast && (
        <div className="toast" role="status">
          Заявка № {toast.id}{" "}
          {toast.status === "closed"
            ? "перемещена в закрытые"
            : "возвращена во входящие"}
        </div>
      )}
      {modal === "menu" && (
        <Modal title="lms support" variant="drawer" close={() => open("")}>
          {menu}
          {tools}
        </Modal>
      )}
      {modal === "filters" && (
        <Modal title="Фильтры" close={() => open("")}>
          <div className="fields">
            {(
              [
                ["Роль заявителя", "Все роли", roles, role, chooseRole],
                ["Решение", "Все решения", routes, route, chooseRoute],
                [
                  "Срочность",
                  "Любая срочность",
                  { high: "Высокая", normal: "Обычная" },
                  priority,
                  choosePriority,
                ],
              ] as const
            ).map(([title, zero, values, value, set]) => (
              <label key={title}>
                {title}
                <select
                  value={value}
                  onChange={(e) => {
                    set(e.target.value);
                    setView({ ...view, selected: "" });
                  }}
                >
                  <option value="">{zero}</option>
                  {Object.entries(values).map(([v, label]) => (
                    <option key={v} value={v}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <div className="buttons">
              <button className="btn" onClick={reset}>
                Сбросить
              </button>
              <button className="btn primary" onClick={() => go(true, folder)}>
                Показать · {matches.length}
              </button>
            </div>
          </div>
        </Modal>
      )}
      {modal === "details" && t && (
        <Modal title={"Заявка № " + t.id} close={() => open("")}>
          <div className="detail">
            <p className="quote">{t.title}</p>
            <div className="badges">
              <Flag t={t} />
              <span className="pill">{topics[t.category]}</span>
              <span className="urgency">
                {t.priority === "high" ? "Высокая" : "Обычная"}
              </span>
            </div>
            <div>
              <h3>Заявитель</h3>
              {t.name} · {roles[t.role]}
            </div>
            <div>
              <h3>Создана</h3>
              {new Date(t.messages[0].at).toLocaleString("ru-RU")}
            </div>
            {t.request_id && (
              <div>
                <h3>Идентификатор анализа</h3>
                <code style={{ overflowWrap: "anywhere" }}>{t.request_id}</code>
              </div>
            )}
            {full && (
              <>
                <div>
                  <h3>Обработка</h3>
                  {routes[t.route]}
                </div>
                {t.context && (
                  <div>
                    <h3>Сведения платформы</h3>
                    <p>{t.context}</p>
                  </div>
                )}
                <button
                  disabled={busy}
                  className="btn"
                  onClick={() => {
                    remember(t.id);
                    showSender(t);
                  }}
                >
                  Открыть со стороны заявителя
                  <ArrowUpRight />
                </button>
              </>
            )}
          </div>
        </Modal>
      )}
      {modal === "settings" && (
        <Modal title="Оформление" close={() => open("")}>
          <label className="check">
            <input
              type="checkbox"
              checked={dark}
              onChange={() => {
                localStorage.setItem("desk-dark", String(!dark));
                setDark(!dark);
              }}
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
      {modal === "help" && (
        <Modal title="Учебный стенд" close={() => open("")}>
          <p>
            В режиме «Заявитель» задайте вопрос или предложите улучшение. В
            режиме «Администратор» откройте ту же переписку и ответьте. Входящие
            показывают все открытые заявки, а предложения также доступны в
            отдельной папке.
          </p>
          <p>
            {data?.engine === "local35"
              ? "Qwen3.5 работает на этом компьютере. Модель предлагает ответ, сервер проверяет доступ и отправляет текст из справки."
              : data?.engine === "portable"
                ? "Компактная модель SmolLM2 выбирает формулировку по доступным статьям. В публичной версии история хранится до перезапуска."
                : data?.engine === "gateway"
                  ? "Помощник использует языковую модель и статьи, доступные выбранному профилю."
                  : data?.engine === "fallback"
                    ? "Подключение к модели не настроено. Обращения получает администратор."
                    : data?.engine === "qwen"
                      ? "Локальная Qwen3 отвечает в пределах проверенных формулировок."
                      : "Работает поиск по справке без языковой модели."}{" "}
            Начальные примеры вымышлены.
          </p>
          <p>
            Это общий стенд для вкладок одного браузера. Все профили учебные.
            История сохраняется на сервере. Не вводите личные данные, пароли и
            коды.
          </p>
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
