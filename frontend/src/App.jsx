import { Link, Navigate, Route, Routes } from 'react-router-dom'
import CustomerSignIn from './signin/CustomerSignIn'
import PasswordRecovery from './signin/PasswordRecovery'
import EmailVerification from './signin/EmailVerification'
import Profile, { AccountSecurity } from './customer/Profile'
import Notifications from './customer/Notifications'
import PurchaseHistory from './customer/PurchaseHistory'
import Register from './customer/Register'
import Dashboard from './customer/Dashboard'
import AdminDashboard from './admin/AdminDashboard'
import MealPlans from './customer/MealPlans'
import SubscriptionCheckout from './customer/SubscriptionCheckout'
import CounterPayments from './admin/CounterPayments'
import MealCalendar from './customer/MealCalendar'
import SchedulingReview from './admin/SchedulingReview'
import FoodMenu, { FoodMenuLayout } from './customer/FoodMenu'
import MealHistory from './customer/MealHistory'
import MealDetails from './customer/MealDetails'
import { MenuAdmin, RegularOrdersAdmin } from './admin/FoodAdmin'
import { KitchenQueue, AttendanceVerification, Handover } from './staff/StaffOperations'
import StaffAccounts from './admin/StaffAccounts'
import PlansAdmin from './admin/PlansAdmin'
import TimingsAdmin from './admin/TimingsAdmin'
import DeliveryAdmin from './admin/DeliveryAdmin'
import InventoryAdmin from './admin/InventoryAdmin'
import ReportsAdmin from './admin/ReportsAdmin'
import RefundsAdmin from './admin/RefundsAdmin'
import { ToastProvider } from './feedback/ToastProvider'
import CustomerNotificationToasts from './feedback/CustomerNotificationToasts'

export default function App() {
  return <ToastProvider><CustomerNotificationToasts /><Routes>
    <Route path="/" element={<Navigate to="/signin" replace />} />
    <Route path="/signin" element={<CustomerSignIn />} />
    <Route path="/forgot-password" element={<PasswordRecovery key="forgot" />} />
    <Route path="/reset-password" element={<PasswordRecovery key="reset" reset />} />
    <Route path="/verify-email" element={<EmailVerification />} />
    <Route path="/account/security" element={<AccountSecurity />} />
    <Route path="/register" element={<Register />} />
    <Route path="/customer/dashboard" element={<Dashboard />} />
    <Route path="/customer/profile" element={<Profile />} />
    <Route path="/customer/notifications" element={<Notifications />} />
    <Route path="/customer/plans" element={<MealPlans />} />
    <Route path="/customer/calendar" element={<MealCalendar />} />
    <Route path="/customer/calendar/:subscriptionId/:date" element={<MealDetails />} />
    <Route element={<FoodMenuLayout />}>
      <Route path="/customer/menu" element={<FoodMenu key="menu" />} />
      <Route path="/customer/orders" element={<FoodMenu key="orders" ordering />} />
    </Route>
    <Route path="/customer/history" element={<MealHistory />} />
    <Route path="/customer/purchase-history" element={<PurchaseHistory />} />
    <Route path="/customer/refunds" element={<Navigate to="/customer/purchase-history" replace />} />
    <Route path="/customer/checkout/:planKey" element={<SubscriptionCheckout />} />
    <Route path="/admin/dashboard" element={<AdminDashboard />} />
    <Route path="/admin/payments" element={<CounterPayments />} />
    <Route path="/admin/scheduling" element={<SchedulingReview />} />
    <Route path="/admin/menu" element={<MenuAdmin />} />
    <Route path="/admin/orders" element={<RegularOrdersAdmin />} />
    <Route path="/admin/staff" element={<StaffAccounts />} />
    <Route path="/admin/plans" element={<PlansAdmin />} />
    <Route path="/admin/timings" element={<TimingsAdmin />} />
    <Route path="/admin/delivery" element={<DeliveryAdmin />} />
    <Route path="/admin/inventory" element={<InventoryAdmin />} />
    <Route path="/admin/reports" element={<ReportsAdmin />} />
    <Route path="/admin/refunds" element={<RefundsAdmin />} />
    <Route path="/staff/kitchen" element={<KitchenQueue />} />
    <Route path="/staff/attendance" element={<AttendanceVerification />} />
    <Route path="/staff/handover" element={<Handover />} />
    <Route path="*" element={<main><h1>Page not found</h1><Link to="/signin">Go to sign in</Link></main>} />
  </Routes></ToastProvider>
}
