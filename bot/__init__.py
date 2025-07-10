"""
Zuvo Bot - CLI Interface Package

This package contains the command-line interface for the Zuvo AI recommendation bot.

CLI Usage:
    python -m bot.main

Backend Services (in app/):
    - app.services.bot_service: Database operations
    - app.services.openrouter_service: AI client
    - app.services.ai_analyzer_service: Intent analysis
    - app.services.recommendation_service: Main orchestration
    - app.api.routes.bot_routes: API endpoints
"""