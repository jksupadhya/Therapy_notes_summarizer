import { useCallback, useEffect, useRef, useState } from "react";
import { api, type ReminderItem } from "../api";

const POLL_MS = 5 * 60 * 1000;
const ICON: Record<ReminderItem["kind"], string> = {
  appointment: "📅", homework: "🎯", checkin: "📝", medication: "💊", daily: "🗓️",
};

/** Bell with the user's reminders (appointments and daily work). Polls every 5 minutes. */
export default function NotificationBell() {
  const [items, setItems] = useState<ReminderItem[]>([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState(false);
  const alerted = useRef<Set<string>>(new Set());
  const [permission, setPermission] = useState<NotificationPermission | "unsupported">(
    typeof Notification === "undefined" ? "unsupported" : Notification.permission,
  );

  const load = useCallback(async () => {
    try {
      const { notifications } = await api.getNotifications();
      setItems(notifications);
      setError(false);
      if (permission === "granted") {
        for (const n of notifications) {
          if (n.level === "now" && !alerted.current.has(n.id)) {
            alerted.current.add(n.id);
            new Notification(n.title, { body: n.detail });
          }
        }
      }
    } catch {
      setError(true);
    }
  }, [permission]);

  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  const urgent = items.filter((i) => i.level === "now").length;

  return (
    <div className="bell">
      <button
        type="button"
        className="bell-btn"
        aria-label={`Reminders${items.length ? `, ${items.length} pending` : ""}`}
        aria-expanded={open}
        onClick={() => { setOpen((o) => !o); if (!open) load(); }}
      >
        🔔
        {items.length > 0 && <span className={`bell-badge${urgent ? " urgent" : ""}`}>{items.length}</span>}
      </button>
      {open && (
        <div className="bell-panel" role="dialog" aria-label="Reminders">
          <div className="bell-head">
            <strong>Reminders</strong>
            {permission === "default" && (
              <button type="button" className="bell-link" onClick={async () => setPermission(await Notification.requestPermission())}>
                Turn on alerts
              </button>
            )}
          </div>
          {error && <p className="muted bell-empty">Couldn't load reminders.</p>}
          {!error && items.length === 0 && <p className="muted bell-empty">You're all caught up.</p>}
          <ul className="bell-list">
            {items.map((i) => (
              <li key={i.id} className={`bell-item ${i.level}`}>
                <span aria-hidden="true">{ICON[i.kind]}</span>
                <div>
                  <div className="bell-title">{i.title}</div>
                  <div className="muted bell-detail">{i.detail}</div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
