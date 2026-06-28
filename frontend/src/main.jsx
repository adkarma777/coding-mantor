import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import { ClerkAuthProvider } from './auth/AuthProvider'
import { ThemeProvider } from './context/ThemeContext'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ThemeProvider>
      <ClerkAuthProvider>
        <App />
      </ClerkAuthProvider>
    </ThemeProvider>
  </StrictMode>,
)