import { Utensils } from 'lucide-react'
import { Link, Navigate, NavLink, Route, Routes } from 'react-router-dom'

const screens = [
  { path: '/signin', title: 'Sign in', message: 'Customer sign-in will be available here.' },
  { path: '/register', title: 'Register', message: 'Customer registration will be available here.' },
  { path: '/customer/dashboard', title: 'Customer dashboard', message: 'Your meal plan and service updates will appear here.' },
]

export default function App() {
  return (
    <>
      <header>
        <Link className="brand" to="/"><Utensils aria-hidden="true" /> MealNexus</Link>
        <nav aria-label="Main navigation">
          {screens.map(({ path, title }) => <NavLink key={path} to={path}>{title}</NavLink>)}
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Navigate to="/signin" replace />} />
          {screens.map(({ path, title, message }) => (
            <Route key={path} path={path} element={<><h1>{title}</h1><p>{message}</p></>} />
          ))}
          <Route path="*" element={<><h1>Page not found</h1><Link to="/signin">Go to sign in</Link></>} />
        </Routes>
      </main>
    </>
  )
}
