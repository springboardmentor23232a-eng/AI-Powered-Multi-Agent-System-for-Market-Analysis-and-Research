"""Supervisor Agent (Module 7). Part 1: understand the request, plan the steps, assign them to agents, track progress.

Part 2 (not built yet) adds: validating structured results, handling incomplete outputs, retrying failed steps within
limits, identifying conflicting findings at supervisor level, and holding the report until the required analyses are done.
The graph in graph.py already has pass-through nodes (validate, report_gate) and a retry edge for those.
"""
