import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar";
import NotificationBell from "./NotificationBell";

export default function Layout() {
  return (
    <div className="shell">
      <Sidebar />
      <NotificationBell />
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
