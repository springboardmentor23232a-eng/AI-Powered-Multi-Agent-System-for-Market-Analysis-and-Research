// Labels and colours for research tasks and agents.
export const TASK_STATUS = {
  pending: { text: 'Waiting to start', style: 'bg-slate-100 text-slate-700' },
  running: { text: 'Running', style: 'bg-blue-100 text-blue-700' },
  completed: { text: 'Completed', style: 'bg-green-100 text-green-700' },
  partial: { text: 'Completed with gaps', style: 'bg-amber-100 text-amber-800' },
  failed: { text: 'Failed', style: 'bg-red-100 text-red-700' },
}

export const AGENT_NAMES = {
  fundamental: 'Fundamental analysis',
  technical: 'Technical analysis',
  news: 'News and sentiment',
  risk: 'Risk analysis',
}
