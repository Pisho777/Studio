#!/usr/bin/env python3
"""
PISHO STUDIO — PYTEST CONFTEST
Configuração limpa de testes (sem mocks globais de sys.frozen).
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
