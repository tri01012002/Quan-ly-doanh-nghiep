import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import '../lib/uuid.js'
import '../index.css'
import CustomerApp from './CustomerApp.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <CustomerApp />
  </StrictMode>,
)

// Installable app and offline shell (only over https or on localhost, as browsers require).
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/app-sw.js', { scope: '/app' }).catch(() => {}))
}
