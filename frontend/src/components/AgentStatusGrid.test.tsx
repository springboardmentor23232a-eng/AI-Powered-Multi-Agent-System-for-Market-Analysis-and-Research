import '@testing-library/jest-dom/vitest';
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import React from 'react';
import { AgentStatusGrid } from './AgentStatusGrid';
import type { AgentExecutionSummary } from '../types';

const expectedAgents = [
  'Fundamental Analysis',
  'Technical Analysis',
  'News Analysis',
  'Risk Analysis',
];

function summary(name: string, status: string, mode: string): AgentExecutionSummary {
  return {
    agent_name: name,
    status,
    output_json: { execution_mode: mode, llm_model: 'openai/gpt-oss-120b' },
  };
}

describe('AgentStatusGrid', () => {
  it('renders a pending placeholder card for every expected agent while running', () => {
    render(
      <AgentStatusGrid agents={[]} workflowStatus="running" isRunning={true} />
    );

    expect(
      screen.getByText('LangGraph Multi-Agent Execution Status')
    ).toBeInTheDocument();

    for (const name of expectedAgents) {
      expect(screen.getByText(name)).toBeInTheDocument();
    }
    // While the workflow runs, every agent card shows a RUNNING badge and the
    // in-progress placeholder instead of a resolved execution mode.
    expect(screen.getAllByText('RUNNING').length).toBe(4);
    expect(screen.getAllByText('Executing inside LangGraph...').length).toBe(4);
    expect(screen.getByText('Supervisor: running')).toBeInTheDocument();
  });

  it('reports the REAL_LLM execution mode and model for completed agents', () => {
    const agents = expectedAgents.map((name) =>
      summary(name, 'completed', 'REAL_LLM')
    );

    render(
      <AgentStatusGrid
        agents={agents}
        workflowStatus="completed"
        isRunning={false}
        supervisorSummary={{
          llm_connectivity: {
            reachable: true,
            provider: 'groq',
            model: 'openai/gpt-oss-120b',
          },
          overall_llm_status: 'ALL AGENTS USING REAL LLM',
        }}
      />
    );

    expect(screen.getAllByText('REAL_LLM').length).toBe(4);
    expect(screen.getAllByText('openai/gpt-oss-120b').length).toBe(4);
    expect(screen.getByText('ALL AGENTS USING REAL LLM')).toBeInTheDocument();
    expect(screen.getByText('Supervisor: completed')).toBeInTheDocument();
  });

  it('shows FAILED mode and fallback styling when agents fall back', () => {
    const agents = [
      summary('Fundamental Analysis', 'completed', 'DETERMINISTIC_FALLBACK'),
      summary('Technical Analysis', 'failed', 'FAILED'),
      summary('News Analysis', 'unavailable', 'DETERMINISTIC_FALLBACK'),
      summary('Risk Analysis', 'completed', 'REAL_LLM'),
    ];

    render(
      <AgentStatusGrid agents={agents} workflowStatus="completed_with_warnings" isRunning={false} />
    );

    expect(screen.getAllByText('DETERMINISTIC_FALLBACK').length).toBe(2);
    expect(screen.getAllByText('FAILED').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('REAL_LLM').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Supervisor: completed with warnings')).toBeInTheDocument();
  });
});
