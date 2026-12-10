import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import App from '../App'
import { AuthProvider } from '../auth/AuthProvider'
import { installFakeBackend, storeValidSession } from './fakeBackend'

// Plotly needs a real browser canvas; in tests we only check what would be drawn.
vi.mock('../components/charts/Plot', () => ({
  default: ({ data, label }) => (
    <div role="img" aria-label={label} data-traces={data.map((d) => d.name).join(',')} />
  ),
}))

function renderAt(path) {
  storeValidSession()
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('Stock search', () => {
  it('finds companies by name and opens the stock page', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/')

    await user.type(await screen.findByLabelText('Search stocks'), 'reliance')
    const results = await screen.findByRole('list', { name: 'Search results' })
    expect(within(results).getAllByRole('button')).toHaveLength(2)

    await user.click(within(results).getAllByRole('button')[0])
    expect(await screen.findByRole('heading', { name: 'Reliance Industries Limited' })).toBeInTheDocument()
  })

  it('filters results by market', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/')

    await user.selectOptions(await screen.findByLabelText('Search market'), 'BSE')
    await user.type(screen.getByLabelText('Search stocks'), 'reliance')
    const results = await screen.findByRole('list', { name: 'Search results' })
    expect(within(results).getAllByRole('button')).toHaveLength(1)
    expect(within(results).getByText('BSE')).toBeInTheDocument()
  })

  it('says so when nothing matches', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/')
    await user.type(await screen.findByLabelText('Search stocks'), 'zzzz')
    expect(await screen.findByText(/No listed company matches/)).toBeInTheDocument()
  })
})

