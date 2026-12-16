import importlib
import os
import sys

import pytest

import transactions
import user_context


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")


class DummyLLM:
    def __init__(self, content):
        self._content = content
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        return type("Resp", (), {"content": self._content})()


def _set_default_user_modules():
    # Keep state deterministic for agent tests.
    transactions._active_data_dir = None
    transactions._active_backend = None
    transactions._active_user.set((None, None))
    transactions._cache.clear()

    user_context._active_data_dir = None
    user_context._active_backend = None
    user_context._active_user.set((None, None))
    user_context._cache.clear()


@pytest.fixture(autouse=True)
def isolate_agent_state(monkeypatch):
    _set_default_user_modules()
    # Ensure no real key leaks into tests.
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    # Clear cached _get_llm/guide results between tests (lru_cache on functions).
    import agent
    import savings_agent
    import employee_agent

    for mod in (agent, savings_agent, employee_agent):
        fn = getattr(mod, "_get_llm", None)
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    if hasattr(employee_agent._leer_guia, "cache_clear"):
        employee_agent._leer_guia.cache_clear()
    yield
    for mod in (agent, savings_agent, employee_agent):
        fn = getattr(mod, "_get_llm", None)
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
    if hasattr(employee_agent._leer_guia, "cache_clear"):
        employee_agent._leer_guia.cache_clear()
    _set_default_user_modules()


def test_import_agents_without_groq_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    # Reload to ensure module import path does not require the key.
    for mod_name in ["agent", "savings_agent", "employee_agent"]:
        if mod_name in sys.modules:
            importlib.reload(sys.modules[mod_name])
        else:
            importlib.import_module(mod_name)


def test_get_llm_raises_clear_error_without_key():
    import agent
    import savings_agent
    import employee_agent

    for mod in [agent, savings_agent, employee_agent]:
        mod._get_llm.cache_clear()
        with pytest.raises(RuntimeError) as exc:
            mod._get_llm()
        assert "GROQ_API_KEY" in str(exc.value)


def test_finnbot_post_processes_currency_and_builds_prompt(monkeypatch):
    import agent

    dummy = DummyLLM("Tu cupo es $3.200.000 y el saldo es 500.000.")
    monkeypatch.setattr(agent, "_get_llm", lambda: dummy)

    result = agent.ask_agent(
        "cual es mi cupo?",
        history=[],
        ctx_path=os.path.join(DATA_DIR, "user_context.json"),
        txn_path=os.path.join(DATA_DIR, "transactions.json"),
    )

    # Currency post-processing: no '$', amounts end with COP, no markdown backticks.
    assert "$" not in result
    assert "`" not in result
    assert "3.200.000 COP" in result
    assert "500.000 COP" in result
    assert "COP COP" not in result

    # Prompt construction: system prompt contains key business/context sections.
    assert len(dummy.calls) == 1
    messages = dummy.calls[0]
    assert messages[0][0] == "system"
    system = messages[0][1]
    assert "FinnBot" in system
    assert "PERFIL DEL USUARIO" in system
    assert "HISTORIAL COMPLETO DE TRANSACCIONES" in system
    assert "CATÁLOGO DE PRODUCTOS SERFINANZA" in system
    assert "cupo_total - saldo_actual" in system
    assert "X.XXX.XXX COP" in system
    assert messages[-1] == ("human", "cual es mi cupo?")


def test_finnbot_does_not_duplicate_cop(monkeypatch):
    import agent

    dummy = DummyLLM("Tienes 3.200.000 COP disponibles.")
    monkeypatch.setattr(agent, "_get_llm", lambda: dummy)
    result = agent.ask_agent(
        "saldo",
        history=[],
        ctx_path=os.path.join(DATA_DIR, "user_context.json"),
        txn_path=os.path.join(DATA_DIR, "transactions.json"),
    )
    assert result.count("COP") == 1


def test_nova_post_processes_currency_and_builds_prompt(monkeypatch):
    import savings_agent

    dummy = DummyLLM("Puedes ahorrar $200.000 al mes.")
    monkeypatch.setattr(savings_agent, "_get_llm", lambda: dummy)

    result = savings_agent.ask_savings_agent(
        "puedo ahorrar?",
        history=[],
        ctx_path=os.path.join(DATA_DIR, "user_context.json"),
        txn_path=os.path.join(DATA_DIR, "transactions.json"),
    )

    assert "$" not in result
    assert "200.000 COP" in result
    assert "COP COP" not in result

    messages = dummy.calls[0]
    system = messages[0][1]
    assert "asesora financiera personal" in system.lower() or "FinnBot" in system
    assert "VIABILIDAD FINANCIERA ACTUAL" in system
    assert "HÁBITOS DE GASTO" in system or "HABITOS DE GASTO" in system
    assert "Moneda siempre con COP" in system
    assert messages[-1] == ("human", "puedo ahorrar?")


def test_employee_post_processes_currency_and_builds_prompt(monkeypatch):
    import employee_agent

    dummy = DummyLLM("El monto maximo es $1.000.000 para este caso.")
    monkeypatch.setattr(employee_agent, "_get_llm", lambda: dummy)

    result = employee_agent.ask_employee_agent(
        "cual es el proceso para radicar un reclamo?",
        history=[],
    )

    assert "$" not in result
    assert "1.000.000 COP" in result
    assert "COP COP" not in result

    messages = dummy.calls[0]
    system = messages[0][1]
    assert "ServiGuía" in system or "ServiGu" in system
    assert "GUÍA INTERNA" in system or "GUIA INTERNA" in system
    assert "NUNCA compartas información de la guía interna" in system or "NUNCA compartas" in system
    # Employee prompt enforces COP-after-amount rule with an explicit example.
    assert "COP" in system
    assert "10.000.000 COP" in system
    assert messages[-1][0] == "human"
