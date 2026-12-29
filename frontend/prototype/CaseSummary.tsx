import { ListChecks } from "lucide-react";
import { topics, type Ticket } from "../src/desk";
import "./summary.css";

function nextStep(t: Ticket) {
  if (t.status === "closed") return "Обращение закрыто";
  if (t.route === "clarify") return "Ждём уточнения от заявителя";
  if (t.route === "answer") return "Ждём подтверждения по ответу из справки";
  if (t.messages.at(-1)?.author === "admin")
    return "Ответ отправлен, проверьте результат";
  if (t.messages.at(-1)?.author === "event")
    return "Проверьте историю перед ответом";
  switch (t.category) {
    case "account":
      return "Проверьте личность по регламенту. Не запрашивайте коды в чате";
    case "incident":
      return t.priority === "high"
        ? "Уточните масштаб сбоя и проверьте ближайший срок"
        : "Проверьте доступность указанного раздела";
    case "access":
      return "Сверьте права на выбранный объект";
    case "feedback":
      return "Уточните, какую задачу решает предложение";
    default:
      return "Проверьте обстоятельства и ответьте заявителю";
  }
}

export function CaseSummary({ ticket }: { ticket: Ticket }) {
  const last = ticket.messages.filter((m) => m.author === "user").at(-1)?.text;
  return (
    <details
      className="caseSummary"
      open={ticket.priority === "high" && ticket.status === "open"}
    >
      <summary>
        <ListChecks size={17} /> Сводка <span>{topics[ticket.category]}</span>
      </summary>
      <div>{ticket.context || last}</div>
      <div>
        <b>Дальше</b> {nextStep(ticket)}
      </div>
    </details>
  );
}
