import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { initApiBase } from './services/apiBase';
import './index.css';

// Find out whether the studio computer is online before the first request, then keep checking.
initApiBase().finally(() => {
  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>
  );
});
setInterval(() => { initApiBase(); }, 60000);
