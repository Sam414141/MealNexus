import { Link, Navigate, Route, Routes } from 'react-router-dom'
import CustomerSignIn from './signin/CustomerSignIn'
import Register from './customer/Register'
import Dashboard from './customer/Dashboard'
import AdminDashboard from './admin/AdminDashboard'
import MealPlans from './customer/MealPlans'
import SubscriptionCheckout from './customer/SubscriptionCheckout'
import CounterPayments from './admin/CounterPayments'
import MealCalendar from './customer/MealCalendar'
import SchedulingReview from './admin/SchedulingReview'

export default function App() {
  return <Routes>
    <Route path="/" element={<Navigate to="/signin" replace />} />
    <Route path="/signin" element={<CustomerSignIn />} />
    <Route path="/register" element={<Register />} />
    <Route path="/customer/dashboard" element={<Dashboard />} />
    <Route path="/customer/plans" element={<MealPlans />} />
    <Route path="/customer/calendar" element={<MealCalendar />} />
    <Route path="/customer/checkout/:planKey" element={<SubscriptionCheckout />} />
    <Route path="/admin/dashboard" element={<AdminDashboard />} />
    <Route path="/admin/payments" element={<CounterPayments />} />
    <Route path="/admin/scheduling" element={<SchedulingReview />} />
    <Route path="*" element={<main><h1>Page not found</h1><Link to="/signin">Go to sign in</Link></main>} />
  </Routes>
}
