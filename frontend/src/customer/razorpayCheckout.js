import { api } from '../api/client'

const CHECKOUT_SCRIPT = 'https://checkout.razorpay.com/v1/checkout.js'
let loading

function loadCheckout() {
  if (window.Razorpay) return Promise.resolve()
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = CHECKOUT_SCRIPT
      script.async = true
      const failed = () => {
        clearTimeout(timer)
        script.remove()
        reject(new Error('Razorpay checkout could not load.'))
      }
      const timer = setTimeout(failed, 15000)
      script.onerror = failed
      script.onload = () => {
        if (!window.Razorpay) return failed()
        clearTimeout(timer)
        resolve()
      }
      document.head.appendChild(script)
    }).catch(error => {
      loading = undefined
      throw error
    })
  }
  return loading
}

export async function payWithRazorpay(subscription, resource = 'subscriptions') {
  const options = subscription.checkout
  if (!options.key.startsWith('rzp_test_') || options.currency !== 'INR') {
    throw new Error('Razorpay Test Mode is required.')
  }
  await loadCheckout()
  const result = await new Promise(resolve => {
    const checkout = new window.Razorpay({
      ...options,
      name: 'MealNexus',
      description: subscription.plan_name || 'Regular food order',
      theme: { color: '#04442f' },
      handler: resolve,
      modal: { ondismiss: () => resolve(null) },
    })
    checkout.open()
  })
  if (!result) return null
  const { data } = await api.post('/customer/' + resource + '/' + subscription.id + '/verify-payment', {
    razorpay_order_id: result.razorpay_order_id,
    razorpay_payment_id: result.razorpay_payment_id,
    razorpay_signature: result.razorpay_signature,
  }, { timeout: 45000 })
  return data
}
