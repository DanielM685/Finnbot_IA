# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview
FinnBot es el asesor financiero inteligente de Banco Serfinanza. FinnBot responde al instante con información oficial del banco, adapta cada respuesta al perfil del cliente y proporciona consejos financieros útiles. El sistema incluye múltiples agentes de IA para asesoría financiera oficial (FinnBot), asesoría de ahorros (Nova) y soporte interno para empleados.

## Development Commands
- Install dependencies: `pip install -r requirements.txt`
- Run CLI (FinnBot/Nova selection): `python src/main.py`
- Run Streamlit web application: `streamlit run src/inicio.py`

## Architecture Overview
- **Dual-mode application**: CLI (`src/main.py`) and Streamlit web app (`src/inicio.py`) share backend agents
- **Core directories**:
  - `src/`: Contains agent logic (`agent.py`, `savings_agent.py`, `employee_agent.py`), knowledge base, transaction processing, user context, and Streamlit pages
  - `data/`: JSON files for demo database (users, transactions, user context, products, employee guide)
- **Tech stack**:
  - LLM: Groq Llama 3.3 70B via `langchain-groq`
  - Framework: LangChain for prompt chaining, Streamlit for UI
  - Data: JSON files (no external database)
- **Key patterns**:
  - Role-based access control (client vs employee views)
  - Dependency injection (dynamic data paths for agents)
  - Prompt-engineering heavy (combines user context, transaction history, alerts, product knowledge)
  - Streamlit multipage app with `st.switch_page` navigation

## Special Considerations
- Demo data stored in `data/` directory (no production database)
- Bash permissions for Streamlit operations configured in `.claude/settings.local.json` (allows starting Streamlit, killing processes, checking network stats)
- No build/lint/test scripts; application runs directly via Python/Streamlit commands
- No existing Cursor or Copilot rules found in repository
- All monetary values should be formatted with $ prefix and thousand separators (as per agent implementations)