describe('Stock page (overview)', () => {
  it('shows price, chart, data quality, profile and statements', async () => {
    installFakeBackend()
    renderAt('/stocks/NSE/RELIANCE')

    expect(await screen.findByRole('heading', { name: 'Reliance Industries Limited' })).toBeInTheDocument()
    // last close 110, first close 100 -> +10%
    expect(await screen.findByText(/\(10\.00%\) over 1Y/)).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Price chart with volume' })).toHaveAttribute('data-traces', 'Price,Volume')
    expect(screen.getByText('5 of 6 daily rows passed the checks.')).toBeInTheDocument()
    expect(screen.getByText(/Some dates appeared more than once/)).toBeInTheDocument()
    expect(await screen.findByText('Total revenue')).toBeInTheDocument()
    expect(screen.getByText(/Not reported by the provider: Diluted EPS/)).toBeInTheDocument()
    expect(screen.getAllByText(/retrieved/).length).toBeGreaterThan(0)
  })

  it('uses the preferred analysis period and lets the user change it', async () => {
    const { state } = installFakeBackend()
    state.preferences.analysis_period = '6M'
    const user = userEvent.setup()
    renderAt('/stocks/NSE/RELIANCE')

    await waitFor(() => expect(state.requests.some((r) => r.kind === 'history' && r.period === '6M')).toBe(true))
    await user.click(screen.getByRole('button', { name: '2Y' }))
    await waitFor(() => expect(state.requests.some((r) => r.kind === 'history' && r.period === '2Y')).toBe(true))
  })

  it('adds the stock to the watchlist from its page', async () => {
    const { state } = installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/RELIANCE')

    await user.click(await screen.findByRole('button', { name: '+ Watchlist' }))
    expect(await screen.findByText('RELIANCE was added to your watchlist.')).toBeInTheDocument()
    expect(state.watchlist.map((s) => s.ticker)).toEqual(['RELIANCE'])

    await user.click(screen.getByRole('button', { name: '+ Watchlist' }))
    expect(await screen.findByText('RELIANCE is already in your watchlist.')).toBeInTheDocument()
  })

  it('shows a clear message for an unknown stock', async () => {
    installFakeBackend()
    renderAt('/stocks/NSE/NOSUCHCO')
    expect(await screen.findByRole('alert')).toHaveTextContent('No price data found for NOSUCHCO')
    expect(screen.getByRole('link', { name: '← Back to workspace' })).toBeInTheDocument()
  })

  it('shows the fundamental analysis in its own tab', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/RELIANCE')

    await user.click(await screen.findByRole('tab', { name: 'Fundamentals' }))
    expect(await screen.findByText('Mixed fundamentals')).toBeInTheDocument()
    expect(screen.getByText(/Overall the fundamentals look mixed/)).toBeInTheDocument()
    expect(screen.getByText('Net profit margin')).toBeInTheDocument()
    expect(screen.getAllByText('7.6%')).toHaveLength(2) // metric card and yearly table
    expect(screen.getByText('0.44x')).toBeInTheDocument()

    const peers = screen.getByRole('table', { name: 'Peer comparison' })
    expect(within(peers).getAllByRole('row')).toHaveLength(3) // header + RELIANCE + ONGC
    expect(peers).toHaveTextContent('ONGC')
    expect(screen.getByText(/roe 2 of 2/)).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Yearly figures' })).toHaveTextContent('FY2026')
    expect(screen.getByRole('img', { name: 'Revenue and net income by year' })).toBeInTheDocument()
    expect(screen.getByText('Assets differ from liabilities + equity.')).toBeInTheDocument()
    expect(screen.getByText('INTERP')).toBeInTheDocument()
  })

  it('explains when fundamental analysis is unavailable', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/NEWLISTING') // prices exist, statements do not
    await user.click(await screen.findByRole('tab', { name: 'Fundamentals' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Fundamental analysis is unavailable')
  })

  it('shows the technical analysis for the selected period', async () => {
    const { state } = installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/RELIANCE')

    await user.click(await screen.findByRole('tab', { name: 'Technical' }))
    expect(await screen.findByText('Mixed signals')).toBeInTheDocument()
    expect(screen.getByText(/not a prediction/)).toBeInTheDocument()
    expect(screen.getByText('-13.60%')).toBeInTheDocument()

    const price = screen.getByRole('img', { name: 'Price with moving averages' })
    expect(price).toHaveAttribute('data-traces', 'Close,SMA 50,SMA 200')
    await user.click(screen.getByLabelText('EMA 20'))
    expect(price).toHaveAttribute('data-traces', 'Close,SMA 50,SMA 200,EMA 20')
    expect(screen.getByRole('img', { name: 'RSI chart' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'MACD chart' })).toHaveAttribute('data-traces', 'Histogram,MACD,Signal')

    const conditions = screen.getByRole('table', { name: 'Technical conditions' })
    expect(within(conditions).getAllByRole('row')).toHaveLength(4)
    expect(conditions).toHaveTextContent('MACD below signal line')

    // changing the period re-runs the agent for that period
    await user.click(screen.getByRole('button', { name: '3M' }))
    await waitFor(() => expect(state.requests.some((r) => r.kind === 'technical' && r.period === '3M')).toBe(true))
  })

  it('shows news sentiment, events, conflicts and filters stories', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/RELIANCE')

    await user.click(await screen.findByRole('tab', { name: 'News' }))
    expect(await screen.findByText('Positive news flow')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: '2 positive, 0 neutral, 1 negative' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Sentiment by day' })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Key events' })).toHaveTextContent('Earnings / results')
    expect(screen.getByRole('list', { name: 'Conflicting reports' })).toHaveTextContent('Revenue missed')

    const stories = screen.getByRole('list', { name: 'News stories' })
    expect(within(stories).getAllByRole('listitem')).toHaveLength(4)
    expect(stories).toHaveTextContent('unconfirmed: “in talks”')
    expect(stories).toHaveTextContent('also reported by Other Wire')
    expect(stories).toHaveTextContent('Why: profit rose (+)')

    await user.click(screen.getByRole('tab', { name: 'Negative' }))
    expect(within(screen.getByRole('list', { name: 'News stories' })).getAllByRole('listitem')).toHaveLength(1)
    await user.click(screen.getByRole('tab', { name: 'Official filings' }))
    expect(screen.getByRole('list', { name: 'News stories' })).toHaveTextContent('8-K')
  })

  it('says when there is no news instead of inventing any', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/QUIETCO')
    await user.click(await screen.findByRole('tab', { name: 'News' }))
    expect(await screen.findByText(/Nothing is invented to fill the gap/)).toBeInTheDocument()
  })

  it('shows the risk score, its parts, conflicts and scenarios', async () => {
    const { state } = installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/RELIANCE')

    await user.click(await screen.findByRole('tab', { name: 'Risk' }))
    expect(await screen.findByLabelText('Risk score')).toHaveTextContent('43/100')
    expect(screen.getByText('Moderate risk')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Score components' })).getAllByRole('listitem')).toHaveLength(6)
    expect(screen.getByText('70 pts × 18%')).toBeInTheDocument()

    const views = screen.getByRole('list', { name: 'Agent views' })
    expect(views).toHaveTextContent('Technical trend: upward')
    expect(within(views).getByText('bearish')).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Conflicting findings' })).toHaveTextContent('weakening profitability')

    expect(screen.getByRole('img', { name: 'Drawdown chart' })).toHaveAttribute('data-traces', 'Drawdown,Price')
    expect(screen.getByRole('img', { name: 'Daily returns histogram' })).toBeInTheDocument()
    expect(screen.getByText(/not recovered yet/)).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Scenarios' })).getAllByRole('row')).toHaveLength(4)
    expect(screen.getByText('Deep drawdown:')).toBeInTheDocument()
    expect(screen.getByText('Compared with the NIFTY 50')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '2Y' }))
    await waitFor(() => expect(state.requests.some((r) => r.kind === 'risk' && r.period === '2Y')).toBe(true))
  })

  it('links watchlist entries to their stock page', async () => {
    const { state } = installFakeBackend()
    state.watchlist.push({ saved_stock_id: 9, ticker: 'AAPL', market: 'NASDAQ', created_at: '2026-01-01T00:00:00Z' })
    renderAt('/')
    const link = await screen.findByRole('link', { name: 'AAPL' })
    expect(link).toHaveAttribute('href', '/stocks/NASDAQ/AAPL')
  })
})
