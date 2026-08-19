import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";

// Fonts — bundled via fontsource so no external requests.
import "@fontsource/fraunces/400.css";
import "@fontsource/fraunces/500.css";
import "@fontsource/fraunces/400-italic.css"; // italic accents in display copy
import "@fontsource/inter/latin.css";
import "@fontsource/noto-sans-sc/chinese-simplified.css"; // CJK parity with Inter
import "@fontsource-variable/jetbrains-mono/wght.css";

import App from "./App";
import MeetingList from "./pages/MeetingList";
import LiveSession from "./pages/LiveSession";
import MeetingDetail from "./pages/MeetingDetail";
import Settings from "./pages/Settings";
import Speakers from "./pages/Speakers";
import Search from "./pages/Search";
import Series from "./pages/Series";
import "./styles/index.css";

/**
 * Top-level ErrorBoundary — a render crash in any page (e.g. unexpected API
 * data shape) shows a recoverable message instead of an unmounted blank
 * screen. Without this, one throwing component unmounts the whole tree.
 */
class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { error: Error | null }
> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="min-h-screen bg-ink text-bone flex items-center justify-center px-6">
          <div className="max-w-md text-center">
            <p className="font-display italic text-xl text-alert">
              Something broke while rendering this page.
            </p>
            <p className="mt-3 text-sm text-ash whitespace-pre-wrap">
              {this.state.error.message}
            </p>
            <button
              onClick={() => window.location.reload()}
              className="mt-6 rounded bg-ember px-4 py-2 text-sm font-medium text-ink hover:brightness-110 transition"
            >
              Reload
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<App />}>
            <Route index element={<MeetingList />} />
            <Route path="live" element={<LiveSession />} />
            <Route path="meetings/:id" element={<MeetingDetail />} />
            <Route path="series" element={<Series />} />
            <Route path="series/:id" element={<Series />} />
            <Route path="speakers" element={<Speakers />} />
            <Route path="search" element={<Search />} />
            <Route path="settings" element={<Settings />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>
);
