"""Project lifecycle: bootstrap, agent-rule sync, status, and health checks."""

from __future__ import annotations

import shutil as shutil

from memory_fabric.storage._doctor_environment import _check_install_drift as _check_install_drift
from memory_fabric.storage._doctor_environment import _check_llm_provider as _check_llm_provider
from memory_fabric.storage._doctor_environment import _check_pypi_drift as _check_pypi_drift
from memory_fabric.storage.doctor import _listed_index_labels as _listed_index_labels
from memory_fabric.storage.doctor import doctor as doctor
from memory_fabric.storage.doctor import missing_store_index_paths as missing_store_index_paths
from memory_fabric.storage.doctor import status as status
from memory_fabric.storage.doctor import store_index_is_stale as store_index_is_stale
from memory_fabric.storage.hooks import sync_git_hooks as sync_git_hooks
from memory_fabric.storage.init import initialize_memory_fabric as initialize_memory_fabric
from memory_fabric.storage.sync_agents import sync_agent_rules as sync_agent_rules
