import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { Crash } from './components/Crash'
import '@fontsource-variable/instrument-sans'
import '@fontsource-variable/source-serif-4'
import './styles.css'

const App = lazy(() => import('./App'))
const Landing = lazy(() => import('./components/Landing'))
const inApp = /^\/app(\/|$)/.test(location.pathname)

createRoot(document.getElementById('root')!).render(<Crash><Suspense fallback={null}>{inApp ? <App /> : <Landing />}</Suspense></Crash>)
