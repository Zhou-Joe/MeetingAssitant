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

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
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
  </React.StrictMode>
);
