import { Outlet, NavLink } from "react-router-dom";

export default function App() {
  return (
    <div className="min-h-screen bg-neutral-50 text-neutral-900">
      <header className="border-b border-neutral-200 px-6 py-3 flex items-center gap-6">
        <NavLink to="/" className="font-semibold tracking-tight">
          MeetingAssistant
        </NavLink>
        <nav className="flex gap-4 text-sm text-neutral-600">
          <NavLink to="/" className="hover:text-neutral-900" end>
            Meetings
          </NavLink>
          <NavLink to="/live" className="hover:text-neutral-900">
            Live
          </NavLink>
        </nav>
      </header>
      <main className="p-6">
        <Outlet />
      </main>
    </div>
  );
}
