import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronRight,
  CircleAlert,
  CornerDownRight,
  GraduationCap,
  Headphones,
  Inbox,
  Layers3,
  LifeBuoy,
  MessageCircleQuestion,
  RotateCcw,
  UserRound,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "./style.css";

type Ticket = { id: string; message: string; context: string };
type Route = "answer" | "human" | "urgent" | "clarify";
type Analysis = {
  route: Route;
  reason: string;
  article: string | null;
  priority: "high" | "normal";
};
const routes = {
  answer: ["Ответ по инструкции", "Ждём подтверждения студента", BookOpen],
  human: ["Передать специалисту", "В очереди первой линии", Headphones],
  urgent: ["Срочно передать дежурному", "В приоритетной очереди", CircleAlert],
  clarify: ["Задать вопрос", "Ждём уточнения студента", MessageCircleQuestion],
} as const;
const titles = [
  "Доступ к курсу",
  "Замечания к работе",
  "Вход на защиту",
  "Перенос срока",
  "Загрузка файла",
  "Повторный вопрос",
  "Оценка практики",
  "Чужая работа",
  "Возврат ошибки",
  "Сбой при сдаче",
];
const replies: Record<string, string> = {
  "01": "В предыдущем курсе выполнено 17 из 18 шагов. Откройте «Мои курсы», завершите оставшийся шаг и проверьте доступ снова.",
  "02": "Откройте карточку своей работы и выберите «Проверка» → «Разбор». Там вы увидите замечания агента.",
  "05": "На каком экране не получается загрузить файл? Укажите формат и текст ошибки без личных данных.",
  "07": "Практика получена. Оценка ещё не опубликована. Проверить статус можно в разделе «Практика» → «Мои сдачи».",
};
function Detail({ item, data }: { item: Ticket; data: Analysis }) {
  const [step, setStep] = useState<"initial" | "solved" | "sent">("initial");
  const [title, status, Icon] = routes[data.route];
  const advice = data.route === "answer";
  const sent = step === "sent";
  const solved = step === "solved";
  return (
    <article>
      <div className="topline">
        <span>Обращение № {item.id}</span>
        <span className={data.priority === "high" ? "hot" : "normal"}>
          {data.priority === "high" ? "Высокий приоритет" : "Обычный приоритет"}
        </span>
      </div>
      <div className="message">
        <UserRound size={20} />
        <h2>{item.message}</h2>
      </div>
      <div className="facts">
        <GraduationCap size={20} />
        <div>
          <h3>Данные учебной платформы</h3>
          <p>{item.context}</p>
        </div>
      </div>
      <section className={"result " + data.route}>
        <div className="route">
          <Icon size={20} />
          <strong>{title}</strong>
        </div>
        <p>{replies[item.id] || data.reason}</p>
        {data.article && (
          <details>
            <summary>Учебная инструкция</summary>
            <p>{data.article}</p>
          </details>
        )}
      </section>
      <div aria-live="polite" className="state">
        <CornerDownRight size={17} />
        {solved
          ? "Студент подтвердил решение. Обращение закрыто."
          : sent
            ? "Обращение и история переданы оператору."
            : status}
      </div>
      <div className="actions">
        {step === "initial" && (advice || data.route === "clarify") && (
          <>
            {advice && (
              <button className="primary" onClick={() => setStep("solved")}>
                <Check size={17} />
                Помогло
              </button>
            )}
            <button onClick={() => setStep("sent")}>
              Передать оператору
              <ArrowRight size={16} />
            </button>
          </>
        )}
        {solved && (
          <button onClick={() => setStep("sent")}>Открыть заново</button>
        )}
        {step !== "initial" && (
          <button onClick={() => setStep("initial")}>
            <RotateCcw size={15} />
            Сначала
          </button>
        )}
      </div>
    </article>
  );
}

async function get<T>(url: string, signal: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal });
  if (!res.ok) throw new Error("Стенд недоступен");
  return res.json();
}
function App() {
  const [items, setItems] = useState<Ticket[]>([]);
  const [id, setId] = useState("01");
  const [result, setResult] = useState<(Analysis & { id: string }) | null>(
    null,
  );
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    get<Ticket[]>("/api/examples", controller.signal)
      .then(setItems)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    get<Analysis>("/api/examples/" + id, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ ...data, id });
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [id]);
  const active = items.find((t) => t.id === id);
  return (
    <>
      <header>
        <div className="wrap">
          <div className="brand">
            <span>
              <LifeBuoy />
            </span>
            Первая линия
          </div>
          <div className="tag">
            <Layers3 size={16} />
            Учебный стенд
          </div>
        </div>
      </header>
      <main className="wrap">
        <h1>Поддержка LMS</h1>
        <p className="lead">
          Выберите обращение и проследите, как оно попадёт к нужному специалисту
          или получит ответ.
        </p>
        {error ? (
          <div role="alert">
            Не удалось загрузить стенд.{" "}
            <button onClick={() => location.reload()}>Повторить</button>
          </div>
        ) : (
          <div className="workspace">
            <aside>
              <div className="listTitle">
                <Inbox size={20} />
                Обращения <span>{items.length}</span>
              </div>
              <nav aria-label="Примеры обращений">
                {items.map((t, i) => (
                  <button
                    aria-pressed={t.id === id}
                    key={t.id}
                    onClick={(event) => {
                      setId(t.id);
                      event.currentTarget.scrollIntoView({
                        block: "nearest",
                        inline: "nearest",
                      });
                    }}
                  >
                    <span>{t.id}</span>
                    {titles[i]}
                    <ChevronRight size={16} />
                  </button>
                ))}
              </nav>
            </aside>
            {active && result?.id === id ? (
              <Detail key={id} item={active} data={result} />
            ) : (
              <article aria-busy="true">Загружаем пример…</article>
            )}
          </div>
        )}
        <footer>
          ЛР1 · БЗ17{" "}
          <span>
            Сценарии вымышлены. Решения заданы заранее. Кнопки меняют только
            текущий пример в браузере.
          </span>
        </footer>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
