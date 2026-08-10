import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import App from "./App";
import MeetingList from "./pages/MeetingList";
import LiveSession from "./pages/LiveSession";
import MeetingDetail from "./pages/MeetingDetail";
import "./styles/index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<App />}>
          <Route index element={<MeetingList />} />
          <Route path="live" element={<LiveSession />} />
          <Route path="meetings/:id" element={<MeetingDetail />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </React.StrictMode>
);
