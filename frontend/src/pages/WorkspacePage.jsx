import AppHeader from '../components/AppHeader'
import PreferencesCard from '../components/PreferencesCard'
import NewResearchCard from '../components/research/NewResearchCard'
import ResearchHistoryCard from '../components/ResearchHistoryCard'
import WatchlistCard from '../components/WatchlistCard'

export default function WorkspacePage() {
  return (
    <div className="min-h-screen">
      <AppHeader />

      <main className="mx-auto grid max-w-6xl gap-6 px-4 py-8 md:grid-cols-2">
        <div className="md:col-span-2">
          <NewResearchCard />
        </div>
        <WatchlistCard />
        <PreferencesCard />
        <div className="md:col-span-2">
          <ResearchHistoryCard />
        </div>
      </main>
    </div>
  )
}
