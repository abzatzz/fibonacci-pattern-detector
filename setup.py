"""
Setup configuration for Fiba Tracker

Allows installing the project in editable mode:
    pip install -e .

This makes all modules importable in tests.
"""

from setuptools import setup, find_packages

setup(
    name="fiba-tracker",
    version="1.0.0",
    description="Real-time Fibonacci retracement pattern detection for Binance futures",
    author="Vadim",
    python_requires=">=3.11",
    packages=find_packages(exclude=["tests", "tests.*"]),
    install_requires=[
        "python-binance>=1.0.19",
        "SQLAlchemy>=2.0.23",
        "aiomysql>=0.2.0",
        "aiohttp>=3.9.1",
        "websockets>=12.0",
        "fastapi>=0.104.1",
        "uvicorn>=0.24.0",
        "pydantic>=2.5.0",
        "psutil>=5.9.6",
        "python-dateutil>=2.8.2",
    ],
    extras_require={
        "test": [
            "pytest>=7.4.3",
            "pytest-asyncio>=0.21.1",
            "pytest-cov>=4.1.0",
            "pytest-mock>=3.12.0",
        ]
    },
)
