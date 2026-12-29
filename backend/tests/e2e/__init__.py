"""End-to-end scenario tests — owned by Shubham.

Scenarios from Blueprint section 19.7:
1. Routine complaint
2. Sensitive complaint
3. Duplicate / SLA case

These run against Phase 0/1 stubs and components. As real modules replace
stubs (DB, LLM, LangGraph), the same contracts keep these tests valid.
"""
