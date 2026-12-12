import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './app/App';
import { detectInitialLanguage, initI18n } from './i18n';
import './styles/global.css';

const container = document.getElementById('root');
if (!container) throw new Error('Root element mangler');

void initI18n(detectInitialLanguage(navigator.languages)).then(() => {
  createRoot(container).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
});
