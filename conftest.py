"""
Root conftest.py - adds project root to Python path

This allows tests to import from models/, core/, etc.
Must be in the project root directory.
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))
