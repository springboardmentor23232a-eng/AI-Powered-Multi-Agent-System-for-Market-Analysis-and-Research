import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import App from '../App'
import { AuthProvider } from '../auth/AuthProvider'
import { installFakeBackend, storeValidSession } from './fakeBackend'

vi.mock('../components/charts/Plot', () => ({ default: ({ label }) => <div role="img" aria-label={label} /> }))

function renderAt(path) {
  storeValidSession()
  return render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
}

describe('Research runs', () => {
  it('starts from a sentence and follows the run until it is finished', async () => {
    const { state } = installFakeBackend()
    state.stages = ['running', 'completed']
    const user = userEvent.setup()
    renderAt('/')

    await user.type(await screen.findByLabelText('Research request'), 'Analyse Infosys over 6 months')
    await user.click(screen.getByRole('button', { name: 'Start research' }))
    expect(state.requests).toContainEqual({ kind: 'research', query: 'Analyse Infosys over 6 months' })

    expect(await screen.findByRole('heading', { name: 'Research on Infosys Limited' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Running')
    const progress = screen.getByRole('list', { name: 'Agent progress' })
    expect(within(progress).getAllByRole('listitem')).toHaveLength(4)
    expect(within(progress).getAllByText(/working/)).toHaveLength(2) // news, and the failed agent about to be retried
    expect(within(progress).getByText(/waiting for the other analyses/)).toBeInTheDocument() // risk
    expect(screen.queryByRole('button', { name: 'Delete' })).not.toBeInTheDocument()

    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Completed'), { timeout: 4000 })
    expect(progress).toHaveTextContent('2 attempts')
    expect(screen.getByRole('list', { name: 'Conflicting findings' })).toHaveTextContent('price trend is downward')
    expect(screen.getByText(/took 4.2 s/)).toBeInTheDocument()
  })

  it('explains a request it does not understand', async () => {
    installFakeBackend()
    const user = userEvent.setup()
    renderAt('/')
    await user.type(await screen.findByLabelText('Research request'), 'nonsense')
    await user.click(screen.getByRole('button', { name: 'Start research' }))
    expect(await screen.findByText("No listed company matches 'nonsense'")).toBeInTheDocument()
  })

  it('starts from the stock page with the chosen period', async () => {
    const { state } = installFakeBackend()
    const user = userEvent.setup()
    renderAt('/stocks/NSE/INFY')
    await user.click(await screen.findByRole('button', { name: '3M' }))
    await user.click(screen.getByRole('button', { name: 'Run full research' }))
    expect(state.requests).toContainEqual({ kind: 'research', ticker: 'INFY', market: 'NSE', period: '3M' })
    expect(await screen.findByRole('status')).toHaveTextContent('Completed')
  })

  it('shows gaps honestly and asks before deleting', async () => {
    const { state } = installFakeBackend()
    state.stages = ['partial']
    const user = userEvent.setup()
    renderAt('/research/7')
    expect(await screen.findByRole('status')).toHaveTextContent('Completed with gaps')
    expect(screen.getByRole('list', { name: 'Agent progress' })).toHaveTextContent('Data source unavailable')

    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(state.deleted).toBeUndefined()
    await user.click(screen.getByRole('button', { name: 'Delete for good' }))
    expect(await screen.findByRole('heading', { name: 'New research' })).toBeInTheDocument()
    expect(state.deleted).toBe('/research/7')
  })

  it('shows the report with labels, citations and gaps', async () => {
    const { state } = installFakeBackend()
    state.hasReport = true
    renderAt('/research/7')

    const report = await screen.findByRole('article', { name: 'Research report' })
    expect(report).toHaveTextContent('Infosys closed at 1,106.00 INR.')
    expect(report).toHaveTextContent('5 of 6 sections · 2 sources · 12 of 12 facts and calculations cited')
    expect(within(report).getByRole('table', { name: 'Indicators' })).toHaveTextContent('RSI 14')
    expect(within(report).getByText(/Not available in this report. Data source unavailable/)).toBeInTheDocument()
    expect(within(report).getByRole('img', { name: 'Price and moving averages' })).toBeInTheDocument()
    expect(within(report).getByRole('link', { name: 'Source 2' })).toHaveAttribute('href', '#source-2')
    expect(within(report).getByRole('list', { name: 'Sources' })).toHaveTextContent('News · published 2026-12-20')
    expect(within(report).getByRole('list', { name: 'Gaps in this run' })).toHaveTextContent('Fundamental analysis')
    expect(screen.queryByRole('list', { name: 'Conflicting findings' })).not.toBeInTheDocument() // not shown twice
  })

  it('downloads the report with its file name', async () => {
    const { state } = installFakeBackend()
    state.hasReport = true
    const saved = []
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => {} }))
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click() { saved.push(this.download) })
    const user = userEvent.setup()
    renderAt('/research/7')

    await user.click(await screen.findByRole('button', { name: 'Download PDF' }))
    await user.click(await screen.findByRole('button', { name: 'Download Markdown' }))
    await waitFor(() => expect(saved).toEqual(['INFY_NSE_2026-12-23_research.pdf', 'INFY_NSE_2026-12-23_research.md']))

    state.downloadFails = true
    await user.click(await screen.findByRole('button', { name: 'Download PDF' }))
    expect(await screen.findByText('This task has no report')).toBeInTheDocument()
  })

  it('links the history to each run and reports a missing one', async () => {
    const { state } = installFakeBackend()
    state.research.push({ task_id: 7, ticker: 'INFY', market: 'NSE', requested_period: '6M', status: 'completed', created_at: '2026-12-23T10:00:00Z', completed_at: null })
    const { unmount } = renderAt('/')
    expect(await screen.findByRole('link', { name: 'INFY' })).toHaveAttribute('href', '/research/7')
    unmount()
    renderAt('/research/404')
    expect(await screen.findByRole('alert')).toHaveTextContent('Research task not found')
  })
})
