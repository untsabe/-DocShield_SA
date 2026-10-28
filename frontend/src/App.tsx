import { Link, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import History from './pages/History'
import Home from './pages/Home'
import HowItWorks from './pages/HowItWorks'
import Privacy from './pages/Privacy'
import Results from './pages/Results'
import Scan from './pages/Scan'

function NotFound() {
  return (
    <div className="container-page py-24 text-center">
      <h1 className="text-3xl font-semibold">Page not found</h1>
      <Link to="/" className="btn-primary mt-6">Go home</Link>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="scan" element={<Scan />} />
        <Route path="results" element={<Results />} />
        <Route path="history" element={<History />} />
        <Route path="how-it-works" element={<HowItWorks />} />
        <Route path="privacy" element={<Privacy />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
