import { Outlet, NavLink } from "react-router-dom";

/**
 * App shell — a quiet, focused workbench.
 *
 * Identity: a bilingual meeting "tape deck". Chrome stays out of the way:
 * a thin top bar with the wordmark + primary nav, then the page content
 * flows in a centered column. No sidebar, no grid — the reading stream is
 * the product.
 */
export default function App() {
  return (
    <div className="min-h-full flex flex-col bg-ink text-bone">
      <header className="border-b border-rule">
        <div className="mx-auto max-w-transcript w-full px-6 py-4 flex items-baseline justify-between">
          <NavLink to="/" className="group flex items-baseline gap-3">
            <span className="font-display text-lg tracking-tightish">
              MeetingAssistant
            </span>
            <span className="instrument hidden sm:inline opacity-60">
              双语会议 · live
            </span>
          </NavLink>
          <nav className="flex items-center gap-5 text-sm">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                `transition-colors ${
                  isActive
                    ? "text-bone"
                    : "text-ash hover:text-bone"
                }`
              }
            >
              Meetings
            </NavLink>
            <NavLink
              to="/live"
              className={({ isActive }) =>
                `transition-colors ${
                  isActive ? "text-ember" : "text-ash hover:text-bone"
                }`
              }
            >
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="inline-block h-1.5 w-1.5 rounded-full bg-ember-dim"
                  aria-hidden
                />
                Live
              </span>
            </NavLink>
            <NavLink
              to="/series"
              className={({ isActive }) =>
                `transition-colors ${
                  isActive ? "text-bone" : "text-ash hover:text-bone"
                }`
              }
            >
              Series
            </NavLink>
            <NavLink
              to="/speakers"
              className={({ isActive }) =>
                `transition-colors ${
                  isActive ? "text-bone" : "text-ash hover:text-bone"
                }`
              }
            >
              Speakers
            </NavLink>
            <NavLink
              to="/search"
              className={({ isActive }) =>
                `transition-colors ${
                  isActive ? "text-bone" : "text-ash hover:text-bone"
                }`
              }
            >
              Search
            </NavLink>
            <NavLink
              to="/settings"
              className={({ isActive }) =>
                `transition-colors ${
                  isActive ? "text-bone" : "text-ash hover:text-bone"
                }`
              }
            >
              Settings
            </NavLink>
          </nav>
        </div>
      </header>

      <main className="flex-1">
        <Outlet />
      </main>

      <footer className="border-t border-rule">
        <div className="mx-auto max-w-transcript w-full px-6 py-4 flex items-center justify-between text-2xs text-ash font-mono uppercase tracking-instrument">
          <span>MeetingAssistant</span>
          <span>EN · 中文</span>
        </div>
      </footer>
    </div>
  );
}
