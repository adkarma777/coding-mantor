import { useEffect, useState } from 'react'
import { X, Sun, Moon, Monitor } from 'lucide-react'
import { useTheme } from '../context/ThemeContext'

const THEME_OPTIONS = [
  { value: 'light',  label: 'Light',  Icon: Sun },
  { value: 'dark',   label: 'Dark',   Icon: Moon },
  { value: 'system', label: 'System', Icon: Monitor },
]

const LANGUAGES = ['Python', 'C++', 'Java', 'JavaScript']

export default function SettingsPanel({ isOpen, onClose }) {
  const { theme, setTheme } = useTheme()
  const [lang, setLang] = useState(() => localStorage.getItem('preferredLanguage') || 'Python')

  useEffect(() => {
    localStorage.setItem('preferredLanguage', lang)
  }, [lang])

  useEffect(() => {
    if (!isOpen) return
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isOpen, onClose])

  return (
    <>
      {/* Backdrop */}
      <div
        className={`fixed inset-0 bg-black/50 z-40 transition-opacity duration-200 ${isOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'}`}
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Drawer */}
      <div
        className={`fixed top-0 right-0 h-full w-80 max-w-full z-50 flex flex-col
          bg-white dark:bg-gray-900
          border-l border-gray-200 dark:border-gray-800
          shadow-2xl
          transform transition-transform duration-300 ease-in-out
          ${isOpen ? 'translate-x-0' : 'translate-x-full'}`}
        role="dialog"
        aria-modal="true"
        aria-label="Settings"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200 dark:border-gray-800">
          <h2 className="text-gray-900 dark:text-gray-100 font-semibold text-sm tracking-wide">Settings</h2>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
            aria-label="Close settings"
          >
            <X size={16} />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-5 py-6 space-y-8">

          {/* Appearance */}
          <section>
            <p className="text-[10px] font-medium text-gray-400 dark:text-gray-500 uppercase tracking-widest mb-3">Appearance</p>
            <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">Theme</p>
            <div className="flex rounded-xl overflow-hidden border border-gray-200 dark:border-gray-800">
              {THEME_OPTIONS.map(({ value, label, Icon }) => (
                <button
                  key={value}
                  onClick={() => setTheme(value)}
                  className={`flex-1 flex flex-col items-center gap-1.5 py-3 text-xs font-medium transition-colors
                    ${theme === value
                      ? 'bg-indigo-600 text-white'
                      : 'bg-gray-100 dark:bg-gray-800 text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700'}`}
                >
                  <Icon size={14} />
                  {label}
                </button>
              ))}
            </div>
          </section>

          {/* Mentor preferences */}
          <section>
            <p className="text-[10px] font-medium text-gray-400 dark:text-gray-500 uppercase tracking-widest mb-3">Mentor</p>
            <label className="text-xs text-gray-500 dark:text-gray-400 block mb-2" htmlFor="pref-lang">
              Preferred language
            </label>
            <select
              id="pref-lang"
              value={lang}
              onChange={e => setLang(e.target.value)}
              className="w-full bg-gray-100 dark:bg-gray-800 border border-gray-300 dark:border-gray-700
                text-gray-800 dark:text-gray-200 text-sm rounded-xl px-3 py-2.5
                focus:outline-none focus:border-indigo-500 transition-colors cursor-pointer"
            >
              {LANGUAGES.map(l => (
                <option key={l} value={l}>{l}</option>
              ))}
            </select>
          </section>
        </div>

        {/* Footer */}
        <div className="px-5 py-4 border-t border-gray-200 dark:border-gray-800">
          <p className="text-[10px] text-gray-400 dark:text-gray-600 text-center tracking-wide">
            Coding Mentor Bot · Built with Claude
          </p>
        </div>
      </div>
    </>
  )
}
