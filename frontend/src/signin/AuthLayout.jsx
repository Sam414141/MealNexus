import mealHero from '../assets/Annapurna Mess Thali Hero.png'
import './signin.css'

export default function AuthLayout({ children }) {
  return <main className="signin signin-with-hero">
    <div className="signin-layout">
      <figure className="signin-hero">
        <img src={mealHero} alt="Annapurna Mess, powered by MealNexus, with a freshly served thali" width="1448" height="1086" />
      </figure>
      <div className="signin-panel">{children}</div>
    </div>
  </main>
}
