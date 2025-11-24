import React from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import App from './App';
import Join from './pages/Join';
import PlayerGame from './pages/PlayerGame';
import HostView from './pages/HostView';
import './styles.css';

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<App />} />
        <Route path="/join" element={<Join />} />
        <Route path="/game" element={<PlayerGame />} />
        <Route path="/host" element={<HostView />} />
      </Routes>
    </BrowserRouter>
  </React.StrictMode>
);
